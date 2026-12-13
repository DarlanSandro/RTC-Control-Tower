"""Aba do Piloto Empresarial — protegido por login Supabase Auth (acesso por convite)."""

from __future__ import annotations

import uuid
from datetime import date

import streamlit as st

from rtc_control_tower.auth import AuthSession, SupabaseAuthClient, SupabaseAuthError
from rtc_control_tower.config import get_settings
from rtc_control_tower.ingestion import (
    ImportValidationError,
    build_validation_report_csv,
    generate_import_template_bytes,
    parse_and_validate_upload,
    stage_and_promote_import,
)
from rtc_control_tower.tax_audit import persist_audit_batch, run_batch_audit
from rtc_control_tower.ui.results_view import render_audit_batch_results
from rtc_control_tower.ui.runtime import (
    build_supabase_auth_client,
    open_app_db_connection,
)


PILOT_WEB_MAX_PRODUCTS = 10
CONTACT_EMAIL_PRIMARY = "darlansandro@hotmail.com"
CONTACT_EMAIL_SECONDARY = "gestcontabil@hotmail.com"


def _render_contact_card() -> None:
    """Exibe informações de contato para auditoria completa de catálogos empresariais."""
    st.info(
        "**Precisa auditar seu catálogo completo de produtos (varejo, atacado ou indústria)?**\n\n"
        "A versão web do **RTC Control Tower** oferece demonstração pública (24 itens) e piloto guiado "
        f"limitado a **{PILOT_WEB_MAX_PRODUCTS} produtos**. Para análise completa de grandes bases "
        "(com entrega do relatório executivo de 7 abas e trilha oficial Receita Federal 1.7.3), "
        "entre em contato:\n\n"
        f"- E-mail: **{CONTACT_EMAIL_PRIMARY}** | **{CONTACT_EMAIL_SECONDARY}**"
    )


def _render_login_form(auth_client: SupabaseAuthClient) -> None:
    """Exibe formulário de login por convite (sem cadastro público aberto) e contato."""
    st.subheader(f"Acesso ao Piloto Empresarial (até {PILOT_WEB_MAX_PRODUCTS} itens)")
    st.caption(
        "Acesso restrito a usuários convidados pelo administrador via Supabase Auth. "
        "Não há cadastro público aberto no MVP."
    )
    _render_contact_card()

    with st.form("pilot_login_form"):
        email = st.text_input("E-mail corporativo", placeholder="usuario@empresa.com.br")
        password = st.text_input("Senha", type="password")
        submitted = st.form_submit_button("Entrar no Piloto", type="primary")

    if submitted:
        try:
            session = auth_client.sign_in_with_password(email, password)
            st.session_state["pilot_auth_session"] = session
            st.session_state.pop("pilot_audit_batch", None)
            st.rerun()
        except SupabaseAuthError as exc:
            st.error(str(exc))


