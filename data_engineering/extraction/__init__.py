"""Extração somente leitura do SQLite oficial da Receita Federal."""

from data_engineering.extraction.sqlite_extractor import (
    RTC_REFERENCE_TABLES,
    ExtractedDataset,
    SourceMetadata,
    extract_from_sqlite,
)

__all__ = [
    "RTC_REFERENCE_TABLES",
    "ExtractedDataset",
    "SourceMetadata",
    "extract_from_sqlite",
]
