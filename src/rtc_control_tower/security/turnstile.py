"""Validação backend do Cloudflare Turnstile (nunca confiar apenas no navegador)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import requests

TURNSTILE_SITEVERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"

# Chaves secretas oficiais de teste documentadas pela Cloudflare (uso exclusivo em testes locais)
TURNSTILE_TEST_SECRET_ALWAYS_PASSES = "1x0000000000000000000000000000000AA"
TURNSTILE_TEST_SECRET_ALWAYS_FAILS = "2x0000000000000000000000000000000AA"
TURNSTILE_TEST_SECRET_TOKEN_SPENT = "3x0000000000000000000000000000000AA"


@dataclass(frozen=True)
class TurnstileResult:
    """Resultado estruturado da verificação backend do Turnstile."""

    success: bool
    status: str  # 'verified' | 'rejected' | 'expired_or_reused' | 'communication_error' | 'missing_token'
    error_codes: tuple[str, ...]
    hostname: str | None = None
    challenge_ts: str | None = None


def verify_turnstile_token(
    token: str | None,
    secret_key: str,
    *,
    remote_ip: str | None = None,
    timeout_seconds: float = 5.0,
    verify_url: str = TURNSTILE_SITEVERIFY_URL,
) -> TurnstileResult:
    """Valida token Turnstile no backend via API siteverify oficial da Cloudflare."""
    if not token or not token.strip():
        return TurnstileResult(
            success=False,
            status="missing_token",
            error_codes=("missing-input-response",),
        )

    payload: dict[str, Any] = {
        "secret": secret_key,
        "response": token.strip(),
    }
    if remote_ip:
        payload["remoteip"] = remote_ip

    try:
        resp = requests.post(verify_url, data=payload, timeout=timeout_seconds)
        resp.raise_for_status()
        body = resp.json()
    except (requests.RequestException, ValueError):
        return TurnstileResult(
            success=False,
            status="communication_error",
            error_codes=("siteverify-communication-error",),
        )

    ok = bool(body.get("success", False))
    codes = tuple(str(c) for c in body.get("error-codes", []))
    if ok:
        return TurnstileResult(
            success=True,
            status="verified",
            error_codes=codes,
            hostname=body.get("hostname"),
            challenge_ts=body.get("challenge_ts"),
        )

    if "timeout-or-duplicate" in codes:
        status = "expired_or_reused"
    else:
        status = "rejected"

    return TurnstileResult(
        success=False,
        status=status,
        error_codes=codes,
        hostname=body.get("hostname"),
        challenge_ts=body.get("challenge_ts"),
    )
