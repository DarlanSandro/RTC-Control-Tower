"""Testes de integração do carregador PostgreSQL (rtc_reference) contra Supabase local."""

from __future__ import annotations

import dataclasses
import hashlib
import uuid
from decimal import Decimal
from pathlib import Path

import psycopg
import pytest

from data_engineering.extraction import extract_from_sqlite
from data_engineering.loading import ReleaseConflictError, load_reference_to_postgres
from data_engineering.transformation import transform_dataset

LOCAL_DSN = "postgresql://postgres:postgres@127.0.0.1:54322/postgres"
OFFICIAL_SQLITE = Path(
    r"C:\Meus Projetos\Python\Aplicativos\Serwer\Desktop\RTC-Fontes-Oficiais"
    r"\calculadora-rtc-regime-regular\calculadora\db\calculadora-pro.db"
)


def _pg_local_available() -> bool:
    try:
        with psycopg.connect(LOCAL_DSN, connect_timeout=2):
            return True
    except psycopg.Error:
        return False


pytestmark = pytest.mark.skipif(
    not (_pg_local_available() and OFFICIAL_SQLITE.exists()),
    reason="PostgreSQL local (127.0.0.1:54322) ou SQLite oficial 1.7.3 indisponível.",
)


def test_loader_blocks_remote_dsn_by_default() -> None:
    extracted = extract_from_sqlite(OFFICIAL_SQLITE)
    transformed = transform_dataset(extracted)
    with pytest.raises(ValueError, match="apenas PostgreSQL local"):
        load_reference_to_postgres(
            transformed, "postgresql://user:pass@db.exemplo-remoto.supabase.co:5432/postgres"
        )


def test_official_1_7_3_load_is_idempotent_and_preserves_precision_and_nulls() -> None:
    extracted = extract_from_sqlite(OFFICIAL_SQLITE)
    transformed = transform_dataset(extracted)

    report = load_reference_to_postgres(transformed, LOCAL_DSN)
    assert report.outcome == "noop_idempotent"
    assert report.total_tables == 22
    assert report.total_rows == 25062
    assert report.inserted_rows == 0

    with psycopg.connect(LOCAL_DSN) as conn:
        with conn.cursor() as cur:
            # Verifica precisão NUMERIC em aliquota_ad_valorem
            cur.execute(
                "SELECT DISTINCT aadv_valor FROM rtc_reference.aliquota_ad_valorem WHERE release_id = %s AND aadv_valor IS NOT NULL",
                (report.release_id,),
            )
            vals = {r[0] for r in cur.fetchall()}
            assert Decimal("0.3650") in vals
            assert Decimal("3.2850") in vals

            # Verifica preservação dos 37 NULLs de Imposto Seletivo (tbto_id = 1)
            cur.execute(
                "SELECT COUNT(*) FILTER (WHERE aadv_valor IS NULL), COUNT(*) FROM rtc_reference.aliquota_ad_valorem WHERE release_id = %s AND aadv_tbto_id = 1",
                (report.release_id,),
            )
            assert cur.fetchone() == (37, 37)

            # Verifica preservação da release ativa sem duplicação
            cur.execute("SELECT COUNT(*) FROM rtc_reference.reference_releases WHERE is_active = TRUE")
            assert cur.fetchone()[0] == 1


def test_loader_rolls_back_atomically_on_mid_load_failure_and_preserves_active_release() -> None:
    extracted = extract_from_sqlite(OFFICIAL_SQLITE)
    transformed = transform_dataset(extracted)
    fake_sha = hashlib.sha256(f"rollback_{uuid.uuid4().hex}".encode()).hexdigest().upper()
    fake_tag = f"1.7.3-rollback-{uuid.uuid4().hex[:6]}"
    fake_meta = dataclasses.replace(
        transformed.metadata,
        source_repo="https://example.test/rollback",
        source_tag=fake_tag,
        sqlite_sha256=fake_sha,
    )
    fake_transformed = dataclasses.replace(transformed, metadata=fake_meta)

    with pytest.raises(RuntimeError, match="Falha simulada após carga da tabela ncm"):
        load_reference_to_postgres(fake_transformed, LOCAL_DSN, fail_after_table="ncm")

    with psycopg.connect(LOCAL_DSN) as conn:
        with conn.cursor() as cur:
            # Nenhum registro parcial em reference_releases
            cur.execute(
                "SELECT COUNT(*) FROM rtc_reference.reference_releases WHERE sqlite_sha256 = %s",
                (fake_sha,),
            )
            assert cur.fetchone()[0] == 0

            # Erro registrado em reference_sync_logs
            cur.execute(
                "SELECT outcome FROM rtc_reference.reference_sync_logs WHERE sqlite_sha256 = %s ORDER BY sync_log_id DESC LIMIT 1",
                (fake_sha,),
            )
            assert cur.fetchone()[0] == "failed"

            # Release oficial 1.7.3 continua ativa e intacta
            cur.execute(
                "SELECT source_tag, status, total_rows FROM rtc_reference.reference_releases WHERE is_active = TRUE"
            )
            assert cur.fetchone() == ("1.7.3", "active", 25062)


def test_loader_rejects_same_release_tag_with_different_sha256() -> None:
    extracted = extract_from_sqlite(OFFICIAL_SQLITE)
    transformed = transform_dataset(extracted)
    different_sha = hashlib.sha256(f"conflict_{uuid.uuid4().hex}".encode()).hexdigest().upper()
    conflict_meta = dataclasses.replace(transformed.metadata, sqlite_sha256=different_sha)
    conflict_transformed = dataclasses.replace(transformed, metadata=conflict_meta)

    with pytest.raises(ReleaseConflictError, match="Conflito de release"):
        load_reference_to_postgres(conflict_transformed, LOCAL_DSN)
