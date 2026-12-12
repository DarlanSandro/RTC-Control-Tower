"""Carregador controlado do dataset sintético da demonstração pública (até 30 produtos)."""

from __future__ import annotations

from pathlib import Path

from rtc_control_tower.ingestion.models import ImportPreviewResult
from rtc_control_tower.ingestion.parser import parse_and_validate_upload

PUBLIC_DEMO_MAX_PRODUCTS = 30
DEFAULT_DEMO_CSV_PATH = (
    Path(__file__).resolve().parents[3] / "demo_data" / "synthetic_products.csv"
)


def load_public_demo_preview(
    csv_path: str | Path | None = None,
    *,
    max_products: int = PUBLIC_DEMO_MAX_PRODUCTS,
) -> ImportPreviewResult:
    """Lê e valida o conjunto fixo sintético da demonstração pública (limite 30 produtos)."""
    target = Path(csv_path) if csv_path else DEFAULT_DEMO_CSV_PATH
    if not target.exists():
        raise FileNotFoundError(f"Dataset sintético de demonstração não encontrado: {target}")
    raw_bytes = target.read_bytes()
    return parse_and_validate_upload(
        target.name,
        raw_bytes,
        max_products=max_products,
    )
