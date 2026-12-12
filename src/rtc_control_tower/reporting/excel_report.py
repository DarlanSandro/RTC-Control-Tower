"""Gerador do relatório Excel auditável de 7 abas — modelo executivo Reforma Tributária (IBS/CBS/IS)."""

from __future__ import annotations

import io
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from rtc_control_tower.security.formula_guard import sanitize_excel_cell
from rtc_control_tower.tax_audit.models import AuditBatchResult

REPORT_SHEETS: tuple[str, ...] = (
    "dProd_Serv",
    "Resumo",
    "Conferência",
    "Alterados",
    "Revisar",
    "Inconsistências do arquivo",
    "Fundamentação",
)

OFFICIAL_RFB_REPO_URL = "https://github.com/ReceitaFederal/calculadora-rtc-regime-regular"
OFFICIAL_LC214_URL = "https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp214compilado.htm"

_FILL_HEADER = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
_FILL_VERDE = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
_FILL_SALMAO = PatternFill(start_color="F4B084", end_color="F4B084", fill_type="solid")
_FILL_AMARELO = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")

_FONT_HEADER = Font(color="FFFFFF", bold=True)
_FONT_BOLD = Font(bold=True)
_FONT_TITLE = Font(size=13, bold=True)
_FONT_SUBTITLE = Font(italic=True, size=9, color="404040")

_TEXT_COLUMNS = frozenset(
    {
        "Código",
        "EAN",
        "NCM",
        "CEST",
        "CST IBS/CBS",
        "CST no arquivo",
        "cClassTrib no arquivo",
        "cClassTrib conferido",
        "cClassTrib proposto",
        "cClassTrib_IVA_Sugerido",
        "CCLASS_TRIB",
        "CST",
    }
)


def _safe_text(value: object) -> str:
    """Converte valor para texto seguro contra formula injection sem perder conteúdo."""
    if value is None:
        return ""
    return sanitize_excel_cell(str(value))


def _fill_for_color(cor: str) -> PatternFill | None:
    if cor == "verde":
        return _FILL_VERDE
    if cor == "salmao":
        return _FILL_SALMAO
    if cor == "amarelo":
        return _FILL_AMARELO
    return None


def build_report_filename(company_label: str, batch: AuditBatchResult) -> str:
    """Gera nome padronizado RTC_Control_Tower_Analise_Tributaria_<empresa>_<data>.xlsx."""
    clean_company = re.sub(r"[^A-Za-z0-9_-]+", "_", (company_label or "Empresa").strip()).strip("_")
    if not clean_company:
        clean_company = "Empresa"
    date_part = batch.reference_date.strftime("%Y%m%d")
    return f"RTC_Control_Tower_Analise_Tributaria_{clean_company}_{date_part}.xlsx"


def _style_table_sheet(
    ws,
    headers: tuple[str, ...],
    rows: list[list[object]],
    *,
    header_fill: PatternFill = _FILL_HEADER,
    highlight_cells: dict[tuple[int, int], PatternFill] | None = None,
) -> None:
    """Aplica cabeçalho estilizado, congelamento, filtro, formato texto '@' e larguras legíveis."""
    ws.freeze_panes = "A2"
    col_widths: list[int] = [len(h) + 4 for h in headers]

    for c_idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=c_idx, value=h)
        cell.fill = header_fill
        cell.font = _FONT_HEADER
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    hl = highlight_cells or {}
    for r_idx, row_vals in enumerate(rows, start=2):
        for c_idx, val in enumerate(row_vals, start=1):
            col_name = headers[c_idx - 1]
            cell = ws.cell(row=r_idx, column=c_idx, value=val)
            if col_name in _TEXT_COLUMNS:
                cell.number_format = "@"
            if (r_idx, c_idx) in hl:
                cell.fill = hl[(r_idx, c_idx)]
            val_len = len(str(val)) if val is not None else 0
            if val_len + 3 > col_widths[c_idx - 1]:
                col_widths[c_idx - 1] = min(val_len + 3, 58)

    for c_idx, width in enumerate(col_widths, start=1):
        ws.column_dimensions[get_column_letter(c_idx)].width = max(width, 13)

    last_row = max(len(rows) + 1, 1)
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{last_row}"


