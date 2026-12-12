"""Testes unitários para o módulo de configuração."""

from __future__ import annotations

import pytest

from rtc_control_tower.config.settings import AppSettings, get_settings

ENV_KEYS = (
    "APP_ENV",
    "APP_NAME",
    "LOG_LEVEL",
    "APP_TIMEZONE",
    "XAI_ENABLED",
    "RTC_CALCULATOR_ENABLED",
    "MAX_UPLOAD_MB",
    "MAX_PRODUCTS_PER_ANALYSIS",
    "MAX_FILES_PER_ANALYSIS",
    "MAX_ANALYSES_PER_USER_PER_DAY",
    "PUBLIC_DEMO_MAX_PRODUCTS",
)


def test_default_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)

    settings = get_settings(load_env_file=False)

    assert isinstance(settings, AppSettings)
    assert settings.app_env == "local"
    assert settings.app_name == "RTC Control Tower"
    assert settings.log_level == "INFO"
    assert settings.app_timezone == "America/Bahia"
    assert settings.xai_enabled is False
    assert settings.rtc_calculator_enabled is False
    assert settings.max_upload_mb == 5
    assert settings.max_products_per_analysis == 100
    assert settings.max_files_per_analysis == 1
    assert settings.max_analyses_per_user_per_day == 3
    assert settings.public_demo_max_products == 30


def test_settings_env_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("APP_NAME", "RTC Teste")
    monkeypatch.setenv("LOG_LEVEL", "debug")
    monkeypatch.setenv("XAI_ENABLED", "false")
    monkeypatch.setenv("RTC_CALCULATOR_ENABLED", "false")
    monkeypatch.setenv("MAX_UPLOAD_MB", "5")
    monkeypatch.setenv("MAX_PRODUCTS_PER_ANALYSIS", "50")

    settings = get_settings(load_env_file=False)

    assert settings.app_env == "test"
    assert settings.app_name == "RTC Teste"
    assert settings.log_level == "DEBUG"
    assert settings.max_products_per_analysis == 50


def test_invalid_boolean_raises_value_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XAI_ENABLED", "talvez")

    with pytest.raises(ValueError, match="Valor booleano inválido"):
        get_settings(load_env_file=False)


def test_invalid_positive_int_raises_value_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MAX_UPLOAD_MB", "0")

    with pytest.raises(ValueError, match="MAX_UPLOAD_MB deve ser maior que zero"):
        get_settings(load_env_file=False)
