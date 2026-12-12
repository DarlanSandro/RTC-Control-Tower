"""Extrator somente leitura das 22 tabelas oficiais do SQLite da Receita Federal."""

from __future__ import annotations

import hashlib
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Ordem topológica obrigatória respeitando todas as FKs entre as 22 tabelas
RTC_REFERENCE_TABLES: tuple[str, ...] = (
    # Nível 1 — tabelas raiz
    "TRIBUTO",
    "SITUACAO_TRIBUTARIA",
    "TOMADOR_ESPECIFICO",
    "ANEXO",
    "NCM",
    "FUNDAMENTACAO_LEGAL",
    "TRATAMENTO_TRIBUTARIO",
    "GRUPO_DFE",
    "UF",
    "VERSAO_BASE_DADO",
    # Nível 2 — dependem do nível 1
    "TRIBUTO_SITUACAO_TRIBUTARIA",
    "CLASSIFICACAO_TRIBUTARIA",
    "TIPO_DFE",
    "ALIQUOTA_REFERENCIA",
    "MUNICIPIO",
    # Nível 3 — dependem do nível 2
    "NCM_APLICAVEL",
    "FUNDAMENTACAO_CLASSIFICACAO",
    "TRATAMENTO_CLASSIFICACAO",
    "PERCENTUAL_REDUCAO",
    "TIPO_DFE_CLASSIFICACAO",
    "ALIQUOTA_AD_VALOREM",
    # Nível 4 — depende do nível 3
    "EXCECAO_NCM_APLICAVEL",
)


@dataclass(frozen=True)
class SourceMetadata:
    """Metadados rastreáveis do artefato SQLite oficial extraído."""

    source_repo: str
    source_tag: str
    source_commit_sha: str
    sqlite_path: str
    sqlite_sha256: str
    sqlite_size_bytes: int
    flyway_max_version: str


@dataclass(frozen=True)
class ExtractedDataset:
    """Conjunto de dados brutos extraído em modo somente leitura do SQLite."""

    metadata: SourceMetadata
    tables: dict[str, list[dict[str, Any]]]
    row_counts: dict[str, int]
    integrity_ok: bool
    foreign_key_errors: int


def _compute_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def extract_from_sqlite(
    db_path: Path,
    *,
    source_repo: str = "https://github.com/ReceitaFederal/calculadora-rtc-regime-regular",
    source_tag: str = "1.7.3",
    source_commit_sha: str = "354241487cc78173aa4836084b4a29c4da29d353",
    tables_to_extract: tuple[str, ...] = RTC_REFERENCE_TABLES,
) -> ExtractedDataset:
    """Abre o SQLite em modo somente leitura, valida integridade e extrai as 22 tabelas."""
    resolved = db_path.resolve()
    if not resolved.exists():
        raise FileNotFoundError(f"Arquivo SQLite oficial não encontrado: {resolved}")

    sqlite_sha256 = _compute_sha256(resolved)
    sqlite_size_bytes = resolved.stat().st_size

    uri = f"file:{resolved.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.cursor()

        integrity_rows = [r[0] for r in cur.execute("PRAGMA integrity_check").fetchall()]
        integrity_ok = integrity_rows == ["ok"]
        if not integrity_ok:
            raise ValueError(f"Falha em PRAGMA integrity_check: {integrity_rows}")

        fk_errors = cur.execute("PRAGMA foreign_key_check").fetchall()
        if fk_errors:
            raise ValueError(f"Falha em PRAGMA foreign_key_check: {len(fk_errors)} violação(ões)")

        existing = {
            r[0].upper()
            for r in cur.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        }
        missing = [t for t in tables_to_extract if t.upper() not in existing]
        if missing:
            raise ValueError(f"Tabelas obrigatórias ausentes no SQLite: {missing}")

        flyway_max_version = "UNKNOWN"
        if "VERSAO_BASE_DADO" in existing:
            row = cur.execute(
                "SELECT VRBD_VERSAO_BASE_DADO FROM VERSAO_BASE_DADO ORDER BY VRBD_ID DESC LIMIT 1"
            ).fetchone()
            if row and row[0]:
                flyway_max_version = str(row[0])

        extracted_tables: dict[str, list[dict[str, Any]]] = {}
        row_counts: dict[str, int] = {}
        for table in tables_to_extract:
            rows = [dict(r) for r in cur.execute(f'SELECT * FROM "{table}"').fetchall()]
            extracted_tables[table] = rows
            row_counts[table] = len(rows)

        metadata = SourceMetadata(
            source_repo=source_repo,
            source_tag=source_tag,
            source_commit_sha=source_commit_sha,
            sqlite_path=str(resolved),
            sqlite_sha256=sqlite_sha256,
            sqlite_size_bytes=sqlite_size_bytes,
            flyway_max_version=flyway_max_version,
        )
        return ExtractedDataset(
            metadata=metadata,
            tables=extracted_tables,
            row_counts=row_counts,
            integrity_ok=integrity_ok,
            foreign_key_errors=len(fk_errors),
        )
    finally:
        conn.close()
