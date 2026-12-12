"""Testes de segurança: Cloudflare Turnstile, sessão visitante, XLSX malicioso e Formula Injection."""

from __future__ import annotations

import io
import zipfile

import pytest
from openpyxl import Workbook, load_workbook

from rtc_control_tower.security import (
    TURNSTILE_TEST_SECRET_ALWAYS_FAILS,
    TURNSTILE_TEST_SECRET_ALWAYS_PASSES,
    TURNSTILE_TEST_SECRET_TOKEN_SPENT,
    XlsxSecurityError,
    is_formula_injection_risk,
    issue_visitor_session_token,
    sanitize_excel_cell,
    validate_xlsx_bytes,
    verify_turnstile_token,
    verify_visitor_session_token,
)


def _make_xlsx_bytes(rows: list[list[object]], sheet_name: str = "PRODUTOS") -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_name
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# =============================================================================
# 1. Cloudflare Turnstile (chaves oficiais de teste da Cloudflare — backend real)
# =============================================================================

def test_turnstile_official_test_keys_pass_fail_spent_and_comm_error() -> None:
    res_ok = verify_turnstile_token("XXXX.DUMMY.TOKEN.XXXX", TURNSTILE_TEST_SECRET_ALWAYS_PASSES)
    assert res_ok.success is True
    assert res_ok.status == "verified"

    res_fail = verify_turnstile_token("XXXX.DUMMY.TOKEN.XXXX", TURNSTILE_TEST_SECRET_ALWAYS_FAILS)
    assert res_fail.success is False
    assert res_fail.status == "rejected"

    res_spent = verify_turnstile_token("XXXX.DUMMY.TOKEN.XXXX", TURNSTILE_TEST_SECRET_TOKEN_SPENT)
    assert res_spent.success is False
    assert res_spent.status == "expired_or_reused"
    assert "timeout-or-duplicate" in res_spent.error_codes

    res_missing = verify_turnstile_token("", TURNSTILE_TEST_SECRET_ALWAYS_PASSES)
    assert res_missing.success is False
    assert res_missing.status == "missing_token"

    # Falha de comunicação controlada (porta local inexistente)
    res_comm = verify_turnstile_token(
        "XXXX.DUMMY.TOKEN.XXXX",
        TURNSTILE_TEST_SECRET_ALWAYS_PASSES,
        verify_url="http://127.0.0.1:59999/unreachable",
        timeout_seconds=1.0,
    )
    assert res_comm.success is False
    assert res_comm.status == "communication_error"


# =============================================================================
# 2. Sessão temporária de visitante assinada por HMAC-SHA256 (Alternativa B)
# =============================================================================

def test_visitor_session_token_issue_verify_tamper_and_expiry() -> None:
    secret = "chave_local_teste_assinatura_hmac_32bytes"
    token, issued = issue_visitor_session_token(secret, ttl_seconds=60, now_ts=1_700_000_000)

    verified = verify_visitor_session_token(token, secret, now_ts=1_700_000_030)
    assert verified.session_id == issued.session_id
    assert verified.visitor_key_hash == issued.visitor_key_hash

    # Token adulterado
    with pytest.raises(ValueError, match="Assinatura"):
        verify_visitor_session_token(token[:-2] + "00", secret, now_ts=1_700_000_030)

    # Token expirado
    with pytest.raises(ValueError, match="expirado"):
        verify_visitor_session_token(token, secret, now_ts=1_700_000_061)


# =============================================================================
# 3. Segurança de arquivos XLSX (rejeição de extensões, macros, ZIP bomb, links)
# =============================================================================

def test_xlsx_valid_file_passes() -> None:
    data = _make_xlsx_bytes([
        ["COD_PRODUTO", "DESCRICAO_PRODUTO", "NCM", "FINALIDADE_PRODUTO"],
        ["0001", "ARROZ BRANCO TIPO 1 5KG", "10063021", "alimentacao_humana"],
        ["0002", "ARROZ PET ALIMENTACAO ANIMAL 5KG", "10063021", "alimentacao_animal"],
    ])
    report = validate_xlsx_bytes("produtos_teste.xlsx", data)
    assert report.product_count == 2
    assert report.formula_cells_detected == 0


