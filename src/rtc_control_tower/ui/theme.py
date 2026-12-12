"""Tema visual Tax.Tech — identidade alinhada ao portfólio darlansandro.com.br."""

from __future__ import annotations

import streamlit as st

PORTFOLIO_URL = "https://darlansandro.com.br/"

_TAX_TECH_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;500;600&display=swap');

:root {
    --tt-bg: #07111F;
    --tt-surface: #111E33;
    --tt-surface-alt: #0D1829;
    --tt-border: #1E3554;
    --tt-accent: #5EF2C2;
    --tt-accent-hover: #48DFB0;
    --tt-text: #F1F5F9;
    --tt-muted: #94A3B8;
}

html, body, [class*="css"] {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
}

/* Fundo principal com gradiente sutil Tax.Tech */
.stApp {
    background: radial-gradient(circle at 20% 10%, #0E1F38 0%, #07111F 55%, #050C17 100%);
    color: var(--tt-text);
}

/* Sidebar */
section[data-testid="stSidebar"] {
    background-color: #0B1628;
    border-right: 1px solid var(--tt-border);
}

/* Barra superior de marca Tax.Tech */
.tt-topbar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 0.75rem 1.1rem;
    margin-bottom: 1.1rem;
    background: rgba(17, 30, 51, 0.85);
    border: 1px solid var(--tt-border);
    border-radius: 12px;
    backdrop-filter: blur(8px);
}

.tt-brand {
    display: flex;
    align-items: center;
    gap: 0.7rem;
}

.tt-logo-box {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 34px;
    height: 34px;
    border-radius: 8px;
    background: #0D2238;
    border: 1px solid rgba(94, 242, 194, 0.45);
    color: var(--tt-accent);
    font-family: 'JetBrains Mono', monospace;
    font-weight: 700;
    font-size: 0.9rem;
    box-shadow: 0 0 12px rgba(94, 242, 194, 0.18);
}

.tt-brand-name {
    font-family: 'JetBrains Mono', monospace;
    font-weight: 700;
    font-size: 1.05rem;
    color: #FFFFFF;
    letter-spacing: -0.02em;
}

.tt-brand-name span {
    color: var(--tt-accent);
}

.tt-pill {
    display: inline-block;
    padding: 0.22rem 0.7rem;
    border-radius: 999px;
    border: 1px solid rgba(94, 242, 194, 0.45);
    background: rgba(94, 242, 194, 0.08);
    color: var(--tt-accent);
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.75rem;
    box-shadow: 0 0 10px rgba(94, 242, 194, 0.12);
}

.tt-portfolio-link {
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.8rem;
    color: var(--tt-accent) !important;
    text-decoration: none !important;
    padding: 0.35rem 0.8rem;
    border-radius: 8px;
    border: 1px solid rgba(94, 242, 194, 0.4);
    background: rgba(94, 242, 194, 0.06);
    transition: all 0.2s ease;
}

.tt-portfolio-link:hover {
    background: rgba(94, 242, 194, 0.16);
    box-shadow: 0 0 14px rgba(94, 242, 194, 0.22);
}

/* Botões primários (estilo Ver Projetos / SIMULAR IMPACTO) */
div.stButton > button[kind="primary"],
div.stDownloadButton > button[kind="primary"],
div.stFormSubmitButton > button[kind="primary"] {
    background-color: var(--tt-accent) !important;
    color: #07111F !important;
    border: 1px solid var(--tt-accent) !important;
    font-weight: 700 !important;
    border-radius: 8px !important;
    box-shadow: 0 0 18px rgba(94, 242, 194, 0.25);
    transition: all 0.18s ease;
}

div.stButton > button[kind="primary"]:hover,
div.stDownloadButton > button[kind="primary"]:hover,
div.stFormSubmitButton > button[kind="primary"]:hover {
    background-color: var(--tt-accent-hover) !important;
    box-shadow: 0 0 24px rgba(94, 242, 194, 0.42);
}

/* Cards de Métricas */
div[data-testid="stMetric"] {
    background-color: var(--tt-surface);
    border: 1px solid var(--tt-border);
    border-radius: 10px;
    padding: 0.8rem 1rem;
    box-shadow: 0 4px 16px rgba(0, 0, 0, 0.22);
}

div[data-testid="stMetricValue"] {
    color: var(--tt-accent);
    font-family: 'JetBrains Mono', monospace;
    font-weight: 700;
}

div[data-testid="stMetricLabel"] {
    color: var(--tt-muted);
    font-size: 0.82rem;
}

/* Expanders */
details[data-testid="stExpander"] {
    background-color: rgba(17, 30, 51, 0.65);
    border: 1px solid var(--tt-border);
    border-radius: 10px;
}

/* Abas (Tabs) */
button[data-baseweb="tab"][aria-selected="true"] {
    color: var(--tt-accent) !important;
}

div[data-baseweb="tab-highlight"] {
    background-color: var(--tt-accent) !important;
}

/* Títulos */
h1 {
    font-weight: 800 !important;
    letter-spacing: -0.02em;
}

code {
    font-family: 'JetBrains Mono', monospace !important;
    color: var(--tt-accent) !important;
}
</style>
"""


def apply_tax_tech_theme() -> None:
    """Injeta o tema visual Tax.Tech (darlansandro.com.br) na página Streamlit."""
    st.markdown(_TAX_TECH_CSS, unsafe_allow_html=True)


def render_brand_header() -> None:
    """Renderiza a barra superior Tax.Tech com badge e link de retorno ao portfólio."""
    st.markdown(
        f"""
        <div class="tt-topbar">
            <div class="tt-brand">
                <div class="tt-logo-box">&gt;_</div>
                <div class="tt-brand-name">Tax<span>.Tech</span></div>
                <span class="tt-pill">Reforma Tributária • RFB 1.7.3</span>
            </div>
            <a class="tt-portfolio-link" href="{PORTFOLIO_URL}" target="_blank" rel="noopener noreferrer">
                ← darlansandro.com.br
            </a>
        </div>
        """,
        unsafe_allow_html=True,
    )
