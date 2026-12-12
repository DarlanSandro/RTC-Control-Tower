"""Modelos de autenticação, associação usuário-empresa e cota do piloto (Etapa 12)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone


@dataclass(frozen=True)
class TenantMembership:
    """Associação ativa de um usuário autenticado a uma organização (tenant)."""

    tenant_id: str
    legal_name: str
    trade_name: str | None
    tax_regime: str
    role: str  # 'admin' | 'analyst' | 'viewer'
    is_active: bool

    @property
    def display_name(self) -> str:
        return self.trade_name or self.legal_name

    @property
    def can_write_operational(self) -> bool:
        return self.is_active and self.role in ("admin", "analyst")

    @property
    def is_admin(self) -> bool:
        return self.is_active and self.role == "admin"


@dataclass(frozen=True)
class AuthSession:
    """Sessão autenticada do piloto empresarial (sem exposição de segredos)."""

    user_id: str
    email: str
    access_token: str
    refresh_token: str | None
    expires_at_utc: datetime
    memberships: tuple[TenantMembership, ...]
    active_tenant_id: str | None = None

    @property
    def is_expired(self) -> bool:
        return datetime.now(timezone.utc) >= self.expires_at_utc

    def get_active_membership(self) -> TenantMembership | None:
        if not self.memberships:
            return None
        target_id = self.active_tenant_id or self.memberships[0].tenant_id
        for m in self.memberships:
            if m.tenant_id == target_id:
                return m
        return self.memberships[0]


@dataclass(frozen=True)
class QuotaStatus:
    """Situação da cota diária global (3 análises/usuário/dia em America/Bahia)."""

    usage_date: date | None
    confirmed_count: int
    daily_limit: int = 3

    @property
    def remaining(self) -> int:
        return max(0, self.daily_limit - self.confirmed_count)


@dataclass(frozen=True)
class QuotaDecision:
    """Retorno da função atômica rtc_app.consume_pilot_daily_quota."""

    allowed: bool
    decision: str
    usage_date: date
    confirmed_count: int
    daily_limit: int

    @property
    def remaining(self) -> int:
        return max(0, self.daily_limit - self.confirmed_count)
