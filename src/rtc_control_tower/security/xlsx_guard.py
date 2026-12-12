"""Validação de segurança para arquivos Excel (.xlsx exclusivamente) em memória."""

from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass

from openpyxl import load_workbook

MAX_XLSX_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_UNCOMPRESSED_BYTES = 25 * 1024 * 1024  # 25 MB (proteção anti-ZIP bomb)
MAX_ZIP_ENTRIES = 200
MAX_PRODUCTS = 100
MAX_SHEET_ROWS = 500
MAX_SHEET_COLS = 50
ZIP_MAGIC = b"PK\x03\x04"

REQUIRED_COLUMNS = frozenset({"COD_PRODUTO", "DESCRICAO_PRODUTO"})


class XlsxSecurityError(ValueError):
    """Erro levantado quando um arquivo enviado viola as políticas de segurança XLSX."""


@dataclass(frozen=True)
class XlsxValidationReport:
    """Resultado da validação estrutural e de segurança de um arquivo XLSX."""

    file_name: str
    size_bytes: int
    uncompressed_bytes: int
    sheet_name: str
    headers: tuple[str, ...]
    product_count: int
    formula_cells_detected: int


def validate_xlsx_bytes(
    file_name: str,
    content: bytes,
    *,
    max_bytes: int = MAX_XLSX_BYTES,
    max_uncompressed_bytes: int = MAX_UNCOMPRESSED_BYTES,
    max_products: int = MAX_PRODUCTS,
) -> XlsxValidationReport:
    """Valida arquivo exclusivamente .xlsx em memória contra arquivos maliciosos e limites."""
    lower_name = file_name.strip().lower()
    if not lower_name.endswith(".xlsx"):
        raise XlsxSecurityError(
            f"Extensão não permitida ({file_name!r}). Apenas arquivos .xlsx são aceitos."
        )

    size_bytes = len(content)
    if size_bytes == 0:
        raise XlsxSecurityError("Arquivo vazio.")
    if size_bytes > max_bytes:
        raise XlsxSecurityError(
            f"Arquivo excede o limite de {max_bytes // (1024 * 1024)} MB ({size_bytes} bytes)."
        )

    if not content.startswith(ZIP_MAGIC):
        raise XlsxSecurityError("Assinatura binária incompatível com arquivo XLSX válido.")

    buf = io.BytesIO(content)
    try:
        zf = zipfile.ZipFile(buf, "r")
    except zipfile.BadZipFile as exc:
        raise XlsxSecurityError("Arquivo XLSX corrompido ou estrutura ZIP inválida.") from exc

    with zf:
        infos = zf.infolist()
        if len(infos) > MAX_ZIP_ENTRIES:
            raise XlsxSecurityError(f"Arquivo contém entradas ZIP em excesso ({len(infos)}).")

        total_uncompressed = 0
        names: set[str] = set()
        for info in infos:
            entry_lower = info.filename.lower()
            names.add(entry_lower)
            if ".." in info.filename or info.filename.startswith(("/", "\\")):
                raise XlsxSecurityError(f"Caminho interno suspeito no ZIP: {info.filename!r}")
            if "vbaproject" in entry_lower or entry_lower.endswith(".bin"):
                raise XlsxSecurityError("Macros ou binários embarcados (.bin/VBA) são proibidos.")
            if entry_lower.startswith("xl/externallinks/"):
                raise XlsxSecurityError("Links externos embarcados no XLSX são proibidos.")

            total_uncompressed += info.file_size
            if total_uncompressed > max_uncompressed_bytes:
                raise XlsxSecurityError(
                    "Conteúdo descompactado excede o limite seguro (proteção anti-ZIP bomb)."
                )

            if entry_lower.endswith(".rels"):
                rel_data = zf.read(info.filename).decode("utf-8", errors="ignore")
                if 'TargetMode="External"' in rel_data and "http" in rel_data.lower():
                    raise XlsxSecurityError("Referências/links externos em relacionamentos XML são proibidos.")

        if "[content_types].xml" not in names or "xl/workbook.xml" not in names:
            raise XlsxSecurityError("Estrutura interna obrigatória de XLSX ausente.")

        content_types = zf.read("[Content_Types].xml").decode("utf-8", errors="ignore").lower()
        if "macroenabled" in content_types or "vbaproject" in content_types:
            raise XlsxSecurityError("Planilhas habilitadas para macros são proibidas.")

    # Inspeção de abas, limites, colunas e fórmulas (sem executar fórmulas)
    wb = load_workbook(io.BytesIO(content), read_only=True, data_only=False)
    try:
        sheet = wb["PRODUTOS"] if "PRODUTOS" in wb.sheetnames else wb.active
        if sheet is None:
            raise XlsxSecurityError("Nenhuma aba encontrada no arquivo XLSX.")

        rows_iter = sheet.iter_rows(values_only=True)
        try:
            header_row = next(rows_iter)
        except StopIteration as exc:
            raise XlsxSecurityError("Planilha sem cabeçalho.") from exc

        headers = tuple(str(h).strip().upper() if h is not None else "" for h in header_row)
        non_empty_headers = tuple(h for h in headers if h)
        if len(non_empty_headers) > MAX_SHEET_COLS:
            raise XlsxSecurityError(f"Número de colunas excede o limite ({MAX_SHEET_COLS}).")

        missing_cols = REQUIRED_COLUMNS - set(non_empty_headers)
        if missing_cols:
            raise XlsxSecurityError(f"Colunas obrigatórias ausentes: {sorted(missing_cols)}")

        product_count = 0
        scanned_rows = 0
        formula_cells = 0
        for row in rows_iter:
            scanned_rows += 1
            if scanned_rows > MAX_SHEET_ROWS:
                raise XlsxSecurityError(f"Total de linhas excede o limite de segurança ({MAX_SHEET_ROWS}).")
            if all(cell is None or str(cell).strip() == "" for cell in row):
                continue
            product_count += 1
            if product_count > max_products:
                raise XlsxSecurityError(
                    f"Quantidade de produtos ({product_count}) excede o limite de {max_products}."
                )
            for cell in row:
                if isinstance(cell, str) and cell.lstrip().startswith("="):
                    formula_cells += 1

        return XlsxValidationReport(
            file_name=file_name,
            size_bytes=size_bytes,
            uncompressed_bytes=total_uncompressed,
            sheet_name=sheet.title,
            headers=non_empty_headers,
            product_count=product_count,
            formula_cells_detected=formula_cells,
        )
    finally:
        wb.close()
