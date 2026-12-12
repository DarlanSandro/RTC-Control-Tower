"""Gerador do template oficial Excel da Etapa 7 (PRODUTOS, EMPRESA, INSTRUCOES)."""

from __future__ import annotations

import io
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from rtc_control_tower.ingestion.models import (
    ALL_PRODUCT_COLUMNS,
    GROUP_A_COLUMNS,
    GROUP_B_COLUMNS,
    TEMPLATE_VERSION,
)

TEXT_FORMAT_COLUMNS = frozenset(
    {
        "COD_PRODUTO",
        "NCM",
        "CEST",
        "GTIN_EAN",
        "CST_ICMS",
        "CST_PIS",
        "CST_COFINS",
        "CST_IBS_CBS_ATUAL",
        "CCLASS_TRIB_ATUAL",
    }
)


def build_import_template_workbook() -> Workbook:
    """Constrói o workbook oficial com as 3 abas: PRODUTOS, EMPRESA e INSTRUCOES."""
    wb = Workbook()

    header_fill_a = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_fill_b = PatternFill(start_color="385723", end_color="385723", fill_type="solid")
    header_fill_info = PatternFill(start_color="2F5597", end_color="2F5597", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    bold_font = Font(bold=True)

    # -------------------------------------------------------------------------
    # Aba 1: PRODUTOS
    # -------------------------------------------------------------------------
    ws_prod = wb.active
    ws_prod.title = "PRODUTOS"
    ws_prod.freeze_panes = "A2"

    for col_idx, col_name in enumerate(ALL_PRODUCT_COLUMNS, start=1):
        cell = ws_prod.cell(row=1, column=col_idx, value=col_name)
        cell.font = header_font
        cell.fill = header_fill_a if col_name in GROUP_A_COLUMNS else header_fill_b
        cell.alignment = Alignment(horizontal="center", vertical="center")
        ws_prod.column_dimensions[get_column_letter(col_idx)].width = max(len(col_name) + 4, 18)

    # 2 exemplos sintéticos didáticos (arroz humano x arroz pet com mesmo NCM)
    sample_rows = [
        [
            "0001",
            "ARROZ BRANCO TIPO 1 PACOTE 5KG (EXEMPLO SINTETICO)",
            "10063021",
            "",
            "7891234567895",
            "PCT",
            "MERCEARIA",
            "EXEMPLO",
            "NACIONAL",
            "ALIMENTACAO_HUMANA",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
        ],
        [
            "0002",
            "ARROZ EM GRAO PARA ALIMENTACAO ANIMAL PET 5KG (EXEMPLO SINTETICO)",
            "10063021",
            "",
            "",
            "PCT",
            "PET SHOP",
            "EXEMPLO",
            "NACIONAL",
            "ALIMENTACAO_ANIMAL",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
        ],
    ]
    for row_idx, row_vals in enumerate(sample_rows, start=2):
        for col_idx, val in enumerate(row_vals, start=1):
            cell = ws_prod.cell(row=row_idx, column=col_idx, value=val)
            col_name = ALL_PRODUCT_COLUMNS[col_idx - 1]
            if col_name in TEXT_FORMAT_COLUMNS:
                cell.number_format = "@"

    # Pré-formata colunas de código como texto até a linha 105 para preservar zeros à esquerda
    for col_idx, col_name in enumerate(ALL_PRODUCT_COLUMNS, start=1):
        if col_name in TEXT_FORMAT_COLUMNS:
            for r in range(4, 106):
                ws_prod.cell(row=r, column=col_idx).number_format = "@"

    ws_prod.auto_filter.ref = f"A1:{get_column_letter(len(ALL_PRODUCT_COLUMNS))}101"

    # -------------------------------------------------------------------------
    # Aba 2: EMPRESA
    # -------------------------------------------------------------------------
    ws_emp = wb.create_sheet(title="EMPRESA")
    ws_emp.freeze_panes = "A2"
    emp_headers = ("CAMPO", "VALOR", "OBSERVACAO")
    for idx, text in enumerate(emp_headers, start=1):
        c = ws_emp.cell(row=1, column=idx, value=text)
        c.font = header_font
        c.fill = header_fill_info
    ws_emp.column_dimensions["A"].width = 26
    ws_emp.column_dimensions["B"].width = 36
    ws_emp.column_dimensions["C"].width = 52

    emp_fields = [
        ("TEMPLATE_VERSION", TEMPLATE_VERSION, "Versão oficial do modelo de importação (não alterar)."),
        ("RAZAO_SOCIAL", "", "Opcional no arquivo se já informada na interface."),
        ("NOME_FANTASIA", "", "Opcional."),
        ("CNPJ", "", "Somente texto (14 dígitos ou formatado)."),
        ("REGIME_TRIBUTARIO", "regime_regular", "Valores: regime_regular, simples_nacional ou outro."),
        ("ATIVIDADE", "Varejo", "Ex.: Supermercado, Varejo alimentar, Indústria."),
        ("UF", "BA", "Sigla da UF do estabelecimento principal."),
        ("MUNICIPIO", "", "Nome ou código IBGE do município."),
        ("TIPO_EMPRESA", "comercio", "Valores: comercio, industria, servicos ou misto."),
    ]
    for r_idx, (k, v, obs) in enumerate(emp_fields, start=2):
        ws_emp.cell(row=r_idx, column=1, value=k).font = bold_font
        c_val = ws_emp.cell(row=r_idx, column=2, value=v)
        c_val.number_format = "@"
        ws_emp.cell(row=r_idx, column=3, value=obs)

    # -------------------------------------------------------------------------
    # Aba 3: INSTRUCOES
    # -------------------------------------------------------------------------
    ws_inst = wb.create_sheet(title="INSTRUCOES")
    ws_inst.freeze_panes = "A2"
    inst_headers = ("GRUPO", "CAMPO", "OBRIGATORIEDADE", "ORIENTACAO_DE_PREENCHIMENTO")
    for idx, text in enumerate(inst_headers, start=1):
        c = ws_inst.cell(row=1, column=idx, value=text)
        c.font = header_font
        c.fill = header_fill_info
    ws_inst.column_dimensions["A"].width = 16
    ws_inst.column_dimensions["B"].width = 24
    ws_inst.column_dimensions["C"].width = 18
    ws_inst.column_dimensions["D"].width = 76

    instructions = [
        ("GERAL", "LIMITES_PILOTO", "Obrigatório", "Até 100 produtos por arquivo, tamanho máximo de 5 MB, 1 arquivo por análise (.xlsx ou .csv)."),
        ("GERAL", "EXEMPLOS", "Informativo", "Substitua as 2 linhas de exemplo sintético na aba PRODUTOS antes de enviar sua planilha real."),
        ("GRUPO A", "COD_PRODUTO", "Obrigatório", "Código interno do produto como texto. Zeros à esquerda são preservados. Não repetir código no mesmo arquivo."),
        ("GRUPO A", "DESCRICAO_PRODUTO", "Obrigatório", "Descrição comercial original do produto. Nunca é sobrescrita."),
        ("GRUPO A", "NCM", "Recomendado", "8 dígitos (com ou sem pontuação). Ausência gera pendência fiscal, mas não bloqueia o arquivo."),
        ("GRUPO A", "CEST", "Opcional", "Código CEST como texto. Não é inferido automaticamente."),
        ("GRUPO A", "GTIN_EAN", "Opcional", "Código de barras GTIN/EAN (8, 12, 13 ou 14 dígitos) como texto."),
        ("GRUPO A", "UNIDADE_MEDIDA", "Recomendado", "Ex.: UN, KG, PCT, CX. Valor original preservado + cópia normalizada."),
        ("GRUPO A", "CATEGORIA", "Opcional", "Categoria comercial interna do cliente."),
        ("GRUPO A", "MARCA", "Opcional", "Marca do produto."),
        ("GRUPO A", "ORIGEM_PRODUTO", "Opcional", "Ex.: NACIONAL ou IMPORTADO. Não inferido pelo NCM."),
        ("GRUPO A", "FINALIDADE_PRODUTO", "Opcional (relevante)", "Valores: ALIMENTACAO_HUMANA, ALIMENTACAO_ANIMAL, USO_INDUSTRIAL, OUTRA ou NAO_INFORMADO."),
        ("GRUPO B", "CST_ICMS / ALIQUOTA_ICMS", "Opcional", "Dados atuais de ICMS apenas para comparação/divergência. Alíquota em percentual (ex.: 18,00 = 18%)."),
        ("GRUPO B", "CST_PIS / ALIQUOTA_PIS", "Opcional", "Dados atuais de PIS apenas para comparação/auditoria (ex.: 1,65 = 1,65%)."),
        ("GRUPO B", "CST_COFINS / ALIQUOTA_COFINS", "Opcional", "Dados atuais de COFINS apenas para comparação/auditoria (ex.: 7,60 = 7,60%)."),
        ("GRUPO B", "CST_IBS_CBS_ATUAL", "Opcional", "CST IBS/CBS atual no cadastro (comparativo; não determina sozinho o enquadramento)."),
        ("GRUPO B", "CCLASS_TRIB_ATUAL", "Opcional", "cClassTrib atual (6 dígitos como texto) apenas para comparação/auditoria."),
    ]
    for r_idx, row in enumerate(instructions, start=2):
        for c_idx, val in enumerate(row, start=1):
            ws_inst.cell(row=r_idx, column=c_idx, value=val)

    return wb


def generate_import_template_bytes() -> bytes:
    """Retorna os bytes do template Excel oficial pronto para download."""
    wb = build_import_template_workbook()
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def write_import_template_file(dest_path: str | Path) -> Path:
    """Grava o template Excel oficial em disco."""
    target = Path(dest_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(generate_import_template_bytes())
    return target
