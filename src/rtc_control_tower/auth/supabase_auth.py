"""Cliente Supabase Auth (GoTrue) e PostgREST (rtc_app) para o piloto empresarial — Etapa 12.

Regras de segurança:
- Nunca utiliza service_role; todas as consultas usam anon_key + JWT do usuário (RLS ativo).
- Sem método de signup público (provisionamento exclusivo por convite do administrador).
- Rejeita sessões anônimas e usuários sem vínculo ativo em rtc_app.organization_members.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any

import requests

from rtc_control_tower.auth.models import (
    AuthSession,
    QuotaDecision,
    QuotaStatus,
    TenantMembership,
)


class SupabaseAuthError(RuntimeError):
    """Erro controlado de autenticação ou autorização no Supabase."""


class SupabaseAuthClient:
    """Cliente autenticado para login, logout, tenants e cota diária do piloto."""

    def __init__(
        self,
        supabase_url: str,
        supabase_anon_key: str,
        *,
        timeout_seconds: float = 10.0,
        trust_env: bool = False,
    ) -> None:
        url = (supabase_url or "").strip().rstrip("/")
        key = (supabase_anon_key or "").strip()
        if not url or not key:
            raise ValueError("SUPABASE_URL e SUPABASE_ANON_KEY são obrigatórios.")
        self._url = url
        self._anon_key = key
        self._timeout = timeout_seconds
        self._http = requests.Session()
        self._http.trust_env = trust_env

    def _rest_headers(self, access_token: str, *, schema: str = "rtc_app") -> dict[str, str]:
        return {
            "apikey": self._anon_key,
            "Authorization": f"Bearer {access_token}",
            "Accept-Profile": schema,
            "Content-Profile": schema,
            "Content-Type": "application/json",
            "Prefer": "return=representation",
        }

    def _fetch_active_memberships(self, access_token: str, user_id: str) -> tuple[TenantMembership, ...]:
        """Carrega organizações ativas do usuário sob RLS (PostgREST rtc_app)."""
        resp = self._http.get(
            f"{self._url}/rest/v1/organization_members",
            headers=self._rest_headers(access_token),
            params={
                "select": "tenant_id,role,is_active,organizations(legal_name,trade_name,tax_regime,is_active)",
                "user_id": f"eq.{user_id}",
                "is_active": "eq.true",
            },
            timeout=self._timeout,
        )
        if resp.status_code != 200:
            raise SupabaseAuthError(
                f"Falha ao consultar associações de empresa do usuário (HTTP {resp.status_code})."
            )

        memberships: list[TenantMembership] = []
        for row in resp.json():
            org = row.get("organizations") or {}
            if not org or not org.get("is_active", False):
                continue
            memberships.append(
                TenantMembership(
                    tenant_id=str(row["tenant_id"]),
                    legal_name=str(org.get("legal_name") or "Organização"),
                    trade_name=org.get("trade_name"),
                    tax_regime=str(org.get("tax_regime") or "regime_regular"),
                    role=str(row["role"]),
                    is_active=bool(row["is_active"]),
                )
            )
        return tuple(memberships)

    def sign_in_with_password(self, email: str, password: str) -> AuthSession:
        """Autentica usuário convidado via Supabase Auth e valida vínculo ativo no RTC."""
        clean_email = (email or "").strip().lower()
        if not clean_email or not password:
            raise SupabaseAuthError("Informe e-mail e senha para entrar no piloto empresarial.")

        try:
            resp = self._http.post(
                f"{self._url}/auth/v1/token?grant_type=password",
                headers={
                    "apikey": self._anon_key,
                    "Content-Type": "application/json",
                },
                json={"email": clean_email, "password": password},
                timeout=self._timeout,
            )
        except requests.RequestException as exc:
            raise SupabaseAuthError("Serviço de autenticação indisponível no momento.") from exc

        if resp.status_code != 200:
            raise SupabaseAuthError("Credenciais inválidas ou usuário não autorizado.")

        payload = resp.json()
        user = payload.get("user") or {}
        if user.get("is_anonymous") is True:
            raise SupabaseAuthError("Sessões anônimas não são permitidas no piloto empresarial.")

        user_id = str(user.get("id") or "")
        access_token = str(payload.get("access_token") or "")
        refresh_token = payload.get("refresh_token")
        expires_in = int(payload.get("expires_in") or 3600)
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)

        if not user_id or not access_token:
            raise SupabaseAuthError("Resposta de autenticação incompleta.")

        memberships = self._fetch_active_memberships(access_token, user_id)
        if not memberships:
            self.sign_out(access_token)
            raise SupabaseAuthError(
                "Usuário autenticado sem associação ativa a nenhuma empresa autorizada no RTC Control Tower."
            )

        return AuthSession(
            user_id=user_id,
            email=str(user.get("email") or clean_email),
            access_token=access_token,
            refresh_token=str(refresh_token) if refresh_token else None,
            expires_at_utc=expires_at,
            memberships=memberships,
            active_tenant_id=memberships[0].tenant_id,
        )

    def sign_out(self, access_token: str) -> None:
        """Encerra a sessão no Supabase Auth (silencioso em erro de rede)."""
        if not access_token:
            return
        try:
            self._http.post(
                f"{self._url}/auth/v1/logout",
                headers={
                    "apikey": self._anon_key,
                    "Authorization": f"Bearer {access_token}",
                },
                timeout=self._timeout,
            )
        except requests.RequestException:
            pass

    def get_daily_quota_status(self, session: AuthSession) -> QuotaStatus:
        """Consulta a cota diária global do usuário autenticado (somente leitura via RLS)."""
        if session.is_expired:
            raise SupabaseAuthError("Sessão expirada. Faça login novamente.")

        resp = self._http.get(
            f"{self._url}/rest/v1/analysis_usage_daily",
            headers=self._rest_headers(session.access_token),
            params={
                "select": "usage_date,confirmed_count,daily_limit",
                "user_id": f"eq.{session.user_id}",
                "order": "usage_date.desc",
                "limit": "1",
            },
            timeout=self._timeout,
        )
        if resp.status_code != 200:
            raise SupabaseAuthError(
                f"Não foi possível consultar a cota diária (HTTP {resp.status_code})."
            )

        rows = resp.json()
        if not rows:
            return QuotaStatus(usage_date=None, confirmed_count=0, daily_limit=3)

        latest = rows[0]
        usage_dt = date.fromisoformat(str(latest["usage_date"]))
        today_local = datetime.now(timezone(timedelta(hours=-3))).date()
        if usage_dt != today_local:
            return QuotaStatus(usage_date=today_local, confirmed_count=0, daily_limit=int(latest["daily_limit"]))

        return QuotaStatus(
            usage_date=usage_dt,
            confirmed_count=int(latest["confirmed_count"]),
            daily_limit=int(latest["daily_limit"]),
        )

    def consume_daily_quota(
        self,
        session: AuthSession,
        *,
        tenant_id: str,
        idempotency_key: str,
        analysis_run_id: str,
    ) -> QuotaDecision:
        """Executa a RPC atômica rtc_app.consume_pilot_daily_quota sob o JWT do usuário."""
        if session.is_expired:
            raise SupabaseAuthError("Sessão expirada. Faça login novamente.")

        resp = self._http.post(
            f"{self._url}/rest/v1/rpc/consume_pilot_daily_quota",
            headers=self._rest_headers(session.access_token),
            json={
                "p_tenant_id": tenant_id,
                "p_idempotency_key": idempotency_key,
                "p_analysis_run_id": analysis_run_id,
            },
            timeout=self._timeout,
        )
        if resp.status_code != 200:
            raise SupabaseAuthError(
                f"Falha ao validar/consumir cota diária (HTTP {resp.status_code})."
            )

        data = resp.json()
        row = data[0] if isinstance(data, list) else data
        return QuotaDecision(
            allowed=bool(row["allowed"]),
            decision=str(row["decision"]),
            usage_date=date.fromisoformat(str(row["usage_date"])),
            confirmed_count=int(row["confirmed_count"]),
            daily_limit=int(row["daily_limit"]),
        )

    def list_tenant_members(self, session: AuthSession, *, tenant_id: str) -> list[dict[str, Any]]:
        """Lista membros da organização ativa (respeitando RLS do tenant)."""
        if session.is_expired:
            raise SupabaseAuthError("Sessão expirada. Faça login novamente.")

        resp = self._http.get(
            f"{self._url}/rest/v1/organization_members",
            headers=self._rest_headers(session.access_token),
            params={
                "select": "id,tenant_id,user_id,role,is_active,created_at",
                "tenant_id": f"eq.{tenant_id}",
                "order": "created_at.asc",
            },
            timeout=self._timeout,
        )
        if resp.status_code != 200:
            raise SupabaseAuthError(
                f"Falha ao listar membros da organização (HTTP {resp.status_code})."
            )
        return list(resp.json())
