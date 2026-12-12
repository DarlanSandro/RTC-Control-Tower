"""Normalizadores puros da Etapa 7 — preservam sempre o valor original intacto."""

from __future__ import annotations

import re
import unicodedata
from decimal import Decimal, InvalidOperation

_DIGITS_RE = re.compile(r"\D+")
_SPACES_RE = re.compile(r"\s+")

_FINALIDADE_MAP: dict[str, str] = {
    "ALIMENTACAO_HUMANA": "ALIMENTACAO_HUMANA",
    "ALIMENTACAO HUMANA": "ALIMENTACAO_HUMANA",
    "CONSUMO HUMANO": "ALIMENTACAO_HUMANA",
    "ALIMENTACAO_ANIMAL": "ALIMENTACAO_ANIMAL",
    "ALIMENTACAO ANIMAL": "ALIMENTACAO_ANIMAL",
    "RACAO ANIMAL": "ALIMENTACAO_ANIMAL",
    "PET": "ALIMENTACAO_ANIMAL",
    "USO_INDUSTRIAL": "USO_INDUSTRIAL",
    "USO INDUSTRIAL": "USO_INDUSTRIAL",
    "INDUSTRIAL": "USO_INDUSTRIAL",
    "OUTRA": "OUTRA",
    "OUTRAS": "OUTRA",
    "NAO_INFORMADO": "NAO_INFORMADO",
    "NAO_INFORMADA": "NAO_INFORMADO",
    "NAO INFORMADO": "NAO_INFORMADO",
    "NAO INFORMADA": "NAO_INFORMADO",
}


def _strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def coerce_cell_to_text(value: object) -> str | None:
    """Converte célula Excel/CSV para texto preservando zeros à esquerda.

    Evita o artefato clássico do Excel de retornar inteiros como float ('10063021.0').
    """
    if value is None:
        return None
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return str(value)
    text = str(value).strip()
    return text if text != "" else None


def normalize_header(raw_header: object) -> str:
    """Normaliza nome de coluna para chave canônica ASCII em maiúsculas."""
    text = coerce_cell_to_text(raw_header)
    if not text:
        return ""
    clean = _strip_accents(text).upper()
    clean = re.sub(r"[^A-Z0-9]+", "_", clean).strip("_")
    return clean


def normalize_description(raw: str) -> str:
    """Normaliza espaços e caixa da descrição sem alterar a original."""
    return _SPACES_RE.sub(" ", raw.strip()).upper()


def normalize_ncm(raw: str | None) -> tuple[str | None, bool]:
    """Retorna (ncm_normalizado_digits, eh_valido_8_digitos).

    Não inventa nem completa dígitos ausentes.
    """
    if raw is None:
        return None, False
    digits = _DIGITS_RE.sub("", raw)
    if not digits:
        return None, False
    return digits, (len(digits) == 8)


def normalize_digits_code(raw: str | None) -> str | None:
    """Extrai apenas dígitos de códigos como CEST ou GTIN sem alterar o original."""
    if raw is None:
        return None
    digits = _DIGITS_RE.sub("", raw)
    return digits if digits else None


def validate_gtin_format(raw: str | None) -> bool:
    """Valida se o GTIN/EAN possui comprimento padrão (8, 12, 13 ou 14 dígitos) e dígito verificador."""
    digits = normalize_digits_code(raw)
    if not digits or len(digits) not in (8, 12, 13, 14):
        return False
    body = [int(ch) for ch in digits[:-1]]
    check = int(digits[-1])
    total = 0
    for idx, digit in enumerate(reversed(body)):
        total += digit * (3 if idx % 2 == 0 else 1)
    expected = (10 - (total % 10)) % 10
    return check == expected


def normalize_unit(raw: str | None) -> str | None:
    """Normaliza unidade de medida (ex.: ' kg ' -> 'KG') sem alterar a original."""
    if raw is None:
        return None
    clean = _SPACES_RE.sub(" ", _strip_accents(raw.strip())).upper()
    return clean if clean else None


def normalize_finalidade(raw: str | None) -> tuple[str | None, bool]:
    """Normaliza FINALIDADE_PRODUTO para o domínio canônico.

    Retorna (valor_canonico_ou_None, valido). Entradas desconhecidas retornam (None, False).
    """
    if raw is None:
        return None, True
    key = _SPACES_RE.sub(" ", _strip_accents(raw.strip())).upper()
    if not key:
        return None, True
    mapped = _FINALIDADE_MAP.get(key)
    if mapped is not None:
        return mapped, True
    return None, False


def parse_tax_rate_string(raw: str | None) -> tuple[Decimal | None, bool]:
    """Valida alíquota percentual (ex.: '18,00' ou '18.00' = 18%).

    Não converte silenciosamente formatos ambíguos (ex.: com '%' + múltiplos separadores).
    """
    if raw is None:
        return None, True
    text = raw.strip()
    if not text:
        return None, True
    if "%" in text:
        return None, False
    if "," in text and "." in text:
        return None, False
    candidate = text.replace(",", ".")
    try:
        dec = Decimal(candidate)
    except InvalidOperation:
        return None, False
    if dec < Decimal("0") or dec > Decimal("100"):
        return None, False
    return dec, True
