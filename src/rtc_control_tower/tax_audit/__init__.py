"""Camada de auditoria tributária integrada — foco exclusivo em Reforma Tributária (IBS/CBS/IS)."""

from rtc_control_tower.tax_audit.audit_service import persist_audit_batch, run_batch_audit
from rtc_control_tower.tax_audit.group_b_comparator import compare_group_b
from rtc_control_tower.tax_audit.models import (
    AuditBatchResult,
    AuditedProductRecord,
    ConditionalQuestion,
    ConferenceSummary,
    FileInconsistency,
    GroupBDivergence,
)

__all__ = [
    "AuditBatchResult",
    "AuditedProductRecord",
    "ConditionalQuestion",
    "ConferenceSummary",
    "FileInconsistency",
    "GroupBDivergence",
    "compare_group_b",
    "persist_audit_batch",
    "run_batch_audit",
]
