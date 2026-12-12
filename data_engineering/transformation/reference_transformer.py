"""Transformação de tipos SQLite -> PostgreSQL e validação referencial das 22 tabelas."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from data_engineering.extraction.sqlite_extractor import (
    RTC_REFERENCE_TABLES,
    ExtractedDataset,
    SourceMetadata,
)

DECIMAL_COLUMNS: frozenset[str] = frozenset(
    {"pere_valor", "alre_valor", "aadv_valor"}
)

DATE_COLUMNS: frozenset[str] = frozenset(
    {
        "tbto_inicio_vigencia",
        "tbto_fim_vigencia",
        "sitr_inicio_vigencia",
        "sitr_fim_vigencia",
        "trst_inicio_vigencia",
        "trst_fim_vigencia",
        "tmes_inicio_vigencia",
        "tmes_fim_vigencia",
        "cltr_inicio_vigencia",
        "cltr_fim_vigencia",
        "cltr_data_atualizacao",
        "anxo_inicio_vigencia",
        "anxo_fim_vigencia",
        "ncm_inicio_vigencia",
        "ncm_fim_vigencia",
        "ncma_inicio_vigencia",
        "ncma_fim_vigencia",
        "encm_inicio_vigencia",
        "encm_fim_vigencia",
        "fdlg_inicio_vigencia",
        "fdlg_fim_vigencia",
        "fdcl_inicio_vigencia",
        "fdcl_fim_vigencia",
        "trtr_inicio_vigencia",
        "trtr_fim_vigencia",
        "trcl_inicio_vigencia",
        "trcl_fim_vigencia",
        "pere_inicio_vigencia",
        "pere_fim_vigencia",
        "grdf_inicio_vigencia",
        "grdf_fim_vigencia",
        "tpdf_inicio_vigencia",
        "tpdf_fim_vigencia",
        "tdcl_inicio_vigencia",
        "tdcl_fim_vigencia",
        "alre_inicio_vigencia",
        "alre_fim_vigencia",
        "muni_inicio_vigencia",
        "muni_fim_vigencia",
        "aadv_inicio_vigencia",
        "aadv_fim_vigencia",
    }
)

BOOLEAN_COLUMNS: frozenset[str] = frozenset(
    {"tpdf_b_permite_ncm_zero", "tpdf_b_possui_tratamento_calculadora"}
)

TABLE_PRIMARY_KEYS: dict[str, str] = {
    "tributo": "tbto_id",
    "situacao_tributaria": "sitr_id",
    "tributo_situacao_tributaria": "trst_id",
    "tomador_especifico": "tmes_id",
    "classificacao_tributaria": "cltr_id",
    "anexo": "anxo_id",
    "ncm": "ncm_cd",
    "ncm_aplicavel": "ncma_id",
    "excecao_ncm_aplicavel": "encm_id",
    "fundamentacao_legal": "fdlg_id",
    "fundamentacao_classificacao": "fdcl_id",
    "tratamento_tributario": "trtr_id",
    "tratamento_classificacao": "trcl_id",
    "percentual_reducao": "pere_id",
    "grupo_dfe": "grdf_id",
    "tipo_dfe": "tpdf_id",
    "tipo_dfe_classificacao": "tdcl_id",
    "aliquota_referencia": "alre_id",
    "uf": "uf_cd",
    "municipio": "muni_cd",
    "versao_base_dado": "vrbd_id",
    "aliquota_ad_valorem": "aadv_id",
}

TABLE_FOREIGN_KEYS: dict[str, tuple[tuple[str, str, str], ...]] = {
    "tributo_situacao_tributaria": (
        ("trst_sitr_id", "situacao_tributaria", "sitr_id"),
        ("trst_tbto_id", "tributo", "tbto_id"),
    ),
    "classificacao_tributaria": (
        ("cltr_sitr_id", "situacao_tributaria", "sitr_id"),
        ("cltr_tmes_id", "tomador_especifico", "tmes_id"),
    ),
    "tipo_dfe": (("tpdf_grdf_id", "grupo_dfe", "grdf_id"),),
    "aliquota_referencia": (("alre_tbto_id", "tributo", "tbto_id"),),
    "municipio": (("muni_uf_cd", "uf", "uf_cd"),),
    "ncm_aplicavel": (
        ("ncma_cltr_id", "classificacao_tributaria", "cltr_id"),
        ("ncma_anxo_id", "anexo", "anxo_id"),
    ),
    "fundamentacao_classificacao": (
        ("fdcl_cltr_id", "classificacao_tributaria", "cltr_id"),
        ("fdcl_fdlg_id", "fundamentacao_legal", "fdlg_id"),
    ),
    "tratamento_classificacao": (
        ("trcl_cltr_id", "classificacao_tributaria", "cltr_id"),
        ("trcl_trtr_id", "tratamento_tributario", "trtr_id"),
    ),
    "percentual_reducao": (
        ("pere_cltr_id", "classificacao_tributaria", "cltr_id"),
        ("pere_tbto_id", "tributo", "tbto_id"),
    ),
    "tipo_dfe_classificacao": (
        ("tdcl_cltr_id", "classificacao_tributaria", "cltr_id"),
        ("tdcl_tpdf_id", "tipo_dfe", "tpdf_id"),
    ),
    "aliquota_ad_valorem": (
        ("aadv_tbto_id", "tributo", "tbto_id"),
        ("aadv_cltr_id", "classificacao_tributaria", "cltr_id"),
    ),
    "excecao_ncm_aplicavel": (
        ("encm_ncma_id", "ncm_aplicavel", "ncma_id"),
    ),
}


@dataclass(frozen=True)
class TransformedDataset:
    """Dataset transformado para PostgreSQL e validado referencialmente."""

    metadata: SourceMetadata
    tables: dict[str, list[dict[str, Any]]]
    row_counts: dict[str, int]
    validation_summary: dict[str, Any]


def _to_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value))


def _to_date(value: Any) -> date | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    # Aceita YYYY-MM-DD e YYYY-MM-DDTHH:MM:SS (observado em MUNICIPIO)
    date_part = text[:10]
    return date.fromisoformat(date_part)


def _to_timestamp(value: Any) -> datetime:
    text = str(value).strip()
    if len(text) == 10:
        return datetime.fromisoformat(f"{text}T00:00:00+00:00")
    normalized = text.replace(" ", "T")
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _transform_row(pg_table: str, row: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for col_raw, val in row.items():
        col = col_raw.lower()
        if col in DECIMAL_COLUMNS:
            out[col] = _to_decimal(val)
        elif col in DATE_COLUMNS:
            out[col] = _to_date(val)
        elif col in BOOLEAN_COLUMNS:
            out[col] = None if val is None else bool(val)
        elif pg_table == "versao_base_dado" and col == "vrbd_data":
            out["vrbd_data_raw"] = str(val)
            out["vrbd_data"] = _to_timestamp(val)
        else:
            out[col] = val
    return out


def transform_dataset(extracted: ExtractedDataset) -> TransformedDataset:
    """Transforma as 22 tabelas para tipos PostgreSQL e valida PKs e FKs."""
    transformed_tables: dict[str, list[dict[str, Any]]] = {}
    row_counts: dict[str, int] = {}
    pk_sets: dict[str, set[Any]] = {}

    for sqlite_table in RTC_REFERENCE_TABLES:
        pg_table = sqlite_table.lower()
        raw_rows = extracted.tables[sqlite_table]
        pk_col = TABLE_PRIMARY_KEYS[pg_table]

        converted = [_transform_row(pg_table, r) for r in raw_rows]

        # Validação de unicidade de PK (sem exigir unicidade em cltr_cd)
        seen_pks: set[Any] = set()
        for r in converted:
            pk_val = r[pk_col]
            if pk_val is None:
                raise ValueError(f"PK nula encontrada em {pg_table}.{pk_col}")
            if pk_val in seen_pks:
                raise ValueError(f"PK duplicada encontrada em {pg_table}.{pk_col}={pk_val!r}")
            seen_pks.add(pk_val)

        transformed_tables[pg_table] = converted
        row_counts[pg_table] = len(converted)
        pk_sets[pg_table] = seen_pks

    # Validação de todas as FKs internas entre as 22 tabelas
    fk_checked = 0
    for pg_table, fks in TABLE_FOREIGN_KEYS.items():
        for fk_col, ref_table, _ref_col in fks:
            valid_targets = pk_sets[ref_table]
            for r in transformed_tables[pg_table]:
                fk_val = r.get(fk_col)
                if fk_val is not None:
                    fk_checked += 1
                    if fk_val not in valid_targets:
                        raise ValueError(
                            f"FK órfã em {pg_table}.{fk_col}={fk_val!r} -> {ref_table}"
                        )

    validation_summary = {
        "tables_transformed": len(transformed_tables),
        "total_rows": sum(row_counts.values()),
        "foreign_key_references_verified": fk_checked,
        "foreign_key_orphans": 0,
        "decimal_columns_converted": sorted(DECIMAL_COLUMNS),
    }

    return TransformedDataset(
        metadata=extracted.metadata,
        tables=transformed_tables,
        row_counts=row_counts,
        validation_summary=validation_summary,
    )
