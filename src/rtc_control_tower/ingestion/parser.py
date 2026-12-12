"""Parser e validador de arquivos de importação Excel (.xlsx) e CSV (.csv) — Etapa 7."""

from __future__ import annotations

import csv
import hashlib
import io

from openpyxl import load_workbook

from rtc_control_tower.ingestion.models import (
    GROUP_B_COLUMNS,
    ImportPreviewResult,
    IssueSeverity,
    ParsedProductRow,
    REQUIRED_PRODUCT_COLUMNS,
    RowValidationIssue,
    TEMPLATE_VERSION,
)
from rtc_control_tower.ingestion.normalizers import (
    coerce_cell_to_text,
    normalize_description,
    normalize_finalidade,
    normalize_header,
    normalize_ncm,
    normalize_unit,
    parse_tax_rate_string,
    validate_gtin_format,
)
from rtc_control_tower.security.formula_guard import sanitize_excel_cell
from rtc_control_tower.security.xlsx_guard import (
    MAX_PRODUCTS,
    MAX_XLSX_BYTES,
    XlsxSecurityError,
    validate_xlsx_bytes,
)

MAX_UPLOAD_BYTES = MAX_XLSX_BYTES  # 5 MB
MAX_UPLOAD_PRODUCTS = MAX_PRODUCTS  # 100 produtos no piloto
_RATE_FIELDS = ("ALIQUOTA_ICMS", "ALIQUOTA_PIS", "ALIQUOTA_COFINS")


class ImportValidationError(ValueError):
    """Erro bloqueante de arquivo (extensão, tamanho, corrupção, cabeçalho ou limite de linhas)."""


def _decode_csv_bytes(content: bytes) -> str:
    """Decodifica CSV de forma segura (rejeitando conteúdo binário nulo)."""
    if b"\x00" in content:
        raise ImportValidationError("Arquivo CSV inválido: contém bytes binários nulos.")
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ImportValidationError("Não foi possível decodificar o arquivo CSV em UTF-8 ou Latin-1.")


def _detect_csv_delimiter(sample_line: str) -> str:
    """Detecta delimitador ';' ou ',' priorizando o mais frequente no cabeçalho."""
    semi = sample_line.count(";")
    comma = sample_line.count(",")
    if semi == 0 and comma == 0:
        raise ImportValidationError(
            "Arquivo CSV malformado: não foi encontrado delimitador válido (',' ou ';') no cabeçalho."
        )
    return ";" if semi >= comma else ","


def _read_xlsx_rows(
    file_name: str, content: bytes, *, max_bytes: int, max_products: int
) -> tuple[tuple[str, ...], list[tuple[int, list[object]]], dict[str, str | None], str]:
    """Valida segurança XLSX via xlsx_guard e extrai cabeçalho, linhas e metadados da aba EMPRESA."""
    try:
        validate_xlsx_bytes(
            file_name, content, max_bytes=max_bytes, max_products=max_products
        )
    except XlsxSecurityError as exc:
        raise ImportValidationError(str(exc)) from exc

    wb = load_workbook(io.BytesIO(content), read_only=True, data_only=False)
    try:
        ws = wb["PRODUTOS"] if "PRODUTOS" in wb.sheetnames else wb.active
        rows_iter = ws.iter_rows(values_only=True)
        raw_header = next(rows_iter)
        orig_headers = tuple(coerce_cell_to_text(h) or "" for h in raw_header)

        data_rows: list[tuple[int, list[object]]] = []
        for row_idx, row in enumerate(rows_iter, start=2):
            vals = list(row)
            if not any(coerce_cell_to_text(v) is not None for v in vals):
                continue
            data_rows.append((row_idx, vals))

        company_meta: dict[str, str | None] = {}
        tpl_version = TEMPLATE_VERSION
        if "EMPRESA" in wb.sheetnames:
            ws_emp = wb["EMPRESA"]
            for emp_row in ws_emp.iter_rows(min_row=2, values_only=True):
                if not emp_row or len(emp_row) < 2:
                    continue
                key = normalize_header(emp_row[0])
                val = coerce_cell_to_text(emp_row[1])
                if not key:
                    continue
                if key == "TEMPLATE_VERSION" and val:
                    tpl_version = val
                else:
                    company_meta[key] = val

        return orig_headers, data_rows, company_meta, tpl_version
    finally:
        wb.close()