def build_audit_report_workbook(
    batch: AuditBatchResult,
    *,
    company_label: str = "Empresa",
    generated_at_utc: datetime | None = None,
) -> Workbook:
    """Constrói o workbook Excel completo com as 7 abas do modelo executivo de conferência."""
    gen_dt = generated_at_utc or datetime.now(timezone.utc)
    gen_iso = gen_dt.strftime("%Y-%m-%d %H:%M:%S UTC")

    wb = Workbook()

    # =========================================================================
    # Aba 1: dProd_Serv (todos os itens enviados + Finalidade + cClassTrib sugerido/obs)
    # =========================================================================
    ws_dprod = wb.active
    ws_dprod.title = "dProd_Serv"
    dprod_headers = (
        "Código",
        "EAN",
        "Nome",
        "NCM",
        "CEST",
        "Unidade",
        "Categoria",
        "Finalidade",
        "CST no arquivo",
        "cClassTrib no arquivo",
        "cClassTrib_IVA_Sugerido",
        "Observacao_Conferencia",
    )
    dprod_rows: list[list[object]] = []
    dprod_highlights: dict[tuple[int, int], PatternFill] = {}

    for idx, it in enumerate(batch.items, start=2):
        r = it.row
        conf = it.conference
        gb = r.group_b_payload or {}
        dprod_rows.append(
            [
                _safe_text(r.cod_produto_original),
                _safe_text(r.gtin_ean_original or ""),
                _safe_text(r.descricao_original),
                _safe_text(r.ncm_original or ""),
                _safe_text(r.cest_original or ""),
                _safe_text(r.unidade_medida_original or ""),
                _safe_text(r.categoria or ""),
                _safe_text(r.finalidade_normalizada or "NAO_INFORMADO"),
                _safe_text(gb.get("CST_IBS_CBS_ATUAL") or ""),
                _safe_text(conf.cclasstrib_arquivo),
                _safe_text(conf.cclasstrib_conferido),
                _safe_text(conf.observacao),
            ]
        )
        fill = _fill_for_color(conf.cor_destaque)
        if fill is not None:
            dprod_highlights[(idx, 11)] = fill
            dprod_highlights[(idx, 12)] = fill

    # Inclui eventuais linhas rejeitadas ao final para garantir espelho integral
    for r in batch.rejected_rows:
        row_idx = len(dprod_rows) + 2
        gb = r.group_b_payload or {}
        reasons = "; ".join(i.message for i in r.issues) or "Linha rejeitada na validação"
        dprod_rows.append(
            [
                _safe_text(r.cod_produto_original or f"LINHA_{r.row_number}"),
                _safe_text(r.gtin_ean_original or ""),
                _safe_text(r.descricao_original or ""),
                _safe_text(r.ncm_original or ""),
                _safe_text(r.cest_original or ""),
                _safe_text(r.unidade_medida_original or ""),
                _safe_text(r.categoria or ""),
                _safe_text(r.finalidade_normalizada or "NAO_INFORMADO"),
                _safe_text(gb.get("CST_IBS_CBS_ATUAL") or ""),
                _safe_text(gb.get("CCLASS_TRIB_ATUAL") or ""),
                "",
                _safe_text(f"INCONSISTÊNCIA: {reasons}"),
            ]
        )
        dprod_highlights[(row_idx, 12)] = _FILL_AMARELO

    _style_table_sheet(ws_dprod, dprod_headers, dprod_rows, highlight_cells=dprod_highlights)

    # =========================================================================
    # Aba 2: Resumo (Quadro geral + Distribuição por cClassTrib + Alterações + Notas)
    # =========================================================================
    ws_res = wb.create_sheet(title="Resumo")
    ws_res.column_dimensions["A"].width = 40
    ws_res.column_dimensions["B"].width = 16
    ws_res.column_dimensions["C"].width = 52
    ws_res.column_dimensions["D"].width = 28

    ws_res.cell(row=1, column=1, value="Cadastro de produtos – cClassTrib IBS/CBS preenchido e conferido").font = _FONT_TITLE
    subtitle = (
        f"Base oficial Receita Federal {batch.release.source_tag} (commit {batch.release.source_commit_sha[:10]}) "
        f"• Data ref.: {batch.reference_date.isoformat()} • Contexto: {_safe_text(company_label)} • Gerado: {gen_iso}"
    )
    ws_res.cell(row=2, column=1, value=subtitle).font = _FONT_SUBTITLE

    if batch.is_synthetic_demo:
        c_warn = ws_res.cell(
            row=3,
            column=1,
            value="DEMONSTRAÇÃO PÚBLICA (DADOS SINTÉTICOS/ANONIMIZADOS — NÃO UTILIZAR EM ESCRITURAÇÃO)",
        )
        c_warn.font = _FONT_BOLD
        c_warn.fill = _FILL_AMARELO

    metrics = batch.summary_metrics
    row_ptr = 5

    # Bloco 1: Quadro geral
    ws_res.cell(row=row_ptr, column=1, value="Quadro geral").font = _FONT_HEADER
    ws_res.cell(row=row_ptr, column=1).fill = _FILL_HEADER
    ws_res.cell(row=row_ptr, column=2, value="Itens").font = _FONT_HEADER
    ws_res.cell(row=row_ptr, column=2).fill = _FILL_HEADER
    row_ptr += 1

    quadro_geral = [
        ("Produtos no cadastro", metrics["total_importados"]),
        ("Estavam sem cClassTrib e foram preenchidos", metrics["preenchidos_em_branco"]),
        ("Já tinham cClassTrib e conferem", metrics["conferem"]),
        ("Já tinham cClassTrib e foram alterados", metrics["alterados"]),
        ('Marcados "Revisar"', metrics["revisar"]),
        ("Linhas com inconsistência no arquivo", metrics["inconsistencias_arquivo"]),
    ]
    for label, val in quadro_geral:
        ws_res.cell(row=row_ptr, column=1, value=label)
        ws_res.cell(row=row_ptr, column=2, value=val)
        row_ptr += 1

    row_ptr += 1

    # Bloco 2: Distribuição por cClassTrib conferido
    for c_i, title in enumerate(("cClassTrib conferido", "Itens", "Enquadramento", "% redução"), start=1):
        cell = ws_res.cell(row=row_ptr, column=c_i, value=title)
        cell.font = _FONT_HEADER
        cell.fill = _FILL_HEADER
    row_ptr += 1

    dist_counts: Counter[str] = Counter()
    dist_meta: dict[str, tuple[str, int]] = {}
    for it in batch.items:
        code = it.conference.cclasstrib_conferido
        dist_counts[code] += 1
        if code not in dist_meta:
            dist_meta[code] = (it.conference.enquadramento, it.conference.percentual_reducao)

    for code, count in sorted(dist_counts.items()):
        enq, pct = dist_meta[code]
        c_code = ws_res.cell(row=row_ptr, column=1, value=code)
        c_code.number_format = "@"
        ws_res.cell(row=row_ptr, column=2, value=count)
        ws_res.cell(row=row_ptr, column=3, value=_safe_text(enq))
        ws_res.cell(row=row_ptr, column=4, value=f"{pct}%")
        row_ptr += 1

    ws_res.cell(row=row_ptr, column=1, value="Total").font = _FONT_BOLD
    ws_res.cell(row=row_ptr, column=2, value=len(batch.items)).font = _FONT_BOLD
    row_ptr += 2

    # Bloco 3: Alterações (arquivo -> conferido) + Impacto Tributário
    for c_i, title in enumerate(("Alterações (arquivo → conferido)", "Itens", "Impacto Tributário"), start=1):
        cell = ws_res.cell(row=row_ptr, column=c_i, value=title)
        cell.font = _FONT_HEADER
        cell.fill = _FILL_HEADER
    row_ptr += 1

    alt_counts: Counter[tuple[str, str]] = Counter()
    alt_impact: dict[tuple[str, str], str] = {}
    for it in batch.items:
        if it.conference.resultado.startswith("Alterado"):
            pair = (it.conference.cclasstrib_arquivo, it.conference.cclasstrib_conferido)
            alt_counts[pair] += 1
            if pair not in alt_impact:
                alt_impact[pair] = it.conference.impacto_tributario

    if alt_counts:
        for (orig_c, new_c), cnt in alt_counts.most_common():
            ws_res.cell(row=row_ptr, column=1, value=f"{orig_c} → {new_c}")
            ws_res.cell(row=row_ptr, column=2, value=cnt)
            ws_res.cell(row=row_ptr, column=3, value=_safe_text(alt_impact[(orig_c, new_c)]))
            row_ptr += 1
    else:
        ws_res.cell(row=row_ptr, column=1, value="Nenhuma alteração detectada neste lote")
        ws_res.cell(row=row_ptr, column=2, value=0)
        row_ptr += 1

    row_ptr += 1

    # Bloco 4: Notas e rastreabilidade
    notas = [
        (
            "Cores (dProd_Serv e Conferência)",
            "Verde = estava em branco e foi preenchido; Salmão = alterado em relação ao arquivo; Amarelo = revisar.",
        ),
        (
            "Fonte Oficial Receita Federal",
            f"Release {batch.release.source_tag} • Commit {batch.release.source_commit_sha} • SQLite SHA-256: {batch.release.sqlite_sha256}",
        ),
        (
            "Arquivo Importado",
            f"{_safe_text(batch.file_name)} (SHA-256: {batch.file_sha256[:16]}... • Template {batch.template_version})",
        ),
        (
            "Escopo Tributário",
            "Reforma Tributária do Consumo — IBS / CBS / IS (LC 214/2025). Itens marcados 'Revisar' exigem conferência documental/humana.",
        ),
    ]
    for label, text in notas:
        ws_res.cell(row=row_ptr, column=1, value=label).font = _FONT_BOLD
        ws_res.cell(row=row_ptr, column=2, value=text)
        row_ptr += 1

    # =========================================================================
    # Aba 3: Conferência (exatamente as colunas da 3ª imagem + Finalidade/Resultado/Status)
    # =========================================================================
    ws_conf = wb.create_sheet(title="Conferência")
    conf_headers = (
        "Código",
        "EAN",
        "Nome",
        "NCM",
        "Finalidade",
        "cClassTrib no arquivo",
        "CST IBS/CBS",
        "cClassTrib conferido",
        "% redução",
        "Enquadramento",
        "Anexo/item",
        "Resultado",
        "Status",
        "Observação",
    )
    conf_rows: list[list[object]] = []
    conf_highlights: dict[tuple[int, int], PatternFill] = {}
    fundamento_catalog: dict[str, list[object]] = {}

    for idx, it in enumerate(batch.items, start=2):
        r = it.row
        conf = it.conference
        conf_rows.append(
            [
                _safe_text(r.cod_produto_original),
                _safe_text(r.gtin_ean_original or ""),
                _safe_text(r.descricao_original),
                _safe_text(r.ncm_original or ""),
                _safe_text(r.finalidade_normalizada or "NAO_INFORMADO"),
                _safe_text(conf.cclasstrib_arquivo),
                _safe_text(conf.cst_ibs_cbs),
                _safe_text(conf.cclasstrib_conferido),
                f"{conf.percentual_reducao}%",
                _safe_text(conf.enquadramento),
                _safe_text(conf.anexo_item),
                _safe_text(conf.resultado),
                _safe_text(conf.status),
                _safe_text(conf.observacao),
            ]
        )
        fill = _fill_for_color(conf.cor_destaque)
        if fill is not None:
            conf_highlights[(idx, 8)] = fill  # cClassTrib conferido
            conf_highlights[(idx, 12)] = fill  # Resultado
            if conf.status == "Revisar":
                conf_highlights[(idx, 13)] = _FILL_AMARELO

        # Coleta fundamentos para a 7ª aba Fundamentação
        for c in it.engine_result.classificacoes_candidatas:
            fid = f"FDLG-{c.fdlg_id or c.cltr_id}"
            if fid not in fundamento_catalog:
                anexos_txt = "; ".join(
                    f"Anexo {a.anxo_numero} item {a.anxo_numero_item}" for a in c.anexos
                )
                vig_ini = (
                    min(v.inicio_vigencia for v in c.vinculos_ncm).isoformat()
                    if c.vinculos_ncm
                    else "2026-01-01"
                )
                fims = [v.fim_vigencia for v in c.vinculos_ncm if v.fim_vigencia is not None]
                vig_fim = max(fims).isoformat() if fims else "Indeterminada"
                fundamento_catalog[fid] = [
                    fid,
                    c.cltr_id,
                    c.cltr_cd,
                    c.cst,
                    ", ".join(c.tributos),
                    anexos_txt or "Sem anexo NCM específico",
                    _safe_text(c.fdlg_texto_curto or "LC 214/2025"),
                    vig_ini,
                    vig_fim,
                    "Receita Federal — Calculadora RTC Regime Regular",
                    batch.release.source_tag,
                    OFFICIAL_LC214_URL,
                ]

    _style_table_sheet(ws_conf, conf_headers, conf_rows, highlight_cells=conf_highlights)

    # =========================================================================
    # Aba 4: Alterados (com Impacto Tributário: Oportunidade x Risco Fiscal)
    # =========================================================================
    ws_alt = wb.create_sheet(title="Alterados")
    alt_headers = (
        "Código",
        "Nome",
        "NCM",
        "cClassTrib no arquivo",
        "cClassTrib conferido",
        "Enquadramento",
        "Impacto Tributário",
        "Status",
        "Motivo",
    )
    alt_rows: list[list[object]] = []
    alt_highlights: dict[tuple[int, int], PatternFill] = {}
    for it in batch.items:
        conf = it.conference
        if conf.resultado.startswith("Alterado"):
            r_idx = len(alt_rows) + 2
            alt_rows.append(
                [
                    _safe_text(it.row.cod_produto_original),
                    _safe_text(it.row.descricao_original),
                    _safe_text(it.row.ncm_original or ""),
                    _safe_text(conf.cclasstrib_arquivo),
                    _safe_text(conf.cclasstrib_conferido),
                    _safe_text(conf.enquadramento),
                    _safe_text(conf.impacto_tributario),
                    _safe_text(conf.status),
                    _safe_text(conf.observacao),
                ]
            )
            alt_highlights[(r_idx, 5)] = _FILL_SALMAO
            if "Oportunidade" in conf.impacto_tributario or "Ampliação" in conf.impacto_tributario:
                alt_highlights[(r_idx, 7)] = _FILL_VERDE
            elif "Risco" in conf.impacto_tributario:
                alt_highlights[(r_idx, 7)] = _FILL_SALMAO
    _style_table_sheet(ws_alt, alt_headers, alt_rows, highlight_cells=alt_highlights)

    # =========================================================================
    # Aba 5: Revisar
    # =========================================================================
    ws_rev = wb.create_sheet(title="Revisar")
    rev_headers = (
        "Código",
        "Nome",
        "NCM",
        "cClassTrib no arquivo",
        "cClassTrib proposto",
        "O que conferir",
    )
    rev_rows: list[list[object]] = []
    for it in batch.items:
        conf = it.conference
        if conf.status == "Revisar":
            rev_rows.append(
                [
                    _safe_text(it.row.cod_produto_original),
                    _safe_text(it.row.descricao_original),
                    _safe_text(it.row.ncm_original or ""),
                    _safe_text(conf.cclasstrib_arquivo),
                    _safe_text(conf.cclasstrib_conferido),
                    _safe_text(conf.o_que_conferir or conf.observacao),
                ]
            )
    _style_table_sheet(
        ws_rev,
        rev_headers,
        rev_rows,
        header_fill=PatternFill(start_color="7F6000", end_color="7F6000", fill_type="solid"),
    )

    # =========================================================================
    # Aba 6: Inconsistências do arquivo (EAN repetido, NCM inválido, rejeições)
    # =========================================================================
    ws_inc = wb.create_sheet(title="Inconsistências do arquivo")
    inc_headers = (
        "Código",
        "Nome",
        "NCM",
        "CST no arquivo",
        "cClassTrib no arquivo",
        "Problema",
    )
    inc_rows = [
        [
            _safe_text(inc.cod_produto),
            _safe_text(inc.nome),
            _safe_text(inc.ncm),
            _safe_text(inc.cst_arquivo),
            _safe_text(inc.cclasstrib_arquivo),
            _safe_text(inc.problema),
        ]
        for inc in batch.file_inconsistencies
    ]
    _style_table_sheet(
        ws_inc,
        inc_headers,
        inc_rows,
        header_fill=PatternFill(start_color="9C0006", end_color="9C0006", fill_type="solid"),
    )

    # =========================================================================
    # Aba 7: Fundamentação (rastreabilidade normativa oficial RFB 1.7.3)
    # =========================================================================
    ws_fund = wb.create_sheet(title="Fundamentação")
    fund_headers = (
        "FUNDAMENTO_ID",
        "CLTR_ID",
        "CCLASS_TRIB",
        "CST",
        "TRIBUTOS",
        "ANEXO",
        "DISPOSITIVO_LEGAL",
        "VIGENCIA_INICIO",
        "VIGENCIA_FIM",
        "FONTE_OFICIAL",
        "VERSAO_BASE",
        "URL_OFICIAL",
    )
    fund_rows = list(fundamento_catalog.values())
    _style_table_sheet(
        ws_fund,
        fund_headers,
        fund_rows,
        header_fill=PatternFill(start_color="385723", end_color="385723", fill_type="solid"),
    )

    return wb


def generate_audit_report_bytes(
    batch: AuditBatchResult,
    *,
    company_label: str = "Empresa",
    generated_at_utc: datetime | None = None,
) -> bytes:
    """Gera os bytes do workbook Excel de 7 abas pronto para download no Streamlit."""
    wb = build_audit_report_workbook(
        batch, company_label=company_label, generated_at_utc=generated_at_utc
    )
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def write_audit_report_file(
    batch: AuditBatchResult,
    dest_path: str | Path,
    *,
    company_label: str = "Empresa",
) -> Path:
    """Grava o workbook Excel de 7 abas em disco."""
    target = Path(dest_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(generate_audit_report_bytes(batch, company_label=company_label))
    return target
