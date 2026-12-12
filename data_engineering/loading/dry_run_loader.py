"""Loader dry-run local com idempotência por sqlite_sha256 (sem conexão remota)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from data_engineering.extraction.sqlite_extractor import RTC_REFERENCE_TABLES
from data_engineering.transformation.reference_transformer import (
    TABLE_PRIMARY_KEYS,
    TransformedDataset,
)


@dataclass
class DryRunReferenceRegistry:
    """Simula localmente rtc_reference.reference_releases e reference_sync_logs."""

    releases: dict[str, dict[str, Any]] = field(default_factory=dict)
    sync_logs: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True)
class DryRunReport:
    """Relatório estruturado da simulação local de carga ETL."""

    execution_mode: str
    outcome: str  # 'success' | 'noop_idempotent'
    source_tag: str
    source_commit_sha: str
    sqlite_sha256: str
    flyway_max_version: str
    total_tables: int
    total_rows: int
    planned_upserts: int
    load_order: tuple[str, ...]
    table_counts: dict[str, int]
    validation_summary: dict[str, Any]
    release_record: dict[str, Any]
    sync_log_record: dict[str, Any]


def run_dry_run_load(
    transformed: TransformedDataset,
    registry: DryRunReferenceRegistry | None = None,
) -> DryRunReport:
    """Executa simulação local idempotente de carga em rtc_reference (sem rede/Supabase)."""
    reg = registry if registry is not None else DryRunReferenceRegistry()
    now = datetime.now(timezone.utc).isoformat()
    meta = transformed.metadata
    load_order = tuple(t.lower() for t in RTC_REFERENCE_TABLES)
    total_rows = sum(transformed.row_counts.values())

    existing = reg.releases.get(meta.sqlite_sha256)
    if existing is not None and existing.get("status") == "active":
        sync_log = {
            "execution_mode": "dry_run",
            "source_tag": meta.source_tag,
            "source_commit_sha": meta.source_commit_sha,
            "sqlite_sha256": meta.sqlite_sha256,
            "started_at": now,
            "finished_at": now,
            "outcome": "noop_idempotent",
            "table_counts": dict(transformed.row_counts),
            "validation_summary": dict(transformed.validation_summary),
            "error_message": None,
        }
        reg.sync_logs.append(sync_log)
        return DryRunReport(
            execution_mode="dry_run",
            outcome="noop_idempotent",
            source_tag=meta.source_tag,
            source_commit_sha=meta.source_commit_sha,
            sqlite_sha256=meta.sqlite_sha256,
            flyway_max_version=meta.flyway_max_version,
            total_tables=len(load_order),
            total_rows=total_rows,
            planned_upserts=0,
            load_order=load_order,
            table_counts=dict(transformed.row_counts),
            validation_summary=dict(transformed.validation_summary),
            release_record=dict(existing),
            sync_log_record=sync_log,
        )

    # Marca releases anteriores como superseded no registro simulado
    for rel in reg.releases.values():
        rel["is_active"] = False
        if rel["status"] == "active":
            rel["status"] = "superseded"

    # Valida que toda tabela no plano possui PK configurada para UPSERT idempotente
    for tbl in load_order:
        if tbl not in TABLE_PRIMARY_KEYS:
            raise ValueError(f"Tabela sem PK mapeada para UPSERT: {tbl}")

    release_record = {
        "source_repo": meta.source_repo,
        "source_tag": meta.source_tag,
        "source_commit_sha": meta.source_commit_sha,
        "sqlite_sha256": meta.sqlite_sha256,
        "sqlite_size_bytes": meta.sqlite_size_bytes,
        "flyway_max_version": meta.flyway_max_version,
        "total_tables": len(load_order),
        "total_rows": total_rows,
        "row_counts": dict(transformed.row_counts),
        "status": "active",
        "is_active": True,
        "loaded_at": now,
    }
    reg.releases[meta.sqlite_sha256] = release_record

    sync_log = {
        "execution_mode": "dry_run",
        "source_tag": meta.source_tag,
        "source_commit_sha": meta.source_commit_sha,
        "sqlite_sha256": meta.sqlite_sha256,
        "started_at": now,
        "finished_at": now,
        "outcome": "success",
        "table_counts": dict(transformed.row_counts),
        "validation_summary": dict(transformed.validation_summary),
        "error_message": None,
    }
    reg.sync_logs.append(sync_log)

    return DryRunReport(
        execution_mode="dry_run",
        outcome="success",
        source_tag=meta.source_tag,
        source_commit_sha=meta.source_commit_sha,
        sqlite_sha256=meta.sqlite_sha256,
        flyway_max_version=meta.flyway_max_version,
        total_tables=len(load_order),
        total_rows=total_rows,
        planned_upserts=total_rows,
        load_order=load_order,
        table_counts=dict(transformed.row_counts),
        validation_summary=dict(transformed.validation_summary),
        release_record=dict(release_record),
        sync_log_record=sync_log,
    )