def _read_csv_rows(
    content: bytes, *, max_bytes: int, max_products: int
) -> tuple[tuple[str, ...], list[tuple[int, list[object]]]]:
    """Valida e lê arquivo CSV em memória respeitando limites de 5 MB e 100 produtos."""
    if len(content) == 0:
        raise ImportValidationError("Arquivo CSV vazio.")
    if len(content) > max_bytes:
        raise ImportValidationError(
            f"Arquivo CSV excede o limite de {max_bytes // (1024 * 1024)} MB ({len(content)} bytes)."
        )

    text = _decode_csv_bytes(content)
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        raise ImportValidationError("Arquivo CSV sem conteúdo.")

    delimiter = _detect_csv_delimiter(lines[0])
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    try:
        header_row = next(reader)
    except StopIteration as exc:
        raise ImportValidationError("Arquivo CSV sem cabeçalho.") from exc

    orig_headers = tuple((h or "").strip() for h in header_row)
    data_rows: list[tuple[int, list[object]]] = []
    for row_idx, row in enumerate(reader, start=2):
        if not any((cell or "").strip() for cell in row):
            continue
        data_rows.append((row_idx, list(row)))
        if len(data_rows) > max_products:
            raise ImportValidationError(
                f"Arquivo excede o limite do piloto de {max_products} produtos por análise."
            )

    if not data_rows:
        raise ImportValidationError("Arquivo CSV não contém linhas de produtos preenchidas.")
    return orig_headers, data_rows


