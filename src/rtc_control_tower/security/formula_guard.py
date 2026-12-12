"""Proteção contra Formula Injection na geração de arquivos Excel (.xlsx)."""

from __future__ import annotations

import re

# Detecta '=', '+', '-', '@' precedidos opcionalmente por espaços ou caracteres de controle (0x00-0x20)
_DANGEROUS_PREFIX_RE = re.compile(r"^[\x00-\x20]*[=+\-@]")


def is_formula_injection_risk(value: object) -> bool:
    """Retorna True se o valor textual inicia com símbolo de fórmula (com ou sem espaços/controle)."""
    if not isinstance(value, str) or not value:
        return False
    return bool(_DANGEROUS_PREFIX_RE.match(value))


def sanitize_excel_cell(value: object) -> object:
    """Neutraliza Formula Injection prefixando com apóstrofo sem alterar tipos numéricos/None."""
    if value is None or not isinstance(value, str):
        return value
    if is_formula_injection_risk(value):
        return f"'{value}"
    return value
