"""Testes unitários da Etapa 7 — Template Excel/CSV, parser, normalização e limites."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook

from rtc_control_tower.ingestion import (
    ALL_PRODUCT_COLUMNS,
    ImportValidationError,
    IssueSeverity,
    TEMPLATE_VERSION,
    build_validation_report_csv,
    generate_import_template_bytes,
    parse_and_validate_upload,
)


def _make_xlsx(headers: list[str], rows: list[list[object]], sheet_name: str = "PRODUTOS") -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_name
    ws.append(headers)
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_official_template_exists_has_three_sheets_and_parses_cleanly() -> None:
    """Template oficial em templates/ contém PRODUTOS, EMPRESA e INSTRUCOES e é aceito pelo parser."""
    tpl_path = Path("templates/RTC_Control_Tower_Modelo_Importacao.xlsx")
    assert tpl_path.exists()

    raw_bytes = tpl_path.read_bytes()
    wb = load_workbook(io.BytesIO(raw_bytes), read_only=True)
    try:
        assert wb.sheetnames == ["PRODUTOS", "EMPRESA", "INSTRUCOES"]
        headers = list(next(wb["PRODUTOS"].iter_rows(values_only=True)))
        assert tuple(headers) == ALL_PRODUCT_COLUMNS
    finally:
        wb.close()

    preview = parse_and_validate_upload(tpl_path.name, raw_bytes)
    assert preview.file_ext == "xlsx"
    assert preview.template_version == TEMPLATE_VERSION
    assert preview.total_rows == 2
    assert len(preview.accepted_rows) == 2
    assert len(preview.rejected_rows) == 0
    assert preview.rows[0].cod_produto_original == "0001"
    assert preview.rows[0].finalidade_normalizada == "ALIMENTACAO_HUMANA"
    assert preview.rows[1].cod_produto_original == "0002"
    assert preview.rows[1].finalidade_normalizada == "ALIMENTACAO_ANIMAL"
    assert preview.company_metadata.get("UF") == "BA"

    # generate_import_template_bytes() também gera arquivo válido
    assert len(generate_import_template_bytes()) > 1000


def test_simplified_file_with_code_description_ncm_and_empty_group_b_is_accepted() -> None:
    """Arquivo simplificado (apenas COD_PRODUTO, DESCRICAO_PRODUTO, NCM) e Grupo B vazio é aceito."""
    xlsx = _make_xlsx(
        ["COD_PRODUTO", "DESCRICAO_PRODUTO", "NCM"],
        [
            ["00042", "Arroz Parboilizado 1kg", "1006.30.21"],
            ["00043", "Feijão Carioca 1kg", "07133399"],
        ],
    )
    preview = parse_and_validate_upload("simples.xlsx", xlsx)
    assert preview.can_confirm is True
    assert preview.total_rows == 2
    assert len(preview.accepted_rows) == 2
    assert preview.rows[0].cod_produto_original == "00042"
    assert preview.rows[0].ncm_original == "1006.30.21"
    assert preview.rows[0].ncm_normalizado == "10063021"
    assert preview.rows[0].group_b_payload == {}
    assert any("Grupo B" in w for w in preview.file_warnings)


def test_leading_zeros_preserved_and_ncm_empty_or_invalid_generates_pending_without_blocking() -> None:
    """Zeros à esquerda são preservados; NCM vazio/inválido gera pendência/aviso sem descartar arquivo."""
    csv_text = (
        "COD_PRODUTO;DESCRICAO_PRODUTO;NCM;CEST;UNIDADE_MEDIDA;FINALIDADE_PRODUTO;ALIQUOTA_ICMS\n"
        "00001;ARROZ INTEGRAL 1KG;;0100100; kg ;alimentacao_humana;18,00\n"
        "00002;ITEM COM NCM CURTO;1006;;un;NAO_INFORMADO;18%\n"
    ).encode("utf-8-sig")

    preview = parse_and_validate_upload("cadastro.csv", csv_text)
    assert preview.file_ext == "csv"
    assert len(preview.accepted_rows) == 2
    assert len(preview.rejected_rows) == 0

    r1, r2 = preview.rows
    assert r1.cod_produto_original == "00001"
    assert r1.cest_original == "0100100"
    assert r1.unidade_medida_original == "kg"
    assert r1.unidade_medida_normalizada == "KG"
    assert r1.finalidade_normalizada == "ALIMENTACAO_HUMANA"
    assert any(
        i.code == "NCM_NAO_INFORMADO" and i.severity == IssueSeverity.PENDING_FISCAL
        for i in r1.issues
    )

    assert r2.ncm_original == "1006"
    assert r2.ncm_normalizado is None
    assert any(i.code == "NCM_FORMATO_INVALIDO" for i in r2.issues)
    assert any(i.code == "ALIQUOTA_FORMATO_AMBIGUO" for i in r2.issues)


def test_duplicate_cod_produto_rejects_only_duplicate_row_and_builds_safe_report() -> None:
    """Duplicidade de COD_PRODUTO rejeita a linha duplicada e relatório neutraliza formula injection."""
    csv_text = (
        "COD_PRODUTO,DESCRICAO_PRODUTO,NCM\n"
        "=001,ARROZ HUMANO,10063021\n"
        "=001,ARROZ DUPLICADO,10063021\n"
        "002,,10063021\n"
    ).encode("utf-8")

    preview = parse_and_validate_upload("dups.csv", csv_text)
    assert len(preview.accepted_rows) == 1
    assert len(preview.rejected_rows) == 2
    assert any(i.code == "COD_PRODUTO_DUPLICADO" for i in preview.rejected_rows[0].issues)
    assert any(i.code == "DESCRICAO_OBRIGATORIA" for i in preview.rejected_rows[1].issues)

    report_csv = build_validation_report_csv(preview).decode("utf-8-sig")
    assert "'=001" in report_csv


def test_limits_101_products_over_5mb_and_malformed_files_are_rejected() -> None:
    """101 produtos, > 5 MB, extensão proibida e CSV malformado são rejeitados com mensagem clara."""
    # 101 produtos em CSV
    lines = ["COD_PRODUTO,DESCRICAO_PRODUTO,NCM"] + [
        f"{i:04d},PRODUTO {i},10063021" for i in range(1, 102)
    ]
    with pytest.raises(ImportValidationError, match="100"):
        parse_and_validate_upload("lote_101.csv", "\n".join(lines).encode("utf-8"))

    # 101 produtos em XLSX
    xlsx_101 = _make_xlsx(
        ["COD_PRODUTO", "DESCRICAO_PRODUTO", "NCM"],
        [[f"{i:04d}", f"PRODUTO {i}", "10063021"] for i in range(1, 102)],
    )
    with pytest.raises(ImportValidationError, match="100"):
        parse_and_validate_upload("lote_101.xlsx", xlsx_101)

    # > 5 MB
    oversized = b"COD_PRODUTO,DESCRICAO_PRODUTO\n" + (b"a" * (5 * 1024 * 1024 + 10))
    with pytest.raises(ImportValidationError, match="5 MB"):
        parse_and_validate_upload("grande.csv", oversized)

    # Extensão proibida (.xlsm)
    with pytest.raises(ImportValidationError, match="Extensão não permitida"):
        parse_and_validate_upload("macro.xlsm", b"fake")

    # CSV binário / malformado
    with pytest.raises(ImportValidationError, match="binários nulos"):
        parse_and_validate_upload("corrompido.csv", b"COD_PRODUTO,DESCRICAO\x00\n1,A\n")

    with pytest.raises(ImportValidationError, match="delimitador"):
        parse_and_validate_upload("sem_delimitador.csv", b"APENAS_UMA_COLUNA\nvalor\n")