def _validate_and_parse_row(
    row_number: int,
    norm_headers: tuple[str, ...],
    values: list[object],
    seen_codes: set[str],
) -> ParsedProductRow:
    """Valida e normaliza uma linha de produto preservando todos os dados originais."""
    raw_payload: dict[str, str | None] = {}
    for idx, col in enumerate(norm_headers):
        if not col:
            continue
        raw_val = values[idx] if idx < len(values) else None
        raw_payload[col] = coerce_cell_to_text(raw_val)

    issues: list[RowValidationIssue] = []

    cod_orig = raw_payload.get("COD_PRODUTO")
    desc_orig = raw_payload.get("DESCRICAO_PRODUTO")

    if not cod_orig:
        issues.append(
            RowValidationIssue(
                row_number=row_number,
                field="COD_PRODUTO",
                severity=IssueSeverity.ERROR,
                code="COD_PRODUTO_OBRIGATORIO",
                message="COD_PRODUTO é obrigatório e não foi informado.",
            )
        )
    else:
        if cod_orig in seen_codes:
            issues.append(
                RowValidationIssue(
                    row_number=row_number,
                    field="COD_PRODUTO",
                    severity=IssueSeverity.ERROR,
                    code="COD_PRODUTO_DUPLICADO",
                    message=f"COD_PRODUTO '{cod_orig}' duplicado no mesmo arquivo.",
                )
            )
        else:
            seen_codes.add(cod_orig)

    if not desc_orig:
        issues.append(
            RowValidationIssue(
                row_number=row_number,
                field="DESCRICAO_PRODUTO",
                severity=IssueSeverity.ERROR,
                code="DESCRICAO_OBRIGATORIA",
                message="DESCRICAO_PRODUTO é obrigatória e não foi informada.",
            )
        )

    # NCM: recomendado; ausência gera pendência fiscal, formato inválido gera alerta/pendência (nunca descarta arquivo)
    ncm_orig = raw_payload.get("NCM")
    ncm_norm, ncm_valid = normalize_ncm(ncm_orig)
    if ncm_orig is None:
        issues.append(
            RowValidationIssue(
                row_number=row_number,
                field="NCM",
                severity=IssueSeverity.PENDING_FISCAL,
                code="NCM_NAO_INFORMADO",
                message="NCM não informado: gera pendência fiscal de identificação.",
            )
        )
    elif not ncm_valid:
        issues.append(
            RowValidationIssue(
                row_number=row_number,
                field="NCM",
                severity=IssueSeverity.WARNING,
                code="NCM_FORMATO_INVALIDO",
                message=f"NCM '{ncm_orig}' não possui 8 dígitos numéricos após normalização ('{ncm_norm or ''}').",
            )
        )

    # GTIN/EAN opcional
    gtin_orig = raw_payload.get("GTIN_EAN")
    if gtin_orig is not None and not validate_gtin_format(gtin_orig):
        issues.append(
            RowValidationIssue(
                row_number=row_number,
                field="GTIN_EAN",
                severity=IssueSeverity.WARNING,
                code="GTIN_FORMATO_INVALIDO",
                message=f"GTIN_EAN '{gtin_orig}' possui comprimento ou dígito verificador inválido.",
            )
        )

    # Unidade de medida
    unid_orig = raw_payload.get("UNIDADE_MEDIDA")
    unid_norm = normalize_unit(unid_orig)

    # Finalidade opcional
    fin_orig = raw_payload.get("FINALIDADE_PRODUTO")
    fin_norm, fin_valid = normalize_finalidade(fin_orig)
    if not fin_valid:
        issues.append(
            RowValidationIssue(
                row_number=row_number,
                field="FINALIDADE_PRODUTO",
                severity=IssueSeverity.WARNING,
                code="FINALIDADE_INVALIDA",
                message=(
                    f"FINALIDADE_PRODUTO '{fin_orig}' não reconhecida. "
                    "Valores aceitos: ALIMENTACAO_HUMANA, ALIMENTACAO_ANIMAL, USO_INDUSTRIAL, OUTRA, NAO_INFORMADO."
                ),
            )
        )

    # Grupo B (todos opcionais — nunca bloqueiam arquivo se vazios)
    group_b_payload: dict[str, str | None] = {}
    for col in GROUP_B_COLUMNS:
        if col in raw_payload and raw_payload[col] is not None:
            group_b_payload[col] = raw_payload[col]

    for rate_col in _RATE_FIELDS:
        if rate_col in group_b_payload:
            _, rate_ok = parse_tax_rate_string(group_b_payload[rate_col])
            if not rate_ok:
                issues.append(
                    RowValidationIssue(
                        row_number=row_number,
                        field=rate_col,
                        severity=IssueSeverity.WARNING,
                        code="ALIQUOTA_FORMATO_AMBIGUO",
                        message=(
                            f"{rate_col}='{group_b_payload[rate_col]}' fora do padrão numérico percentual "
                            "(ex.: '18,00' para 18%). Valor original preservado sem conversão silenciosa."
                        ),
                    )
                )

    has_error = any(i.severity == IssueSeverity.ERROR for i in issues)
    has_warn_or_pending = any(
        i.severity in (IssueSeverity.WARNING, IssueSeverity.PENDING_FISCAL) for i in issues
    )
    status = "error" if has_error else ("warning" if has_warn_or_pending else "ok")

    return ParsedProductRow(
        row_number=row_number,
        cod_produto_original=cod_orig or "",
        descricao_original=desc_orig or "",
        descricao_normalizada=normalize_description(desc_orig) if desc_orig else "",
        ncm_original=ncm_orig,
        ncm_normalizado=ncm_norm if ncm_valid else None,
        cest_original=raw_payload.get("CEST"),
        gtin_ean_original=gtin_orig,
        unidade_medida_original=unid_orig,
        unidade_medida_normalizada=unid_norm,
        categoria=raw_payload.get("CATEGORIA"),
        marca=raw_payload.get("MARCA"),
        origem_produto=raw_payload.get("ORIGEM_PRODUTO"),
        finalidade_original=fin_orig,
        finalidade_normalizada=fin_norm,
        raw_payload=raw_payload,
        group_b_payload=group_b_payload,
        validation_status=status,
        issues=tuple(issues),
    )


