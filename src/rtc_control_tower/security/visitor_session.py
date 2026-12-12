"""Sessão temporária de visitante assinada por HMAC-SHA256 no backend (Alternativa B)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class VisitorSessionToken:
    """Payload verificado de uma sessão temporária de visitante."""

    session_id: str
    visitor_key_hash: str
    issued_at: int
    expires_at: int


def derive_visitor_key_hash(session_id: str, pepper: str) -> str:
    """Deriva hash SHA-256 estável para controle de cota sem armazenar identificadores brutos."""
    return hashlib.sha256(f"{pepper}:{session_id}".encode("utf-8")).hexdigest()


def issue_visitor_session_token(
    signing_secret: str,
    *,
    ttl_seconds: int = 86400,
    now_ts: int | None = None,
) -> tuple[str, VisitorSessionToken]:
    """Emite token assinado (HMAC-SHA256) com expiração para visitante sem cadastro."""
    if not signing_secret or len(signing_secret) < 16:
        raise ValueError("signing_secret deve ter pelo menos 16 caracteres.")
    issued = int(time.time()) if now_ts is None else now_ts
    expires = issued + ttl_seconds
    session_id = secrets.token_urlsafe(24)
    visitor_key_hash = derive_visitor_key_hash(session_id, signing_secret)

    payload = {
        "sid": session_id,
        "vkh": visitor_key_hash,
        "iat": issued,
        "exp": expires,
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(signing_secret.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
    token = f"{b64}.{sig}"
    return token, VisitorSessionToken(
        session_id=session_id,
        visitor_key_hash=visitor_key_hash,
        issued_at=issued,
        expires_at=expires,
    )


def verify_visitor_session_token(
    token: str,
    signing_secret: str,
    *,
    now_ts: int | None = None,
) -> VisitorSessionToken:
    """Valida assinatura HMAC e expiração de um token de sessão visitante."""
    if not token or "." not in token:
        raise ValueError("Token de sessão malformado.")
    b64, sig = token.rsplit(".", 1)
    expected = hmac.new(signing_secret.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        raise ValueError("Assinatura do token de sessão inválida.")

    padded = b64 + "=" * (-len(b64) % 4)
    payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
    now = int(time.time()) if now_ts is None else now_ts
    if int(payload["exp"]) <= now:
        raise ValueError("Token de sessão expirado.")

    return VisitorSessionToken(
        session_id=str(payload["sid"]),
        visitor_key_hash=str(payload["vkh"]),
        issued_at=int(payload["iat"]),
        expires_at=int(payload["exp"]),
    )
