"""Testes de integração do pipeline ETL (modo dry-run local, sem conexão Supabase)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from data_engineering.extraction import RTC_REFERENCE_TABLES, extract_from_sqlite
from data_engineering.loading import DryRunReferenceRegistry, run_dry_run_load
from data_engineering.transformation import transform_dataset

OFFICIAL_SQLITE = Path(
    r"C:\Meus Projetos\Python\Aplicativos\Serwer\Desktop\RTC-Fontes-Oficiais"
    r"\calculadora-rtc-regime-regular\calculadora\db\calculadora-pro.db"
)


@pytest.mark.skipif(
    not OFFICIAL_SQLITE.exists(),
    reason="SQLite oficial da release 1.7.3 não encontrado no caminho externo local.",
)
def test_etl_dry_run_against_official_sqlite_1_7_3() -> None:
    extracted = extract_from_sqlite(OFFICIAL_SQLITE)

    assert extracted.integrity_ok is True
    assert extracted.foreign_key_errors == 0
    assert len(extracted.tables) == 22
    assert set(extracted.tables.keys()) == set(RTC_REFERENCE_TABLES)
    assert sum(extracted.row_counts.values()) == 25062
    assert extracted.metadata.flyway_max_version == "V0074"

    transformed = transform_dataset(extracted)
    assert transformed.validation_summary["tables_transformed"] == 22
    assert transformed.validation_summary["total_rows"] == 25062
    assert transformed.validation_summary["foreign_key_orphans"] == 0

    # Verifica conversão Decimal exata sem ruído de ponto flutuante
    aadv_rows = transformed.tables["aliquota_ad_valorem"]
    non_null_vals = {r["aadv_valor"] for r in aadv_rows if r["aadv_valor"] is not None}
    assert Decimal("0.365") in non_null_vals
    assert Decimal("3.285") in non_null_vals

    # Verifica preservação de NULL nas 37 alíquotas de IS (tbto_id = 1)
    is_rows = [r for r in aadv_rows if r["aadv_tbto_id"] == 1]
    assert len(is_rows) == 37
    assert all(r["aadv_valor"] is None for r in is_rows)

    # Verifica normalização de datas em MUNICIPIO (formato ISO com T00:00:00)
    muni_rows = transformed.tables["municipio"]
    assert len(muni_rows) == 5573
    assert all(isinstance(r["muni_inicio_vigencia"], date) for r in muni_rows)

    # Verifica preservação de cltr_id sem exigir unicidade de cltr_cd
    cltr_rows = transformed.tables["classificacao_tributaria"]
    assert len(cltr_rows) == 202
    assert len({r["cltr_id"] for r in cltr_rows}) == 202

    # Verifica idempotência no modo dry-run
    registry = DryRunReferenceRegistry()
    first = run_dry_run_load(transformed, registry)
    assert first.execution_mode == "dry_run"
    assert first.outcome == "success"
    assert first.planned_upserts == 25062
    assert len(registry.releases) == 1
    assert len(registry.sync_logs) == 1

    second = run_dry_run_load(transformed, registry)
    assert second.outcome == "noop_idempotent"
    assert second.planned_upserts == 0
    assert len(registry.releases) == 1
    assert len(registry.sync_logs) == 2