def parse_and_validate_upload(
    file_name: str,
    content: bytes,
    *,
    max_bytes: int = MAX_UPLOAD_BYTES,
    max_products: int = MAX_UPLOAD_PRODUCTS,
) -> ImportPreviewResult:
    """Valida extensão, limites, estrutura e linhas de um arquivo .xlsx ou .csv em memória."""
    clean_name = file_name.strip()
    lower_name = clean_name.lower()
    if lower_name.endswith(".xlsx"):
        file_ext = "xlsx"
    elif lower_name.endswith(".csv"):
        file_ext = "csv"
    else:
        raise ImportValidationError(
            f"Extensão não permitida ({file_name!r}). Apenas arquivos .xlsx e .csv são aceitos."
        )

    file_sha256 = hashlib.sha256(content).hexdigest()
    company_meta: dict[str, str | None] = {}
    template_version = TEMPLATE_VERSION

    if file_ext == "xlsx":
        orig_headers, data_rows, company_meta, template_version = _read_xlsx_rows(
            clean_name, content, max_bytes=max_bytes, max_products=max_products
        )
    else:
        orig_headers, data_rows = _read_csv_rows(
            content, max_bytes=max_bytes, max_products=max_products
        )

    norm_headers = tuple(normalize_header(h) for h in orig_headers)
    present_headers = {h for h in norm_headers if h}
    missing_req = REQUIRED_PRODUCT_COLUMNS - present_headers
    if missing_req:
        raise ImportValidationError(
            f"Colunas obrigatórias ausentes no cabeçalho: {', '.join(sorted(missing_req))}."
        )

    if len(data_rows) > max_products:
        raise ImportValidationError(
            f"Arquivo excede o limite do piloto de {max_products} produtos por análise ({len(data_rows)} encontrados)."
        )

    seen_codes: set[str] = set()
    parsed_rows = tuple(
        _validate_and_parse_row(row_num, norm_headers, vals, seen_codes)
        for row_num, vals in data_rows
    )

    file_warnings: list[str] = []
    if not any(r.group_b_payload for r in parsed_rows):
        file_warnings.append(
            "Grupo B (dados tributários atuais) não informado: importação aceita normalmente sem bloqueio."
        )

    return ImportPreviewResult(
        file_name=clean_name,
        file_ext=file_ext,
        file_size_bytes=len(content),
        file_sha256=file_sha256,
        template_version=template_version,
        headers_original=orig_headers,
        headers_normalized=norm_headers,
        rows=parsed_rows,
        company_metadata=company_meta,
        file_warnings=tuple(file_warnings),
    )


def build_validation_report_csv(preview: ImportPreviewResult) -> bytes:
    """Gera relatório CSV (UTF-8-BOM) de rejeições, alertas e pendências, protegido contra formula injection."""
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(["LINHA", "COD_PRODUTO", "CAMPO", "SEVERIDADE", "CODIGO", "MENSAGEM"])
    row_by_num = {r.row_number: r for r in preview.rows}
    for issue in preview.all_issues:
        row_obj = row_by_num.get(issue.row_number)
        cod = row_obj.cod_produto_original if row_obj else ""
        writer.writerow(
            [
                issue.row_number,
                sanitize_excel_cell(cod),
                sanitize_excel_cell(issue.field),
                issue.severity.value,
                issue.code,
                sanitize_excel_cell(issue.message),
            ]
        )
    return ("\ufeff" + buf.getvalue()).encode("utf-8")