@pytest.mark.parametrize("bad_name", ["planilha.xls", "macro.xlsm", "dados.csv", "virus.exe"])
def test_xlsx_rejects_disallowed_extensions(bad_name: str) -> None:
    with pytest.raises(XlsxSecurityError, match="Extensão não permitida"):
        validate_xlsx_bytes(bad_name, b"PK\x03\x04dummy")


def test_xlsx_rejects_spoofed_binary_signature() -> None:
    with pytest.raises(XlsxSecurityError, match="Assinatura binária"):
        validate_xlsx_bytes("falso.xlsx", b"MZ\x90\x00NOT_A_ZIP_EXE")


def test_xlsx_rejects_oversized_file() -> None:
    with pytest.raises(XlsxSecurityError, match="excede o limite"):
        validate_xlsx_bytes("grande.xlsx", b"PK\x03\x04" + b"0" * (5 * 1024 * 1024 + 10))


def test_xlsx_rejects_embedded_vba_macro() -> None:
    valid = _make_xlsx_bytes([["COD_PRODUTO", "DESCRICAO_PRODUTO"], ["001", "ITEM"]])
    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(valid), "r") as zin, zipfile.ZipFile(buf, "w") as zout:
        for item in zin.infolist():
            zout.writestr(item, zin.read(item.filename))
        zout.writestr("xl/vbaProject.bin", b"FAKE_VBA_MACRO")
    with pytest.raises(XlsxSecurityError, match="Macros ou binários"):
        validate_xlsx_bytes("com_macro.xlsx", buf.getvalue())


def test_xlsx_rejects_external_links() -> None:
    valid = _make_xlsx_bytes([["COD_PRODUTO", "DESCRICAO_PRODUTO"], ["001", "ITEM"]])
    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(valid), "r") as zin, zipfile.ZipFile(buf, "w") as zout:
        for item in zin.infolist():
            zout.writestr(item, zin.read(item.filename))
        zout.writestr("xl/externalLinks/externalLink1.xml", b"<externalLink/>")
    with pytest.raises(XlsxSecurityError, match="Links externos"):
        validate_xlsx_bytes("link_externo.xlsx", buf.getvalue())


def test_xlsx_rejects_zip_bomb() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("xl/workbook.xml", "<workbook/>")
        zf.writestr("xl/huge.xml", b"A" * (26 * 1024 * 1024))
    with pytest.raises(XlsxSecurityError, match="ZIP bomb"):
        validate_xlsx_bytes("bomb.xlsx", buf.getvalue())


def test_xlsx_rejects_over_100_products() -> None:
    rows = [["COD_PRODUTO", "DESCRICAO_PRODUTO"]] + [[f"{i:04d}", f"PRODUTO {i}"] for i in range(101)]
    data = _make_xlsx_bytes(rows)
    with pytest.raises(XlsxSecurityError, match="excede o limite de 100"):
        validate_xlsx_bytes("101_produtos.xlsx", data)


# =============================================================================
# 4. Neutralização de Formula Injection na saída Excel
# =============================================================================

@pytest.mark.parametrize(
    "malicious",
    [
        "=CMD|' /C calc'!A0",
        "+2+3+cmd|' /C calc'!A0",
        "-2+3+cmd|' /C calc'!A0",
        "@SUM(1+1)*cmd|' /C calc'!A0",
        "   =HYPERLINK(\"http://evil.example\",\"Clique\")",
        "\t=1+1",
        "\r\n+1+1",
    ],
)
def test_formula_injection_neutralized_on_export(malicious: str) -> None:
    assert is_formula_injection_risk(malicious) is True
    sanitized = sanitize_excel_cell(malicious)
    assert isinstance(sanitized, str)
    assert sanitized.startswith("'")

    # Verifica gravação e releitura no Excel sem executar fórmula
    wb = Workbook()
    ws = wb.active
    ws["A1"] = sanitized
    ws["A1"].number_format = "@"
    buf = io.BytesIO()
    wb.save(buf)

    wb2 = load_workbook(io.BytesIO(buf.getvalue()), data_only=False)
    cell_val = wb2.active["A1"].value
    assert str(cell_val).startswith("'")
