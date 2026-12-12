"""Módulos de segurança do RTC Control Tower (Turnstile, sessão visitante, XLSX e Formula Injection)."""

from rtc_control_tower.security.formula_guard import (
    is_formula_injection_risk,
    sanitize_excel_cell,
)
from rtc_control_tower.security.turnstile import (
    TURNSTILE_TEST_SECRET_ALWAYS_FAILS,
    TURNSTILE_TEST_SECRET_ALWAYS_PASSES,
    TURNSTILE_TEST_SECRET_TOKEN_SPENT,
    TurnstileResult,
    verify_turnstile_token,
)
from rtc_control_tower.security.visitor_session import (
    VisitorSessionToken,
    derive_visitor_key_hash,
    issue_visitor_session_token,
    verify_visitor_session_token,
)
from rtc_control_tower.security.xlsx_guard import (
    XlsxSecurityError,
    XlsxValidationReport,
    validate_xlsx_bytes,
)

__all__ = [
    "TURNSTILE_TEST_SECRET_ALWAYS_FAILS",
    "TURNSTILE_TEST_SECRET_ALWAYS_PASSES",
    "TURNSTILE_TEST_SECRET_TOKEN_SPENT",
    "TurnstileResult",
    "VisitorSessionToken",
    "XlsxSecurityError",
    "XlsxValidationReport",
    "derive_visitor_key_hash",
    "is_formula_injection_risk",
    "issue_visitor_session_token",
    "sanitize_excel_cell",
    "validate_xlsx_bytes",
    "verify_turnstile_token",
    "verify_visitor_session_token",
]
