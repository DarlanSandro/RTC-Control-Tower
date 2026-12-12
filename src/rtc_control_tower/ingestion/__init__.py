"""Camada de ingestão, template Excel/CSV e staging (Etapa 7)."""

from rtc_control_tower.ingestion.demo_loader import (
    DEFAULT_DEMO_CSV_PATH,
    PUBLIC_DEMO_MAX_PRODUCTS,
    load_public_demo_preview,
)
from rtc_control_tower.ingestion.models import (
    ALL_PRODUCT_COLUMNS,
    GROUP_A_COLUMNS,
    GROUP_B_COLUMNS,
    ImportPersistenceResult,
    ImportPreviewResult,
    IssueSeverity,
    ParsedProductRow,
    REQUIRED_PRODUCT_COLUMNS,
    RowValidationIssue,
    TEMPLATE_VERSION,
)
from rtc_control_tower.ingestion.parser import (
    ImportValidationError,
    build_validation_report_csv,
    parse_and_validate_upload,
)
from rtc_control_tower.ingestion.staging_repository import (
    cleanup_expired_staging_rows,
    stage_and_promote_import,
)
from rtc_control_tower.ingestion.template_generator import (
    build_import_template_workbook,
    generate_import_template_bytes,
    write_import_template_file,
)

__all__ = [
    "ALL_PRODUCT_COLUMNS",
    "DEFAULT_DEMO_CSV_PATH",
    "GROUP_A_COLUMNS",
    "GROUP_B_COLUMNS",
    "ImportPersistenceResult",
    "ImportPreviewResult",
    "ImportValidationError",
    "IssueSeverity",
    "PUBLIC_DEMO_MAX_PRODUCTS",
    "ParsedProductRow",
    "REQUIRED_PRODUCT_COLUMNS",
    "RowValidationIssue",
    "TEMPLATE_VERSION",
    "build_import_template_workbook",
    "build_validation_report_csv",
    "cleanup_expired_staging_rows",
    "generate_import_template_bytes",
    "load_public_demo_preview",
    "parse_and_validate_upload",
    "stage_and_promote_import",
    "write_import_template_file",
]
