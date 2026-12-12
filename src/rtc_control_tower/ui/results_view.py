"""Componentes executivos de exibição de resultados (Conferência, Alterados, Revisar, Inconsistências) e Excel 7 abas."""

from __future__ import annotations

from collections import Counter

import pandas as pd
import streamlit as st

from rtc_control_tower.reporting import (
    build_report_filename,
    generate_audit_report_bytes,
)
from rtc_control_tower.tax_audit import AuditBatchResult


def _style_conference_df(df: pd.DataFrame) -> object:
    """Aplica destaque de cores (verde = preenchido, salmão = alterado, amarelo = revisar) igual ao Excel."""
    if df.empty:
        return df

    def _color_row(row: pd.Series) -> list[str]:
        styles = [""] * len(row)
        cols = list(row.index)
        resultado = str(row.get("Resultado", ""))
        status = str(row.get("Status", ""))

        bg = ""
        if resultado.startswith("Preenchido"):
            bg = "background-color: #1f4d2e; color: #e8f5e9;"
        elif resultado.startswith("Alterado"):
            bg = "background-color: #6e351c; color: #fff3e0;"
        elif status == "Revisar":
            bg = "background-color: #5c4b14; color: #fffde7;"

        if bg:
            for target_col in ("cClassTrib conferido", "Resultado"):
                if target_col in cols:
                    styles[cols.index(target_col)] = bg
        if status == "Revisar" and "Status" in cols:
            styles[cols.index("Status")] = "background-color: #5c4b14; color: #fffde7; font-weight: bold;"
        return styles

    return df.style.apply(_color_row, axis=1)


