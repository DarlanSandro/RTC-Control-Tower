"""Ponto de entrada da aplicação web Streamlit — RTC Control Tower (Etapa 13).

Nenhuma regra tributária reside neste arquivo: a UI apenas orquestra as jornadas
aprovadas (Demonstração Pública Sintética e Piloto Empresarial Autenticado).
"""

from __future__ import annotations

import sys
from pathlib import Path

_SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

import streamlit as st

from rtc_control_tower import __version__
from rtc_control_tower.config import get_settings
from rtc_control_tower.ui import render_pilot_tab, render_public_demo_tab
from rtc_control_tower.ui import runtime as ui_runtime
from rtc_control_tower.ui import theme as ui_theme
from rtc_control_tower.ui.theme import apply_tax_tech_theme, render_brand_header


def _get_env_label() -> str:
    """Resolve rótulo de ambiente com fallback seguro para hot-reload no Streamlit Cloud."""
    resolver = getattr(ui_runtime, "resolve_runtime_env_label", None)
    if callable(resolver):
        return str(resolver())
    try:
        dsn = str(st.secrets.get("RTC_DB_DSN", "") or st.secrets.get("DATABASE_URL", ""))
        if dsn and "127.0.0.1" not in dsn and "localhost" not in dsn:
            return "Produção"
    except Exception:
        pass
    return "Local"


def render_app() -> None:
    """Renderiza a interface principal separando Demonstração Pública e Piloto Empresarial."""
    settings = get_settings()
    env_label = _get_env_label()

    st.set_page_config(
        page_title=f"{settings.app_name} | Tax.Tech",
        page_icon="🏛️",
        layout="wide",
    )

    apply_tax_tech_theme()
    render_brand_header()

    st.title(settings.app_name)
    st.caption(
        f"Versão {__version__} • Ambiente: `{env_label}` • "
        "Base Tributária Oficial: Receita Federal 1.7.3 • "
        "Motor Determinístico: Ativo"
    )

    with st.sidebar:
        profile_renderer = getattr(ui_theme, "render_sidebar_profile", None)
        if callable(profile_renderer):
            profile_renderer()
        st.markdown("### Princípios do RTC Control Tower")
        st.markdown(
            "- **Determinístico:** regras e referências oficiais versionadas (RFB 1.7.3).\n"
            "- **Foco Reforma Tributária:** auditoria exclusiva de IBS, CBS e Imposto Seletivo (LC 214/2025).\n"
            "- **Sem presunção por NCM:** finalidade, anexos e condições legais importam.\n"
            "- **Entrega principal:** Excel auditável de **7 abas**."
        )
        st.divider()
        st.markdown("### Limites do MVP")
        st.markdown(
            f"- Demo pública: até **{settings.public_demo_max_products} produtos sintéticos** (sem upload)\n"
            f"- Piloto Web: até **10 produtos** / **{settings.max_upload_mb} MB** / "
            f"**{settings.max_analyses_per_user_per_day} análises por dia** (com ciência LGPD)\n"
            "- Auditorias completas: sob consulta (aba Piloto & Contato)"
        )

    tab_demo, tab_pilot = st.tabs(
        ["Demonstração Pública (Sintética)", "Piloto Web (até 10 itens) & Contato"]
    )

    with tab_demo:
        render_public_demo_tab()

    with tab_pilot:
        render_pilot_tab()


if __name__ == "__main__":
    render_app()
