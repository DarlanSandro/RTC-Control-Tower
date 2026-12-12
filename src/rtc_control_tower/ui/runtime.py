"""Configuração de runtime e conexão segura da interface Streamlit (Etapa 13)."""

from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Iterator

import psycopg
import streamlit as st

from rtc_control_tower.auth import SupabaseAuthClient
from rtc_control_tower.config import get_settings

DEFAULT_LOCAL_DB_DSN = "postgresql://postgres:postgres@127.0.0.1:54322/postgres"
DEFAULT_LOCAL_SUPABASE_URL = "http://127.0.0.1:54321"


def _read_secret_or_env(key: str, default: str = "") -> str:
    """Lê configuração priorizando st.secrets (nuvem) e depois os.environ (local)."""
    try:
        if key in st.secrets:
            val = str(st.secrets[key]).strip()
            if val:
                return val
    except Exception:
        # st.secrets pode não existir em execuções sem secrets.toml local
        pass
    return os.getenv(key, default).strip()


def resolve_runtime_env_label() -> str:
    """Identifica se o app está rodando em Produção (nuvem/banco remoto) ou Local."""
    env_val = _read_secret_or_env("APP_ENV").lower()
    if env_val in {"production", "prod"}:
        return "Produção"
    dsn = _read_secret_or_env("RTC_DB_DSN") or _read_secret_or_env("DATABASE_URL")
    if dsn and "127.0.0.1" not in dsn and "localhost" not in dsn:
        return "Produção"
    return "Local"


def resolve_db_dsn() -> str:
    """Resolve connection string do PostgreSQL sem expor segredos."""
    dsn = _read_secret_or_env("RTC_DB_DSN") or _read_secret_or_env("DATABASE_URL")
    if dsn:
        return dsn
    settings = get_settings(load_env_file=True)
    if settings.app_env.lower() == "local":
        return DEFAULT_LOCAL_DB_DSN
    raise RuntimeError(
        "Conexão de banco não configurada para este ambiente. "
        "Configure RTC_DB_DSN nos Secrets do servidor."
    )


@contextmanager
def open_app_db_connection(*, readonly: bool = False) -> Iterator[psycopg.Connection]:
    """Abre conexão PostgreSQL controlada (read-only para demo pública, transacional para piloto)."""
    dsn = resolve_db_dsn()
    is_local = "127.0.0.1" in dsn or "localhost" in dsn
    connect_kwargs: dict[str, object] = {"connect_timeout": 15}
    if not is_local and "sslmode=" not in dsn.lower():
        connect_kwargs["sslmode"] = "require"

    conn = psycopg.connect(dsn, **connect_kwargs)
    try:
        if readonly:
            conn.autocommit = True
            if is_local:
                with conn.cursor() as cur:
                    cur.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
        yield conn
    finally:
        conn.close()


def build_supabase_auth_client() -> SupabaseAuthClient | None:
    """Instancia o cliente Supabase Auth a partir de Secrets/env (retorna None se não configurado)."""
    settings = get_settings(load_env_file=True)
    url = _read_secret_or_env("SUPABASE_URL")
    anon_key = _read_secret_or_env("SUPABASE_ANON_KEY")

    if not url and settings.app_env.lower() == "local":
        url = DEFAULT_LOCAL_SUPABASE_URL

    if not url or not anon_key or anon_key.startswith("CONFIGURAR_"):
        return None

    is_local = "127.0.0.1" in url or "localhost" in url
    return SupabaseAuthClient(url, anon_key, trust_env=not is_local)
