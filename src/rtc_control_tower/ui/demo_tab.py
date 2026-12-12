"""Aba da Demonstração Pública — exclusivamente dados sintéticos fixos (100% determinístico, sem upload anônimo)."""

from __future__ import annotations

from datetime import date
import logging

import streamlit as st

logger = logging.getLogger(__name__)

from rtc_control_tower.ingestion import load_public_demo_preview
from rtc_control_tower.tax_audit import run_batch_audit
from rtc_control_tower.ui.results_view import render_audit_batch_results
from rtc_control_tower.ui.runtime import open_app_db_connection


def render_public_demo_tab() -> None:
    """Renderiza a jornada pública com até 30 produtos sintéticos predefinidos."""
    st.subheader("Demonstração Pública (Base Sintética)")
    st.info(
        "Esta demonstração utiliza um conjunto fixo de **24 produtos conferidos (anonimizados)** de varejo "
        "(limite máximo de 30 produtos na demo pública), cobrindo alíquota zero, redução de 60%, tributação integral, "
        "divergências de cadastro e nuances de finalidade/NCM. **100% determinístico** sobre a base oficial RFB 1.7.3 e **sem upload anônimo**."
    )

    try:
        preview = load_public_demo_preview()
    except Exception:
        st.error("Dataset sintético de demonstração indisponível no ambiente.")
        return

    with st.expander(f"Visualizar os {preview.total_rows} produtos sintéticos da demonstração", expanded=False):
        st.dataframe(
            [
                {
                    "Código": r.cod_produto_original,
                    "Descrição": r.descricao_original,
                    "NCM": r.ncm_original or "—",
                    "Finalidade": r.finalidade_normalizada or "NAO_INFORMADO",
                }
                for r in preview.rows
            ],
            use_container_width=True,
            hide_index=True,
        )

    ref_date = st.date_input(
        "Data de referência da análise (Reforma Tributária — IBS/CBS/IS)",
        value=date(2026, 6, 1),
        min_value=date(2026, 1, 1),
        max_value=date(2033, 12, 31),
        key="demo_ref_date",
    )

    if st.button("Executar Auditoria Demonstrativa (Base Receita 1.7.3)", type="primary", key="btn_run_demo"):
        try:
            with st.spinner("Consultando referências oficiais 1.7.3 e avaliando condições legais..."):
                with open_app_db_connection(readonly=True) as conn:
                    batch = run_batch_audit(
                        conn,
                        preview,
                        ref_date=ref_date,
                        is_synthetic_demo=True,
                    )
            st.session_state["demo_audit_batch"] = batch
        except Exception as exc:
            logger.exception("Falha ao executar auditoria demonstrativa em rtc_reference")
            st.error(
                "Não foi possível conectar à base oficial de referências (`rtc_reference`). "
                f"Detalhe técnico: `{type(exc).__name__}`. "
                "Verifique os Secrets (`RTC_DB_DSN`) e os logs em Manage app."
            )
            return

    batch = st.session_state.get("demo_audit_batch")
    if batch is not None:
        st.divider()
        render_audit_batch_results(
            batch,
            company_label="Demonstracao_Sintetica",
            download_key="dl_demo_excel_7_abas",
        )
