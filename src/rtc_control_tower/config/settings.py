"""Carregamento e validação de configurações básicas do RTC Control Tower.

Este módulo lê exclusivamente parâmetros operacionais e flags de recurso.
Segredos nunca devem ser gravados em código-fonte nem expostos na interface.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv


def _parse_bool(value: str | None, default: bool) -> bool:
    if value is None or value.strip() == "":
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "sim", "on"}:
        return True
    if normalized in {"0", "false", "no", "nao", "não", "off"}:
        return False
    raise ValueError(f"Valor booleano inválido: {value!r}")


def _parse_positive_int(value: str | None, default: int, field_name: str) -> int:
    if value is None or value.strip() == "":
        return default
    try:
        parsed = int(value.strip())
    except ValueError as exc:
        raise ValueError(f"{field_name} deve ser um inteiro positivo, recebido: {value!r}") from exc
    if parsed <= 0:
        raise ValueError(f"{field_name} deve ser maior que zero, recebido: {parsed}")
    return parsed


@dataclass(frozen=True)
class AppSettings:
    """Configurações operacionais básicas da aplicação."""

    app_env: str = "local"
    app_name: str = "RTC Control Tower"
    log_level: str = "INFO"
    app_timezone: str = "America/Bahia"
    xai_enabled: bool = False
    rtc_calculator_enabled: bool = False
    max_upload_mb: int = 5
    max_products_per_analysis: int = 100
    max_files_per_analysis: int = 1
    max_analyses_per_user_per_day: int = 3
    public_demo_max_products: int = 30


def get_settings(*, load_env_file: bool = True) -> AppSettings:
    """Retorna uma instância validada de AppSettings a partir do ambiente."""
    if load_env_file:
        load_dotenv(override=False)

    app_env = os.getenv("APP_ENV", "local").strip() or "local"
    app_name = os.getenv("APP_NAME", "RTC Control Tower").strip() or "RTC Control Tower"
    log_level = os.getenv("LOG_LEVEL", "INFO").strip().upper() or "INFO"
    app_timezone = os.getenv("APP_TIMEZONE", "America/Bahia").strip() or "America/Bahia"

    return AppSettings(
        app_env=app_env,
        app_name=app_name,
        log_level=log_level,
        app_timezone=app_timezone,
        xai_enabled=_parse_bool(os.getenv("XAI_ENABLED"), default=False),
        rtc_calculator_enabled=_parse_bool(os.getenv("RTC_CALCULATOR_ENABLED"), default=False),
        max_upload_mb=_parse_positive_int(os.getenv("MAX_UPLOAD_MB"), 5, "MAX_UPLOAD_MB"),
        max_products_per_analysis=_parse_positive_int(
            os.getenv("MAX_PRODUCTS_PER_ANALYSIS"), 100, "MAX_PRODUCTS_PER_ANALYSIS"
        ),
        max_files_per_analysis=_parse_positive_int(
            os.getenv("MAX_FILES_PER_ANALYSIS"), 1, "MAX_FILES_PER_ANALYSIS"
        ),
        max_analyses_per_user_per_day=_parse_positive_int(
            os.getenv("MAX_ANALYSES_PER_USER_PER_DAY"), 3, "MAX_ANALYSES_PER_USER_PER_DAY"
        ),
        public_demo_max_products=_parse_positive_int(
            os.getenv("PUBLIC_DEMO_MAX_PRODUCTS"), 30, "PUBLIC_DEMO_MAX_PRODUCTS"
        ),
    )
