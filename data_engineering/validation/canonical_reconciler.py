"""Reconciliação canônica somente-leitura entre SQLite oficial 1.7.3 e PostgreSQL local."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import psycopg
from psycopg import sql

from data_engineering.extraction.sqlite_extractor import (
    RTC_REFERENCE_TABLES,
    extract_from_sqlite,
)
from data_engineering.transformation.reference_transformer import (
    TABLE_PRIMARY_KEYS,
    transform_dataset,
)


@dataclass(frozen=True)
class ResolvedRelease:
    """Release oficial resolvida dinamicamente pelos metadados (sem ID fixo)."""

    release_id: int
    source_repo: str
    source_tag: str
    source_commit_sha: str
    sqlite_sha256: str
    flyway_max_version: str
    status: str
    is_active: bool
    total_rows: int
    active_releases_count: int
    total_releases_count: int


@dataclass(frozen=True)
class FieldDivergence:
    """Detalhe exato de uma divergência de campo entre SQLite e PostgreSQL."""

    table: str
    primary_key: Any
    column: str
    sqlite_value: Any
    postgres_value: Any


@dataclass(frozen=True)
class TableReconciliationResult:
    """Resultado detalhado da reconciliação canônica de uma tabela."""

    table: str
    primary_key_column: str
    columns_compared: list[str]
    sqlite_rows: int
    postgres_rows: int
    matched_rows: int
    missing_in_postgres: int
    extra_in_postgres: int
    divergent_fields: int
    sqlite_table_sha256: str
    postgres_table_sha256: str
    status: str  # 'MATCH' | 'MISMATCH'
    sample_divergences: list[dict[str, Any]]


@dataclass(frozen=True)
class CanonicalReconciliationReport:
    """Relatório completo da reconciliação canônica das 22 tabelas."""

    executed_at: str
    verdict: str  # 'APROVADO' | 'APROVADO COM RESSALVAS' | 'REPROVADO'
    release: ResolvedRelease
    total_tables: int
    tables_matched: int
    total_sqlite_rows: int
    total_postgres_rows: int
    total_matched_rows: int
    total_missing_in_postgres: int
    total_extra_in_postgres: int
    total_divergent_fields: int
    tables: list[TableReconciliationResult]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _assert_local_dsn(dsn: str) -> None:
    parsed = urlparse(dsn)
    host = (parsed.hostname or "").lower()
    if host not in {"127.0.0.1", "localhost"}:
        raise ValueError(
            f"Conexão bloqueada: reconciliação permitida apenas em PostgreSQL local. Host: {host!r}"
        )


def _canonical_decimal_str(value: Decimal) -> str:
    """Normaliza Decimal numericamente sem arredondar e sem zeros artificiais à direita."""
    if value == 0:
        return "0"
    # format(..., 'f') evita notação científica (ex.: 1E+2) preservando todos os dígitos significativos
    normalized = format(value.normalize(), "f")
    if "." in normalized:
        normalized = normalized.rstrip("0").rstrip(".")
    return normalized


def canonicalize_value(value: Any) -> dict[str, Any]:
    """Serialização tipada e determinística que distingue NULL, bool, int, Decimal, date, datetime e str."""
    if value is None:
        return {"t": "null"}
    if isinstance(value, bool):
        return {"t": "bool", "v": value}
    if isinstance(value, int):
        return {"t": "int", "v": value}
    if isinstance(value, Decimal):
        return {"t": "dec", "v": _canonical_decimal_str(value)}
    if isinstance(value, datetime):
        dt_utc = value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return {"t": "ts", "v": dt_utc.isoformat()}
    if isinstance(value, date):
        return {"t": "date", "v": value.isoformat()}
    if isinstance(value, str):
        return {"t": "str", "v": value}
    return {"t": type(value).__name__, "v": str(value)}


def compute_record_hash(record: dict[str, Any], columns: list[str]) -> str:
    """Calcula SHA-256 canônico determinístico de um registro para uma lista ordenada de colunas."""
    canonical_payload = {col: canonicalize_value(record.get(col)) for col in columns}
    encoded = json.dumps(
        canonical_payload,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest().upper()


def _compute_table_hash(ordered_pk_hashes: list[tuple[Any, str]]) -> str:
    """Calcula SHA-256 agregado da tabela a partir da sequência ordenada por PK."""
    payload = [
        [canonicalize_value(pk), rec_hash]
        for pk, rec_hash in ordered_pk_hashes
    ]
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest().upper()


def resolve_official_release(
    dsn: str,
    *,
    source_repo: str = "https://github.com/ReceitaFederal/calculadora-rtc-regime-regular",
    source_tag: str = "1.7.3",
    source_commit_sha: str = "354241487cc78173aa4836084b4a29c4da29d353",
    sqlite_sha256: str = "2106EFF0E4FBAAC61BEE183A1F3A00914FE07BAACC2D361F091F8C794439CD52",
) -> ResolvedRelease:
    """Resolve dinamicamente a release oficial pelos metadados (sem ID fixo e sem MAX(release_id))."""
    _assert_local_dsn(dsn)
    with psycopg.connect(dsn) as conn:
        conn.read_only = True
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) FILTER (WHERE is_active = TRUE), COUNT(*) FROM rtc_reference.reference_releases"
            )
            active_cnt, total_cnt = [int(x) for x in cur.fetchone()]

            cur.execute(
                """
                SELECT release_id, source_repo, source_tag, source_commit_sha,
                       sqlite_sha256, flyway_max_version, status, is_active, total_rows
                FROM rtc_reference.reference_releases
                WHERE source_repo = %s
                  AND source_tag = %s
                  AND source_commit_sha = %s
                  AND sqlite_sha256 = %s
                  AND status = 'active'
                  AND is_active = TRUE
                """,
                (source_repo, source_tag, source_commit_sha, sqlite_sha256),
            )
            matches = cur.fetchall()
            if len(matches) != 1:
                raise RuntimeError(
                    f"Esperada exatamente 1 release oficial ativa para {source_tag} ({sqlite_sha256}), "
                    f"encontradas: {len(matches)}"
                )
            row = matches[0]
            return ResolvedRelease(
                release_id=int(row[0]),
                source_repo=str(row[1]),
                source_tag=str(row[2]),
                source_commit_sha=str(row[3]),
                sqlite_sha256=str(row[4]),
                flyway_max_version=str(row[5]),
                status=str(row[6]),
                is_active=bool(row[7]),
                total_rows=int(row[8]),
                active_releases_count=active_cnt,
                total_releases_count=total_cnt,
            )


def reconcile_sqlite_and_postgres(
    sqlite_path: Path,
    dsn: str,
    *,
    source_repo: str = "https://github.com/ReceitaFederal/calculadora-rtc-regime-regular",
    source_tag: str = "1.7.3",
    source_commit_sha: str = "354241487cc78173aa4836084b4a29c4da29d353",
    max_divergence_samples: int = 20,
) -> CanonicalReconciliationReport:
    """Executa reconciliação canônica integral (somente leitura) das 22 tabelas."""
    _assert_local_dsn(dsn)

    extracted = extract_from_sqlite(
        sqlite_path,
        source_repo=source_repo,
        source_tag=source_tag,
        source_commit_sha=source_commit_sha,
    )
    transformed = transform_dataset(extracted)

    release = resolve_official_release(
        dsn,
        source_repo=source_repo,
        source_tag=source_tag,
        source_commit_sha=source_commit_sha,
        sqlite_sha256=transformed.metadata.sqlite_sha256,
    )

    table_results: list[TableReconciliationResult] = []

    with psycopg.connect(dsn) as conn:
        conn.read_only = True
        with conn.cursor() as cur:
            for sqlite_tbl in RTC_REFERENCE_TABLES:
                pg_tbl = sqlite_tbl.lower()
                pk_col = TABLE_PRIMARY_KEYS[pg_tbl]
                sqlite_rows = transformed.tables[pg_tbl]

                # Descobre colunas reais no PostgreSQL (excluindo release_id)
                cur.execute(
                    """
                    SELECT column_name
                    FROM information_schema.columns
                    WHERE table_schema = 'rtc_reference'
                      AND table_name = %s
                      AND column_name <> 'release_id'
                    ORDER BY ordinal_position
                    """,
                    (pg_tbl,),
                )
                pg_cols = [r[0] for r in cur.fetchall()]
                sqlite_cols = list(sqlite_rows[0].keys()) if sqlite_rows else pg_cols
                if set(pg_cols) != set(sqlite_cols):
                    raise RuntimeError(
                        f"Colunas divergentes em {pg_tbl}: SQLite={sorted(sqlite_cols)} vs PG={sorted(pg_cols)}"
                    )
                cols_ordered = list(pg_cols)

                # Lê registros do PostgreSQL ordenados por PK
                select_stmt = sql.SQL(
                    "SELECT {} FROM rtc_reference.{} WHERE release_id = %s ORDER BY {}"
                ).format(
                    sql.SQL(", ").join(sql.Identifier(c) for c in cols_ordered),
                    sql.Identifier(pg_tbl),
                    sql.Identifier(pk_col),
                )
                cur.execute(select_stmt, (release.release_id,))
                pg_rows = [dict(zip(cols_ordered, r)) for r in cur.fetchall()]

                # Ordena SQLite pela mesma PK
                sqlite_by_pk = {r[pk_col]: r for r in sorted(sqlite_rows, key=lambda x: x[pk_col])}
                pg_by_pk = {r[pk_col]: r for r in pg_rows}

                sqlite_pk_hashes = [
                    (pk, compute_record_hash(rec, cols_ordered))
                    for pk, rec in sqlite_by_pk.items()
                ]
                pg_pk_hashes = [
                    (pk, compute_record_hash(rec, cols_ordered))
                    for pk, rec in pg_by_pk.items()
                ]

                sqlite_table_hash = _compute_table_hash(sqlite_pk_hashes)
                pg_table_hash = _compute_table_hash(pg_pk_hashes)

                sqlite_pks = set(sqlite_by_pk.keys())
                pg_pks = set(pg_by_pk.keys())
                missing_pks = sorted(sqlite_pks - pg_pks)
                extra_pks = sorted(pg_pks - sqlite_pks)
                common_pks = sorted(sqlite_pks & pg_pks)

                sqlite_hash_map = dict(sqlite_pk_hashes)
                pg_hash_map = dict(pg_pk_hashes)

                matched_rows = 0
                divergent_fields = 0
                samples: list[dict[str, Any]] = []

                for pk in common_pks:
                    if sqlite_hash_map[pk] == pg_hash_map[pk]:
                        matched_rows += 1
                    else:
                        s_rec = sqlite_by_pk[pk]
                        p_rec = pg_by_pk[pk]
                        for col in cols_ordered:
                            sc = canonicalize_value(s_rec.get(col))
                            pc = canonicalize_value(p_rec.get(col))
                            if sc != pc:
                                divergent_fields += 1
                                if len(samples) < max_divergence_samples:
                                    samples.append(
                                        asdict(
                                            FieldDivergence(
                                                table=pg_tbl,
                                                primary_key=pk,
                                                column=col,
                                                sqlite_value=sc,
                                                postgres_value=pc,
                                            )
                                        )
                                    )

                is_match = (
                    len(missing_pks) == 0
                    and len(extra_pks) == 0
                    and divergent_fields == 0
                    and sqlite_table_hash == pg_table_hash
                )

                table_results.append(
                    TableReconciliationResult(
                        table=pg_tbl,
                        primary_key_column=pk_col,
                        columns_compared=cols_ordered,
                        sqlite_rows=len(sqlite_rows),
                        postgres_rows=len(pg_rows),
                        matched_rows=matched_rows,
                        missing_in_postgres=len(missing_pks),
                        extra_in_postgres=len(extra_pks),
                        divergent_fields=divergent_fields,
                        sqlite_table_sha256=sqlite_table_hash,
                        postgres_table_sha256=pg_table_hash,
                        status="MATCH" if is_match else "MISMATCH",
                        sample_divergences=samples,
                    )
                )

    tables_matched = sum(1 for t in table_results if t.status == "MATCH")
    total_missing = sum(t.missing_in_postgres for t in table_results)
    total_extra = sum(t.extra_in_postgres for t in table_results)
    total_div = sum(t.divergent_fields for t in table_results)

    verdict = (
        "APROVADO"
        if (
            tables_matched == len(table_results)
            and total_missing == 0
            and total_extra == 0
            and total_div == 0
        )
        else "REPROVADO"
    )

    return CanonicalReconciliationReport(
        executed_at=datetime.now(timezone.utc).isoformat(),
        verdict=verdict,
        release=release,
        total_tables=len(table_results),
        tables_matched=tables_matched,
        total_sqlite_rows=sum(t.sqlite_rows for t in table_results),
        total_postgres_rows=sum(t.postgres_rows for t in table_results),
        total_matched_rows=sum(t.matched_rows for t in table_results),
        total_missing_in_postgres=total_missing,
        total_extra_in_postgres=total_extra,
        total_divergent_fields=total_div,
        tables=table_results,
    )
