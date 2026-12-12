"""Validação e reconciliação canônica entre SQLite oficial e PostgreSQL (rtc_reference)."""

from data_engineering.validation.canonical_reconciler import (
    CanonicalReconciliationReport,
    FieldDivergence,
    ResolvedRelease,
    TableReconciliationResult,
    canonicalize_value,
    compute_record_hash,
    reconcile_sqlite_and_postgres,
    resolve_official_release,
)

__all__ = [
    "CanonicalReconciliationReport",
    "FieldDivergence",
    "ResolvedRelease",
    "TableReconciliationResult",
    "canonicalize_value",
    "compute_record_hash",
    "reconcile_sqlite_and_postgres",
    "resolve_official_release",
]
