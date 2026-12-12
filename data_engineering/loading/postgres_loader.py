"""Carregador PostgreSQL transacional, parametrizado e idempotente para rtc_reference."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlparse

import psycopg
from psycopg import sql

from data_engineering.extraction.sqlite_extractor import RTC_REFERENCE_TABLES
from data_engineering.transformation.reference_transformer import TransformedDataset

DEFAULT_B0001_SHA256 = "E2C17A2AC4D73BD114368F431DD8649DDC4FCC9D6A75587758B4616FFE452E35"


class ReleaseConflictError(RuntimeError):
    """Levantada quando existe release com mesmo (source_repo, source_tag) e SHA-256 distinto."""


@dataclass(frozen=True)
class PostgresLoadReport:
    """Relatório estruturado da carga efetiva (ou noop idempotente) no PostgreSQL."""

    outcome: str  # 'success' | 'noop_idempotent'
    release_id: int
    source_tag: str
    source_commit_sha: str
    sqlite_sha256: str
    flyway_max_version: str
    total_tables: int
    total_rows: int
    inserted_rows: int
    table_counts: dict[str, int]
    loaded_at: str


def _assert_local_dsn(dsn: str) -> None:
    parsed = urlparse(dsn)
    host = (parsed.hostname or "").lower()
    if host not in {"127.0.0.1", "localhost"}:
        raise ValueError(
            f"Conexão bloqueada por segurança: apenas PostgreSQL local (127.0.0.1/localhost) "
            f"é permitido nesta etapa. Host recebido: {host!r}"
        )


def load_reference_to_postgres(
    transformed: TransformedDataset,
    dsn: str,
    *,
    b0001_sha256: str = DEFAULT_B0001_SHA256,
    allow_remote: bool = False,
    fail_after_table: str | None = None,
) -> PostgresLoadReport:
    """Carrega as 22 tabelas transformadas em rtc_reference de forma transacional e idempotente."""
    if not allow_remote:
        _assert_local_dsn(dsn)

    meta = transformed.metadata
    pg_tables = tuple(t.lower() for t in RTC_REFERENCE_TABLES)
    expected_total = sum(transformed.row_counts.values())
    started_at = datetime.now(timezone.utc)

    with psycopg.connect(dsn) as conn:
        # 1. Valida existência das 22 tabelas de destino
        with conn.cursor() as cur:
            cur.execute(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'rtc_reference'"
            )
            existing_tables = {r[0] for r in cur.fetchall()}
            missing = [t for t in pg_tables if t not in existing_tables]
            if missing:
                raise RuntimeError(f"Tabelas ausentes em rtc_reference: {missing}")

            # 2. Verifica se a mesma release (por sqlite_sha256) já está carregada e ativa
            cur.execute(
                """
                SELECT release_id, status, total_rows
                FROM rtc_reference.reference_releases
                WHERE sqlite_sha256 = %s
                """,
                (meta.sqlite_sha256,),
            )
            existing_by_sha = cur.fetchone()
            if existing_by_sha is not None:
                rel_id, status, _stored_total = existing_by_sha
                if status == "active":
                    # Confirma integridade das contagens antes de declarar noop_idempotent
                    actual_counts: dict[str, int] = {}
                    for tbl in pg_tables:
                        cur.execute(
                            sql.SQL("SELECT COUNT(*) FROM rtc_reference.{} WHERE release_id = %s").format(
                                sql.Identifier(tbl)
                            ),
                            (rel_id,),
                        )
                        actual_counts[tbl] = int(cur.fetchone()[0])

                    if actual_counts != transformed.row_counts:
                        raise RuntimeError(
                            f"Release ativa {rel_id} ({meta.sqlite_sha256}) apresenta divergência de contagens."
                        )

                    finished_at = datetime.now(timezone.utc)
                    cur.execute(
                        """
                        INSERT INTO rtc_reference.reference_sync_logs (
                            release_id, execution_mode, source_tag, source_commit_sha,
                            sqlite_sha256, started_at, finished_at, outcome,
                            table_counts, validation_summary, error_message
                        )
                        VALUES (%s, 'load', %s, %s, %s, %s, %s, 'noop_idempotent', %s::jsonb, %s::jsonb, NULL)
                        """,
                        (
                            rel_id,
                            meta.source_tag,
                            meta.source_commit_sha,
                            meta.sqlite_sha256,
                            started_at,
                            finished_at,
                            json.dumps(actual_counts),
                            json.dumps(transformed.validation_summary),
                        ),
                    )
                    conn.commit()
                    return PostgresLoadReport(
                        outcome="noop_idempotent",
                        release_id=int(rel_id),
                        source_tag=meta.source_tag,
                        source_commit_sha=meta.source_commit_sha,
                        sqlite_sha256=meta.sqlite_sha256,
                        flyway_max_version=meta.flyway_max_version,
                        total_tables=len(pg_tables),
                        total_rows=sum(actual_counts.values()),
                        inserted_rows=0,
                        table_counts=actual_counts,
                        loaded_at=finished_at.isoformat(),
                    )

            # 3. Verifica conflito: mesmo (source_repo, source_tag) com SHA-256 diferente
            cur.execute(
                """
                SELECT release_id, sqlite_sha256, status
                FROM rtc_reference.reference_releases
                WHERE source_repo = %s
                  AND source_tag = %s
                  AND sqlite_sha256 <> %s
                """,
                (meta.source_repo, meta.source_tag, meta.sqlite_sha256),
            )
            conflict = cur.fetchone()
            if conflict is not None:
                raise ReleaseConflictError(
                    f"Conflito de release para ({meta.source_repo}, {meta.source_tag}): "
                    f"release_id={conflict[0]} possui SHA-256={conflict[1]} diferente de {meta.sqlite_sha256}"
                )

        # 4. Carga transacional atômica (rollback completo em caso de qualquer erro)
        try:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO rtc_reference.reference_releases (
                            source_repo, source_tag, source_commit_sha, b0001_sha256,
                            sqlite_sha256, sqlite_size_bytes, flyway_max_version,
                            total_tables, total_rows, row_counts, status, is_active, extracted_at
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, 'staged', FALSE, %s)
                        RETURNING release_id
                        """,
                        (
                            meta.source_repo,
                            meta.source_tag,
                            meta.source_commit_sha,
                            b0001_sha256,
                            meta.sqlite_sha256,
                            meta.sqlite_size_bytes,
                            meta.flyway_max_version,
                            len(pg_tables),
                            expected_total,
                            json.dumps(transformed.row_counts),
                            started_at,
                        ),
                    )
                    release_id = int(cur.fetchone()[0])

                    inserted_counts: dict[str, int] = {}
                    for tbl in pg_tables:
                        rows = transformed.tables[tbl]
                        if rows:
                            col_names = list(rows[0].keys())
                            all_cols = ["release_id", *col_names]
                            insert_stmt = sql.SQL(
                                "INSERT INTO rtc_reference.{} ({}) VALUES ({})"
                            ).format(
                                sql.Identifier(tbl),
                                sql.SQL(", ").join(sql.Identifier(c) for c in all_cols),
                                sql.SQL(", ").join(sql.Placeholder() for _ in all_cols),
                            )
                            params = [
                                tuple([release_id, *(r[c] for c in col_names)])
                                for r in rows
                            ]
                            cur.executemany(insert_stmt, params)

                        cur.execute(
                            sql.SQL("SELECT COUNT(*) FROM rtc_reference.{} WHERE release_id = %s").format(
                                sql.Identifier(tbl)
                            ),
                            (release_id,),
                        )
                        loaded_cnt = int(cur.fetchone()[0])
                        if loaded_cnt != len(rows):
                            raise RuntimeError(
                                f"Divergência de carga em {tbl}: esperado {len(rows)}, carregado {loaded_cnt}"
                            )
                        inserted_counts[tbl] = loaded_cnt

                        if fail_after_table and tbl == fail_after_table:
                            raise RuntimeError(f"Falha simulada após carga da tabela {tbl}")

                    # Promove nova release atomicamente preservando versões anteriores
                    cur.execute(
                        """
                        UPDATE rtc_reference.reference_releases
                        SET status = 'superseded', is_active = FALSE
                        WHERE is_active = TRUE
                        """
                    )
                    cur.execute(
                        """
                        UPDATE rtc_reference.reference_releases
                        SET status = 'active', is_active = TRUE, loaded_at = NOW()
                        WHERE release_id = %s
                        """,
                        (release_id,),
                    )

                    finished_at = datetime.now(timezone.utc)
                    cur.execute(
                        """
                        INSERT INTO rtc_reference.reference_sync_logs (
                            release_id, execution_mode, source_tag, source_commit_sha,
                            sqlite_sha256, started_at, finished_at, outcome,
                            table_counts, validation_summary, error_message
                        )
                        VALUES (%s, 'load', %s, %s, %s, %s, %s, 'success', %s::jsonb, %s::jsonb, NULL)
                        """,
                        (
                            release_id,
                            meta.source_tag,
                            meta.source_commit_sha,
                            meta.sqlite_sha256,
                            started_at,
                            finished_at,
                            json.dumps(inserted_counts),
                            json.dumps(transformed.validation_summary),
                        ),
                    )

            return PostgresLoadReport(
                outcome="success",
                release_id=release_id,
                source_tag=meta.source_tag,
                source_commit_sha=meta.source_commit_sha,
                sqlite_sha256=meta.sqlite_sha256,
                flyway_max_version=meta.flyway_max_version,
                total_tables=len(pg_tables),
                total_rows=sum(inserted_counts.values()),
                inserted_rows=sum(inserted_counts.values()),
                table_counts=inserted_counts,
                loaded_at=finished_at.isoformat(),
            )
        except Exception as exc:
            # Registra a falha em transação separada após o rollback automático da carga
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO rtc_reference.reference_sync_logs (
                        release_id, execution_mode, source_tag, source_commit_sha,
                        sqlite_sha256, started_at, finished_at, outcome,
                        table_counts, validation_summary, error_message
                    )
                    VALUES (NULL, 'load', %s, %s, %s, %s, %s, 'failed', '{}'::jsonb, %s::jsonb, %s)
                    """,
                    (
                        meta.source_tag,
                        meta.source_commit_sha,
                        meta.sqlite_sha256,
                        started_at,
                        datetime.now(timezone.utc),
                        json.dumps(transformed.validation_summary),
                        str(exc)[:1000],
                    ),
                )
            conn.commit()
            raise
