"""Testes integrados da Etapa 9 — Gerador do Excel Final de 7 Abas (Modelo Executivo Reforma Tributária)."""

from __future__ import annotations

import io
from datetime import date

import psycopg
import pytest
from openpyxl import load_workbook

from rtc_control_tower.ingestion import parse_and_validate_upload
from rtc_control_tower.reporting import (
    REPORT_SHEETS,
    build_report_filename,
    generate_audit_report_bytes,
)
from rtc_control_tower.tax_audit import run_batch_audit

LOCAL_DB_URL = "postgresql://postgres:postgres@127.0.0.1:54322/postgres"


def _local_pg_available() -> bool:
    try:
        with psycopg.connect(LOCAL_DB_URL, connect_timeout=2) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                return True
    except psycopg.Error:
        return False


pytestmark = pytest.mark.skipif(
    not _local_pg_available(),
    reason="PostgreSQL local (127.0.0.1:54322) não está acessível.",
)


def test_generate_seven_sheet_excel_with_formula_guard_leading_zeros_and_isolation() -> None:
    """Gera o Excel real de 7 abas e valida dProd_Serv (com Finalidade), Resumo, Conferência, Alterados, Revisar, Inconsistências (EAN repetido/NCM) e Fundamentação."""
    csv_bytes = (
        "COD_PRODUTO;DESCRICAO_PRODUTO;NCM;GTIN_EAN;UNIDADE_MEDIDA;FINALIDADE_PRODUTO;CST_IBS_CBS_ATUAL;CCLASS_TRIB_ATUAL\n"
        "0001;ARROZ BRANCO TIPO 1 5KG;10063021;7890000000999;pct;ALIMENTACAO_HUMANA;200;200003\n"
        "0002;ARROZ PET ALIMENTACAO ANIMAL 5KG;10063021;7890000000999;pct;ALIMENTACAO_ANIMAL;200;200003\n"
        "0003;=CMD|' /C calc'!A0;15111000;7890000000333;un;ALIMENTACAO_HUMANA;000;000001\n"
        "0004;CAFE TORRADO SEM CLASSIFICACAO;09012100;7890000000444;pct;ALIMENTACAO_HUMANA;;\n"
    ).encode("utf-8-sig")

    preview = parse_and_validate_upload("piloto_demo.csv", csv_bytes)
    with psycopg.connect(LOCAL_DB_URL) as conn:
        batch = run_batch_audit(
            conn,
            preview,
            ref_date=date(2026, 6, 1),
            is_synthetic_demo=True,
        )

    fname = build_report_filename("Varejo Demo BA", batch)
    assert fname == "RTC_Control_Tower_Analise_Tributaria_Varejo_Demo_BA_20260601.xlsx"

    xlsx_bytes = generate_audit_report_bytes(batch, company_label="Varejo Demo BA")
    assert len(xlsx_bytes) > 4000

    # O dado original em memória permanece intacto (não mutado pelo sanitize)
    assert batch.items[2].row.descricao_original == "=CMD|' /C calc'!A0"

    wb = load_workbook(io.BytesIO(xlsx_bytes), data_only=False)
    try:
        # 1. Exatamente as 7 abas do novo modelo executivo
        assert tuple(wb.sheetnames) == REPORT_SHEETS

        # 2. Aba 1 — dProd_Serv: contém Finalidade, zeros à esquerda, formula guard e sugestões
        ws_dprod = wb["dProd_Serv"]
        dprod_headers = [ws_dprod.cell(1, c).value for c in range(1, 13)]
        assert "Finalidade" in dprod_headers
        assert "cClassTrib_IVA_Sugerido" in dprod_headers
        assert "Observacao_Conferencia" in dprod_headers
        dprod_rows = list(ws_dprod.iter_rows(min_row=2, values_only=True))
        assert len(dprod_rows) == 4
        assert dprod_rows[0][0] == "0001"
        assert ws_dprod["A2"].number_format == "@"
        assert str(dprod_rows[2][2]).startswith("'=CMD")

        # 3. Aba 2 — Resumo: quadro geral + distribuição + alterações
        ws_res = wb["Resumo"]
        res_values = {
            ws_res.cell(r, 1).value: ws_res.cell(r, 2).value
            for r in range(1, ws_res.max_row + 1)
            if ws_res.cell(r, 1).value
        }
        assert res_values["Produtos no cadastro"] == 4
        assert res_values["Estavam sem cClassTrib e foram preenchidos"] == 1
        assert res_values["Já tinham cClassTrib e conferem"] == 1
        assert res_values["Já tinham cClassTrib e foram alterados"] == 2  # 0002 (Arroz Pet) e 0003 (Azeite Dendê)

        # 4. Aba 3 — Conferência: 4 linhas com CST, cClassTrib conferido, % redução, Enquadramento, Anexo/item
        ws_conf = wb["Conferência"]
        conf_rows = list(ws_conf.iter_rows(min_row=2, values_only=True))
        assert len(conf_rows) == 4
        # 0001 Arroz Humano -> 200003 (100%) Confere
        assert conf_rows[0][5] == "200003"
        assert conf_rows[0][6] == "200"
        assert conf_rows[0][7] == "200003"
        assert conf_rows[0][8] == "100%"
        assert conf_rows[0][11] == "Confere"
        # 0003 Azeite de Dendê -> 000001 alterado para 200034 (60%)
        assert conf_rows[2][5] == "000001"
        assert conf_rows[2][7] == "200034"
        assert conf_rows[2][8] == "60%"
        assert str(conf_rows[2][11]).startswith("Alterado")
        # 0004 Café em branco -> preenchido 200003 (100%)
        assert conf_rows[3][7] == "200003"
        assert conf_rows[3][8] == "100%"
        assert conf_rows[3][11] == "Preenchido (estava em branco)"

        # 5. Aba 4 — Alterados: inclui Impacto Tributário (Oportunidade em 0003 e Risco em 0002)
        ws_alt = wb["Alterados"]
        alt_rows = list(ws_alt.iter_rows(min_row=2, values_only=True))
        assert len(alt_rows) == 2
        alt_by_code = {r[0]: r for r in alt_rows}
        assert "Risco Fiscal" in str(alt_by_code["0002"][6])
        assert "Oportunidade de Redução" in str(alt_by_code["0003"][6])
        assert str(alt_by_code["0003"][1]).startswith("'=CMD")

        # 6. Aba 5 — Revisar: inclui 0002 (Arroz Pet)
        ws_rev = wb["Revisar"]
        rev_rows = list(ws_rev.iter_rows(min_row=2, values_only=True))
        assert any(r[0] == "0002" for r in rev_rows)

        # 7. Aba 6 — Inconsistências do arquivo: detecta EAN repetido entre 0001 e 0002
        ws_inc = wb["Inconsistências do arquivo"]
        inc_rows = list(ws_inc.iter_rows(min_row=2, values_only=True))
        assert len(inc_rows) == 2
        assert all("EAN 7890000000999 repetido em 2 produtos" in str(r[5]) for r in inc_rows)

        # 8. Aba 7 — Fundamentação: fundamentos oficiais da base RFB 1.7.3
        ws_fund = wb["Fundamentação"]
        fund_rows = list(ws_fund.iter_rows(min_row=2, values_only=True))
        assert len(fund_rows) >= 2
    finally:
        wb.close()
