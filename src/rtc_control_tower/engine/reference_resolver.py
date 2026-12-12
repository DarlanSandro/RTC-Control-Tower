"""Resolução inequívoca da release oficial em rtc_reference (somente leitura)."""

from __future__ import annotations

from urllib.parse import urlparse

import psycopg

from rtc_control_tower.engine.engine_result import ReferenceReleaseMetadata

OFFICIAL_SOURCE_TAG = "1.7.3"
OFFICIAL_COMMIT_SHA = "354241487cc78173aa4836084b4a29c4da29d353"
OFFICIAL_SQLITE_SHA256 = (
    "2106EFF0E4FBAAC61BEE183A1F3A00914FE07BAACC2D361F091F8C794439CD52"
)
DEFAULT_LOCAL_POSTGRES_DSN = "postgresql://postgres:postgres@127.0.0.1:54322/postgres"
_ALLOWED_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


class ReferenceReleaseError(RuntimeError):
    """Erro controlado quando a release oficial não pode ser resolvida inequivocamente."""


class RemoteDatabaseBlockedError(PermissionError):
    """Erro de segurança ao tentar conectar em DSN remoto na etapa local."""


def assert_local_readonly_dsn(dsn: str) -> None:
    """Garante que a conexão na Etapa 5C.1 aponte apenas para o PostgreSQL local."""
    parsed = urlparse(dsn)
    host = (parsed.hostname or "").strip().lower()
    if host not in _ALLOWED_LOCAL_HOSTS:
        raise RemoteDatabaseBlockedError(
            f"Conexão bloqueada para host não local '{host}'. "
            "A Etapa 5C.1 permite apenas consultas somente leitura no PostgreSQL local."
        )


def open_readonly_connection(dsn: str = DEFAULT_LOCAL_POSTGRES_DSN) -> psycopg.Connection:
    """Abre conexão psycopg local em modo estritamente somente leitura."""
    assert_local_readonly_dsn(dsn)
    conn = psycopg.connect(dsn, autocommit=False)
    conn.read_only = True
    return conn


def resolve_reference_release(
    conn: psycopg.Connection,
    *,
    source_tag: str = OFFICIAL_SOURCE_TAG,
    source_commit_sha: str = OFFICIAL_COMMIT_SHA,
    sqlite_sha256: str = OFFICIAL_SQLITE_SHA256,
) -> ReferenceReleaseMetadata:
    """Resolve inequivocamente a release pelos três metadados obrigatórios.

    Regras de segurança:
    - Não usa release_id fixo.
    - Não usa MAX(release_id).
    - Não seleciona apenas por is_active ou status.
    - Exige correspondência exata de (source_tag, source_commit_sha, sqlite_sha256).
    """
    if not source_tag or not source_commit_sha or not sqlite_sha256:
        raise ReferenceReleaseError(
            "Os três metadados (source_tag, source_commit_sha, sqlite_sha256) são obrigatórios."
        )

    expected_sha = sqlite_sha256.strip().upper()
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                release_id,
                source_repo,
                source_tag,
                source_commit_sha,
                sqlite_sha256,
                flyway_max_version,
                status,
                is_active
            FROM rtc_reference.reference_releases
            WHERE source_tag = %s
              AND source_commit_sha = %s
              AND UPPER(sqlite_sha256) = %s
            """,
            (source_tag.strip(), source_commit_sha.strip(), expected_sha),
        )
        rows = cur.fetchall()

    if len(rows) == 0:
        raise ReferenceReleaseError(
            "Release oficial não encontrada para os metadados exigidos: "
            f"source_tag={source_tag!r}, commit={source_commit_sha!r}, sqlite_sha256={expected_sha!r}."
        )
    if len(rows) > 1:
        raise ReferenceReleaseError(
            f"Ambiguidade crítica: encontradas {len(rows)} releases para os mesmos metadados "
            f"source_tag={source_tag!r}, commit={source_commit_sha!r}, sqlite_sha256={expected_sha!r}."
        )

    row = rows[0]
    return ReferenceReleaseMetadata(
        release_id=int(row[0]),
        source_repo=str(row[1]),
        source_tag=str(row[2]),
        source_commit_sha=str(row[3]),
        sqlite_sha256=str(row[4]).upper(),
        flyway_max_version=str(row[5]),
        status=str(row[6]),
        is_active=bool(row[7]),
    )
