"""Transformação e validação tipada SQLite -> PostgreSQL (rtc_reference)."""

from data_engineering.transformation.reference_transformer import (
    TABLE_PRIMARY_KEYS,
    TABLE_FOREIGN_KEYS,
    TransformedDataset,
    transform_dataset,
)

__all__ = [
    "TABLE_PRIMARY_KEYS",
    "TABLE_FOREIGN_KEYS",
    "TransformedDataset",
    "transform_dataset",
]