def render_audit_batch_results(
    batch: AuditBatchResult,
    *,
    company_label: str,
    download_key: str,
) -> None:
    """Renderiza painel executivo, gráfico, filtros, 4 abas operacionais e download do Excel 7 abas."""
    metrics = batch.summary_metrics

    if batch.is_synthetic_demo:
        st.warning(
            "**Aviso de Demonstração:** os dados e resultados abaixo são **sintéticos/anonimizados**, "
            "conferidos em tempo real na base oficial Receita Federal 1.7.3 (IBS/CBS/IS). "
            "Não constituem orientação fiscal e não devem ser utilizados em escrituração."
        )

    # 1. Quadro Geral (KPIs espelhando a aba Resumo)
    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("Produtos Analisados", metrics["total_analisados"])
    c2.metric("Conferem", metrics["conferem"])
    c3.metric("Preenchidos", metrics["preenchidos_em_branco"])
    c4.metric("Alterados", metrics["alterados"])
    c5.metric("Revisar", metrics["revisar"])
    c6.metric("Inconsistências", metrics["inconsistencias_arquivo"])

    st.caption(
        f"Base oficial utilizada: **Receita Federal {batch.release.source_tag}** "
        f"(commit `{batch.release.source_commit_sha[:10]}...`) • "
        f"Data de referência: `{batch.reference_date.isoformat()}` • "
        "Escopo: **Reforma Tributária do Consumo (IBS / CBS / IS)**"
    )

    # Botão principal de entrega: Excel de 7 abas
    xlsx_bytes = generate_audit_report_bytes(batch, company_label=company_label)
    file_name = build_report_filename(company_label, batch)
    st.download_button(
        label="Baixar Relatório Excel Completo (7 abas — dProd_Serv, Resumo, Conferência, Alterados, Revisar, Inconsistências, Fundamentação)",
        data=xlsx_bytes,
        file_name=file_name,
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
        key=download_key,
    )

    # 2. Quadro Executivo Visual: Distribuição por % redução + De-Para de Alterações
    with st.expander("Resumo Executivo Visual — Distribuição por Redução e Alterações (arquivo → conferido)", expanded=True):
        col_chart, col_depara = st.columns([3, 2])

        with col_chart:
            st.markdown("**Distribuição por `cClassTrib conferido` (RFB 1.7.3)**")
            dist_counts: Counter[str] = Counter()
            dist_meta: dict[str, tuple[str, int]] = {}
            for it in batch.items:
                code = it.conference.cclasstrib_conferido
                dist_counts[code] += 1
                if code not in dist_meta:
                    dist_meta[code] = (it.conference.enquadramento, it.conference.percentual_reducao)

            dist_df = pd.DataFrame(
                [
                    {
                        "cClassTrib": code,
                        "Itens": count,
                        "% redução": f"{dist_meta[code][1]}%",
                        "Enquadramento": dist_meta[code][0],
                    }
                    for code, count in sorted(dist_counts.items())
                ]
            )
            if not dist_df.empty:
                st.bar_chart(dist_df.set_index("cClassTrib")["Itens"], height=210)
                st.dataframe(dist_df, use_container_width=True, hide_index=True)

        with col_depara:
            st.markdown("**Alterações (`arquivo → conferido`) e Impacto Tributário**")
            alt_counts: Counter[tuple[str, str]] = Counter()
            alt_impact: dict[tuple[str, str], str] = {}
            for it in batch.items:
                if it.conference.resultado.startswith("Alterado"):
                    pair = (it.conference.cclasstrib_arquivo, it.conference.cclasstrib_conferido)
                    alt_counts[pair] += 1
                    if pair not in alt_impact:
                        alt_impact[pair] = it.conference.impacto_tributario

            if alt_counts:
                alt_summary_df = pd.DataFrame(
                    [
                        {
                            "Alteração": f"{orig} → {novo}",
                            "Itens": cnt,
                            "Impacto Tributário": alt_impact[(orig, novo)],
                        }
                        for (orig, novo), cnt in alt_counts.most_common()
                    ]
                )
                st.dataframe(alt_summary_df, use_container_width=True, hide_index=True)
            else:
                st.info("Nenhuma divergência entre o arquivo enviado e a conferência oficial.")

    # Destaque didático Arroz Humano x Arroz Pet quando ambos estiverem presentes
    by_code = {it.row.cod_produto_original: it for it in batch.items}
    arroz_items = [it for it in batch.items if it.row.ncm_normalizado == "10063021"]
    if len(arroz_items) >= 2 and "0001" in by_code and "0002" in by_code:
        with st.expander(
            "Destaque Didático: Mesmo NCM (10063021), Finalidades Diferentes (Arroz Humano × Arroz Pet)",
            expanded=False,
        ):
            hum = by_code["0001"]
            pet = by_code["0002"]
            col_a, col_b = st.columns(2)
            with col_a:
                st.markdown(f"**{hum.row.cod_produto_original} — {hum.row.descricao_original}**")
                st.write(f"- Finalidade: `{hum.row.finalidade_normalizada}`")
                st.write(f"- Conferido RFB 1.7.3: `{hum.conference.cclasstrib_conferido}` (CST `{hum.conference.cst_ibs_cbs}`, redução **{hum.conference.percentual_reducao}%**)")
                st.write(f"- Enquadramento: {hum.conference.enquadramento} (`{hum.conference.anexo_item or '—'}`)")
                st.write(f"- Status: **{hum.conference.status}** ({hum.conference.resultado})")
            with col_b:
                st.markdown(f"**{pet.row.cod_produto_original} — {pet.row.descricao_original}**")
                st.write(f"- Finalidade: `{pet.row.finalidade_normalizada}`")
                st.write(f"- No arquivo: `{pet.conference.cclasstrib_arquivo or '—'}` → Proposto: `{pet.conference.cclasstrib_conferido}` (redução **{pet.conference.percentual_reducao}%**)")
                st.write(f"- Impacto: **{pet.conference.impacto_tributario}**")
                st.write(f"- Status: **{pet.conference.status}** — {pet.conference.o_que_conferir}")

    # 3. Quatro abas operacionais espelhando o Excel
    tab_conf, tab_alt, tab_rev, tab_inc = st.tabs(
        [
            f"Conferência ({len(batch.items)})",
            f"Alterados ({metrics['alterados']})",
            f"Revisar ({metrics['revisar']})",
            f"Inconsistências do arquivo ({metrics['inconsistencias_arquivo']})",
        ]
    )

    with tab_conf:
        # Filtros rápidos
        f1, f2, f3 = st.columns([1, 1, 2])
        with f1:
            filtro_status = st.selectbox(
                "Filtrar Status",
                options=["Todos", "OK", "Revisar"],
                index=0,
                key=f"{download_key}_flt_status",
            )
        with f2:
            filtro_res = st.selectbox(
                "Filtrar Resultado",
                options=["Todos", "Confere", "Preenchido", "Alterado"],
                index=0,
                key=f"{download_key}_flt_res",
            )
        with f3:
            busca = st.text_input(
                "Buscar por Produto, Código ou NCM",
                placeholder="Ex.: arroz, 10063021, batata...",
                key=f"{download_key}_flt_search",
            ).strip().lower()

        conf_rows = []
        for it in batch.items:
            conf = it.conference
            if filtro_status != "Todos" and conf.status != filtro_status:
                continue
            if filtro_res != "Todos" and not conf.resultado.startswith(filtro_res):
                continue
            if busca:
                haystack = f"{it.row.cod_produto_original} {it.row.descricao_original} {it.row.ncm_original or ''}".lower()
                if busca not in haystack:
                    continue
            conf_rows.append(
                {
                    "Código": it.row.cod_produto_original,
                    "Produto": it.row.descricao_original,
                    "NCM": it.row.ncm_original or "—",
                    "Finalidade": it.row.finalidade_normalizada or "NAO_INFORMADO",
                    "cClassTrib no arquivo": conf.cclasstrib_arquivo or "—",
                    "CST IBS/CBS": conf.cst_ibs_cbs,
                    "cClassTrib conferido": conf.cclasstrib_conferido,
                    "% redução": f"{conf.percentual_reducao}%",
                    "Enquadramento": conf.enquadramento,
                    "Anexo/item": conf.anexo_item or "—",
                    "Resultado": conf.resultado,
                    "Status": conf.status,
                    "Observação": conf.observacao,
                }
            )

        if conf_rows:
            df_conf = pd.DataFrame(conf_rows)
            st.dataframe(_style_conference_df(df_conf), use_container_width=True, hide_index=True)
        else:
            st.info("Nenhum produto corresponde aos filtros selecionados.")

    with tab_alt:
        alt_rows = [
            {
                "Código": it.row.cod_produto_original,
                "Produto": it.row.descricao_original,
                "NCM": it.row.ncm_original or "—",
                "cClassTrib no arquivo": it.conference.cclasstrib_arquivo,
                "cClassTrib conferido": it.conference.cclasstrib_conferido,
                "Enquadramento": it.conference.enquadramento,
                "Impacto Tributário": it.conference.impacto_tributario,
                "Status": it.conference.status,
                "Motivo": it.conference.observacao,
            }
            for it in batch.items
            if it.conference.resultado.startswith("Alterado")
        ]
        if alt_rows:
            st.dataframe(alt_rows, use_container_width=True, hide_index=True)
        else:
            st.info("Nenhum item alterado em relação à classificação informada no arquivo.")

    with tab_rev:
        rev_rows = [
            {
                "Código": it.row.cod_produto_original,
                "Produto": it.row.descricao_original,
                "NCM": it.row.ncm_original or "—",
                "cClassTrib no arquivo": it.conference.cclasstrib_arquivo or "—",
                "cClassTrib proposto": it.conference.cclasstrib_conferido,
                "O que conferir": it.conference.o_que_conferir or it.conference.observacao,
            }
            for it in batch.items
            if it.conference.status == "Revisar"
        ]
        if rev_rows:
            st.dataframe(rev_rows, use_container_width=True, hide_index=True)
        else:
            st.info("Nenhum item pendente de revisão manual neste lote.")

    with tab_inc:
        inc_rows = [
            {
                "Código": inc.cod_produto,
                "Nome": inc.nome,
                "NCM": inc.ncm or "—",
                "CST no arquivo": inc.cst_arquivo or "—",
                "cClassTrib no arquivo": inc.cclasstrib_arquivo or "—",
                "Problema": inc.problema,
            }
            for inc in batch.file_inconsistencies
        ]
        if inc_rows:
            st.dataframe(inc_rows, use_container_width=True, hide_index=True)
        else:
            st.info("Nenhuma inconsistência estrutural detectada no arquivo.")
