"""Modelos de dados da camada de ingestão e importação (Etapa 7)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

TEMPLATE_VERSION = "1.0.0"

GROUP_A_COLUMNS: tuple[str, ...] = (
    "COD_PRODUTO",
    "DESCRICAO_PRODUTO",
    "NCM",
    "CEST",
    "GTIN_EAN",
    "UNIDADE_MEDIDA",
    "CATEGORIA",
    "MARCA",
    "ORIGEM_PRODUTO",
    "FINALIDADE_PRODUTO",
)

GROUP_B_COLUMNS: tuple[str, ...] = (
    "CST_ICMS",
    "ALIQUOTA_ICMS",
    "CST_PIS",
    "ALIQUOTA_PIS",
    "CST_COFINS",
    "ALIQUOTA_COFINS",
    "CST_IBS_CBS_ATUAL",
    "CCLASS_TRIB_ATUAL",
)

ALL_PRODUCT_COLUMNS: tuple[str, ...] = GROUP_A_COLUMNS + GROUP_B_COLUMNS
REQUIRED_PRODUCT_COLUMNS: frozenset[str] = frozenset({"COD_PRODUTO", "DESCRICAO_PRODUTO"})


class IssueSeverity(str, Enum):
    """Classificação das ocorrências de validação por linha."""

    ERROR = "error"  # Erro bloqueante da linha
    WARNING = "warning"  # Alerta não bloqueante
    PENDING_FISCAL = "pending_fiscal"  # Pendência fiscal/cadastral (ex.: NCM ausente)


@dataclass(frozen=True)
class RowValidationIssue:
    """Ocorrência estruturada detectada durante a validação de uma linha."""

    row_number: int
    field: str
    severity: IssueSeverity
    code: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "row_number": self.row_number,
            "field": self.field,
            "severity": self.severity.value,
            "code": self.code,
            "message": self.message,
        }


@dataclass(frozen=True)
class ParsedProductRow:
    """Linha de produto validada, preservando originais e cópias normalizadas separadas."""

    row_number: int
    cod_produto_original: str
    descricao_original: str
    descricao_normalizada: str
    ncm_original: str | None
    ncm_normalizado: str | None
    cest_original: str | None
    gtin_ean_original: str | None
    unidade_medida_original: str | None
    unidade_medida_normalizada: str | None
    categoria: str | None
    marca: str | None
    origem_produto: str | None
    finalidade_original: str | None
    finalidade_normalizada: str | None
    raw_payload: dict[str, str | None]
    group_b_payload: dict[str, str | None]
    validation_status: str  # 'ok' | 'warning' | 'error'
    issues: tuple[RowValidationIssue, ...] = ()

    @property
    def is_accepted(self) -> bool:
        return self.validation_status != "error"


@dataclass(frozen=True)
class ImportPreviewResult:
    """Resultado completo da pré-validação de um arquivo XLSX ou CSV antes da confirmação."""

    file_name: str
    file_ext: str  # 'xlsx' | 'csv'
    file_size_bytes: int
    file_sha256: str
    template_version: str
    headers_original: tuple[str, ...]
    headers_normalized: tuple[str, ...]
    rows: tuple[ParsedProductRow, ...]
    company_metadata: dict[str, str | None] = field(default_factory=dict)
    file_warnings: tuple[str, ...] = ()

    @property
    def total_rows(self) -> int:
        return len(self.rows)

    @property
    def accepted_rows(self) -> tuple[ParsedProductRow, ...]:
        return tuple(r for r in self.rows if r.is_accepted)

    @property
    def rejected_rows(self) -> tuple[ParsedProductRow, ...]:
        return tuple(r for r in self.rows if not r.is_accepted)

    @property
    def all_issues(self) -> tuple[RowValidationIssue, ...]:
        out: list[RowValidationIssue] = []
        for r in self.rows:
            out.extend(r.issues)
        return tuple(out)

    @property
    def can_confirm(self) -> bool:
        return len(self.accepted_rows) > 0


@dataclass(frozen=True)
class ImportPersistenceResult:
    """Resultado da carga em rtc_staging e promoção transacional para rtc_app."""

    import_id: str
    tenant_id: str
    file_sha256: str
    staged_rows: int
    promoted_products: int
    promoted_import_rows: int
    rejected_rows: int
    idempotent_replay: bool = False