def render_pilot_tab() -> None:
    """Renderiza a jornada autenticada do piloto empresarial."""
    settings = get_settings(load_env_file=True)
    auth_client = build_supabase_auth_client()

    if auth_client is None:
        st.subheader(f"Piloto Empresarial (até {PILOT_WEB_MAX_PRODUCTS} itens) & Contato")
        _render_contact_card()
        st.warning(
            "O módulo de login autenticado do Piloto está desabilitado neste ambiente "
            "(defina `SUPABASE_URL` e `SUPABASE_ANON_KEY` nos Secrets do Streamlit para ativá-lo)."
        )
        st.caption(
            "Limites do piloto web: "
            f"até {PILOT_WEB_MAX_PRODUCTS} produtos/arquivo, "
            f"{settings.max_upload_mb} MB, {settings.max_files_per_analysis} arquivo/análise e "
            f"{settings.max_analyses_per_user_per_day} análises/usuário/dia."
        )
        return

    session: AuthSession | None = st.session_state.get("pilot_auth_session")
    if session is None or session.is_expired:
        if session is not None and session.is_expired:
            st.session_state.pop("pilot_auth_session", None)
            st.warning("Sua sessão expirou. Faça login novamente.")
        _render_login_form(auth_client)
        return

    # Cabeçalho autenticado + seleção de organização + saldo de cota
    memberships = session.memberships
    membership_labels = {m.tenant_id: f"{m.display_name} ({m.role})" for m in memberships}

    col_org, col_quota, col_out = st.columns([3, 2, 1])
    with col_org:
        selected_tid = st.selectbox(
            "Organização ativa",
            options=[m.tenant_id for m in memberships],
            format_func=lambda tid: membership_labels[tid],
            key="pilot_active_tenant_id",
        )
    active_m = next(m for m in memberships if m.tenant_id == selected_tid)

    with col_quota:
        try:
            q_status = auth_client.get_daily_quota_status(session)
            st.metric(
                "Análises restantes hoje (Horário de Brasília)",
                f"{q_status.remaining} / {q_status.daily_limit}",
            )
        except SupabaseAuthError:
            st.warning("Não foi possível consultar a cota diária.")
            q_status = None

    with col_out:
        st.write("")
        if st.button("Sair", key="btn_pilot_logout"):
            auth_client.sign_out(session.access_token)
            st.session_state.pop("pilot_auth_session", None)
            st.session_state.pop("pilot_audit_batch", None)
            st.rerun()

    st.caption(
        f"Usuário: `{session.email}` • Papel: **{active_m.role}** • "
        f"Regime cadastrado: `{active_m.tax_regime}`"
    )

    tabs = ["Importar e Auditar"]
    if active_m.is_admin:
        tabs.append("Administração da Empresa")
    tab_objs = st.tabs(tabs)

    # -------------------------------------------------------------------------
    # Aba 1: Importação e Auditoria
    # -------------------------------------------------------------------------
    with tab_objs[0]:
        st.download_button(
            label="Baixar Modelo Oficial de Importação (.xlsx)",
            data=generate_import_template_bytes(),
            file_name="RTC_Control_Tower_Modelo_Importacao.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            key="dl_pilot_template",
        )

        if not active_m.can_write_operational:
            st.info(
                "Seu perfil nesta organização é **viewer (somente leitura)**. "
                "Solicite ao administrador permissão de `analyst` ou `admin` para importar planilhas."
            )
            return

        pilot_limit = min(settings.max_products_per_analysis, PILOT_WEB_MAX_PRODUCTS)

        st.warning(
            "**Aviso de Privacidade e LGPD:** este módulo piloto web destina-se a testes controlados "
            f"de até **{pilot_limit} produtos**. Envie **apenas dados cadastrais básicos** "
            "(Código, Descrição, NCM e Finalidade). **Não inclua dados pessoais, CPF/CNPJ, preços, "
            "custos, margens ou nomes de fornecedores.**"
        )
        lgpd_accepted = st.checkbox(
            "Declaro estar ciente (LGPD) de que o arquivo enviado não contém dados pessoais ou comerciais sensíveis.",
            value=False,
            key="pilot_lgpd_consent",
        )

        ref_date = st.date_input(
            "Data de referência da análise (Reforma Tributária — IBS/CBS/IS)",
            value=date(2026, 6, 1),
            min_value=date(2026, 1, 1),
            max_value=date(2033, 12, 31),
            key="pilot_ref_date",
        )

        uploaded = (
            st.file_uploader(
                f"Envie sua planilha (.xlsx ou .csv — máx. {settings.max_upload_mb} MB e {pilot_limit} produtos)",
                type=["xlsx", "csv"],
                accept_multiple_files=False,
                key="pilot_file_uploader",
            )
            if lgpd_accepted
            else None
        )

        if uploaded is not None:
            raw_bytes = uploaded.getvalue()
            try:
                preview = parse_and_validate_upload(
                    uploaded.name,
                    raw_bytes,
                    max_bytes=settings.max_upload_mb * 1024 * 1024,
                    max_products=pilot_limit,
                )
            except ImportValidationError as exc:
                st.error(f"Arquivo rejeitado na pré-validação (nenhuma cota consumida): {exc}")
                return

            st.success(
                f"Pré-validação concluída: **{len(preview.accepted_rows)}** linha(s) aceita(s) e "
                f"**{len(preview.rejected_rows)}** rejeitada(s) de {preview.total_rows}."
            )
            for w in preview.file_warnings:
                st.info(w)

            if preview.all_issues:
                st.download_button(
                    label="Baixar Relatório de Avisos/Rejeições (.csv)",
                    data=build_validation_report_csv(preview),
                    file_name=f"validacao_{preview.file_sha256[:8]}.csv",
                    mime="text/csv",
                    key="dl_pilot_validation_csv",
                )

            with st.expander("Prévia das linhas aceitas", expanded=False):
                st.dataframe(
                    [
                        {
                            "Linha": r.row_number,
                            "Código": r.cod_produto_original,
                            "Descrição": r.descricao_original,
                            "NCM": r.ncm_original or "—",
                            "Finalidade": r.finalidade_normalizada or "NAO_INFORMADO",
                            "Status Prévia": r.validation_status,
                        }
                        for r in preview.accepted_rows
                    ],
                    use_container_width=True,
                    hide_index=True,
                )

            quota_exhausted = q_status is not None and q_status.remaining <= 0
            if quota_exhausted:
                st.error("Você atingiu o limite diário de 3 análises confirmadas (Horário de Brasília).")

            if st.button(
                "Confirmar e Executar Auditoria (Consome 1 cota diária)",
                type="primary",
                disabled=(not preview.can_confirm or quota_exhausted),
                key="btn_confirm_pilot_audit",
            ):
                idem_key = f"pilot-{active_m.tenant_id[:8]}-{preview.file_sha256[:16]}-{ref_date.isoformat()}"
                try:
                    with st.spinner("Gravando staging, validando cota atômica e executando motor 1.7.3..."):
                        with open_app_db_connection(readonly=False) as conn:
                            imp_res = stage_and_promote_import(
                                conn,
                                tenant_id=active_m.tenant_id,
                                uploaded_by=session.user_id,
                                preview=preview,
                            )
                            # Cria analysis_run em 'queued' para consumo atômico de cota sob RLS
                            run_id = str(uuid.uuid4())
                            with conn.cursor() as cur:
                                cur.execute(
                                    """
                                    INSERT INTO rtc_app.analysis_runs (
                                        id, tenant_id, import_id, triggered_by,
                                        idempotency_key, reference_date, status
                                    ) VALUES (%s, %s, %s, %s, %s, %s, 'queued')
                                    ON CONFLICT (tenant_id, idempotency_key) DO NOTHING
                                    """,
                                    (run_id, active_m.tenant_id, imp_res.import_id, session.user_id, idem_key, ref_date),
                                )
                                cur.execute(
                                    "SELECT id FROM rtc_app.analysis_runs WHERE tenant_id = %s AND idempotency_key = %s",
                                    (active_m.tenant_id, idem_key),
                                )
                                run_id = str(cur.fetchone()[0])
                            conn.commit()

                        # Validação e consumo atômico da cota pelo JWT do usuário no PostgREST
                        q_dec = auth_client.consume_daily_quota(
                            session,
                            tenant_id=active_m.tenant_id,
                            idempotency_key=idem_key,
                            analysis_run_id=run_id,
                        )
                        if not q_dec.allowed:
                            st.error("Limite diário de 3 análises atingido no servidor.")
                            return

                        with open_app_db_connection(readonly=False) as conn:
                            batch = run_batch_audit(
                                conn,
                                preview,
                                ref_date=ref_date,
                                is_synthetic_demo=False,
                            )
                            # Persiste resultados/evidências/pendências vinculados à execução
                            persisted = persist_audit_batch(
                                conn,
                                tenant_id=active_m.tenant_id,
                                triggered_by=session.user_id,
                                import_id=imp_res.import_id,
                                idempotency_key=f"{idem_key}-res",
                                batch=batch,
                            )
                            conn.commit()

                    st.session_state["pilot_audit_batch"] = persisted
                    st.success("Auditoria concluída e salva com rastreabilidade.")
                except Exception:
                    st.error("Erro interno ao processar a auditoria. Tente novamente ou contate o administrador.")

        pilot_batch = st.session_state.get("pilot_audit_batch")
        if pilot_batch is not None:
            st.divider()
            render_audit_batch_results(
                pilot_batch,
                company_label=active_m.display_name,
                download_key="dl_pilot_excel_7_abas",
            )

    # -------------------------------------------------------------------------
    # Aba 2: Administração (somente admin)
    # -------------------------------------------------------------------------
    if active_m.is_admin:
        with tab_objs[1]:
            st.markdown("#### Membros da Organização")
            try:
                members = auth_client.list_tenant_members(session, tenant_id=active_m.tenant_id)
                st.dataframe(members, use_container_width=True, hide_index=True)
            except SupabaseAuthError as exc:
                st.error(str(exc))
            st.caption(
                "O convite de novos usuários é realizado pelo administrador no painel do Supabase Auth "
                "(cadastro público desabilitado)."
            )
