"""Testes da reconciliação canônica entre SQLite oficial 1.7.3 e PostgreSQL local."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import psycopg
import pytest

from data_engineering.validation import (
    canonicalize_value,
    compute_record_hash,
    reconcile_sqlite_and_postgres,
    resolve_official_release,
)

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


def test_canonicalize_value_preserves_types_nulls_decimals_and_strings() -> None:
    # NULL distinto de string vazia, zero e False
    assert canonicalize_value(None) != canonicalize_value("")
    assert canonicalize_value(None) != canonicalize_value(0)
    assert canonicalize_value(None) != canonicalize_value(False)
    assert canonicalize_value(False) != canonicalize_value(0)
    assert canonicalize_value(True) != canonicalize_value(1)

    # Decimais comparados numericamente sem ruído de zeros à direita nem arredondamento
    assert canonicalize_value(Decimal("0.3650")) == canonicalize_value(Decimal("0.365"))
    assert canonicalize_value(Decimal("100.0000")) == canonicalize_value(Decimal("100"))
    assert canonicalize_value(Decimal("0.0000")) == canonicalize_value(Decimal("0"))
    assert canonicalize_value(Decimal("0.365")) != canonicalize_value(Decimal("0.3651"))

    # Preservação integral de acentos, espaços e caracteres especiais
    assert canonicalize_value("  Ação / Alíquota 60%\n") != canonicalize_value("Ação / Alíquota 60%")
    assert canonicalize_value(date(2026, 1, 1)) == {"t": "date", "v": "2026-01-01"}
    assert canonicalize_value(datetime(2026, 11, 26, 0, 0, tzinfo=timezone.utc)) == {
        "t": "ts",
        "v": "2026-11-26T00:00:00+00:00",
    }

    h1 = compute_record_hash({"a": Decimal("0.3650"), "b": None, "c": "Arroz"}, ["a", "b", "c"])
    h2 = compute_record_hash({"a": Decimal("0.365"), "b": None, "c": "Arroz"}, ["a", "b", "c"])
    assert h1 == h2


def test_reconciler_blocks_remote_dsn() -> None:
    with pytest.raises(ValueError, match="apenas em PostgreSQL local"):
        resolve_official_release("postgresql://user:pass@db.remoto.supabase.co:5432/postgres")


@pytest.mark.skipif(
    not (_pg_local_available() and OFFICIAL_SQLITE.exists()),
    reason="PostgreSQL local (127.0.0.1:54322) ou SQLite oficial 1.7.3 indisponível.",
)
def test_canonical_reconciliation_official_1_7_3_matches_100_percent() -> None:
    release = resolve_official_release(LOCAL_DSN)
    assert release.source_tag == "1.7.3"
    assert release.source_commit_sha == "354241487cc78173aa4836084b4a29c4da29d353"
    assert release.sqlite_sha256 == "2106EFF0E4FBAAC61BEE183A1F3A00914FE07BAACC2D361F091F8C794439CD52"
    assert release.active_releases_count == 1
    assert release.is_active is True

    report = reconcile_sqlite_and_postgres(OFFICIAL_SQLITE, LOCAL_DSN)
    assert report.verdict == "APROVADO"
    assert report.total_tables == 22
    assert report.tables_matched == 22
    assert report.total_sqlite_rows == 25062
    assert report.total_postgres_rows == 25062
    assert report.total_matched_rows == 25062
    assert report.total_missing_in_postgres == 0
    assert report.total_extra_in_postgres == 0
    assert report.total_divergent_fields == 0
    assert all(
        t.status == "MATCH" and t.sqlite_table_sha256 == t.postgres_table_sha256
        for t in report.tables
    )
