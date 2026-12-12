"""Testes integrados da Etapa 12 — Supabase Auth por convite, tenant, papéis e cota via cliente Auth."""

from __future__ import annotations

import uuid

import psycopg
import pytest
import requests

from rtc_control_tower.auth import SupabaseAuthClient, SupabaseAuthError

LOCAL_API_URL = "http://127.0.0.1:54321"
LOCAL_DB_URL = "postgresql://postgres:postgres@127.0.0.1:54322/postgres"
LOCAL_ANON_KEY = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
    "eyJpc3MiOiJzdXBhYmFzZS1kZW1vIiwicm9sZSI6ImFub24iLCJleHAiOjE5ODM4MTI5OTZ9."
    "CRXP1A7WOeoJeXxjNni43kdQwgnWNReilDMblYTn_I0"
)
LOCAL_SERVICE_ROLE_KEY = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
    "eyJpc3MiOiJzdXBhYmFzZS1kZW1vIiwicm9sZSI6InNlcnZpY2Vfcm9sZSIsImV4cCI6MTk4MzgxMjk5Nn0."
    "EGIM96RAZx35lJzdJsyH-qQwv8Hdp7fsn3W0YpN81IU"
)
_HTTP = requests.Session()
_HTTP.trust_env = False


def _supabase_local_available() -> bool:
    try:
        r = _HTTP.get(
            f"{LOCAL_API_URL}/auth/v1/health",
            headers={"apikey": LOCAL_ANON_KEY},
            timeout=2.0,
        )
        return r.status_code == 200
    except requests.RequestException:
        return False


pytestmark = pytest.mark.skipif(
    not _supabase_local_available(),
    reason="Supabase local (127.0.0.1:54321) não está ativo.",
)


def _provision_invited_user(email: str, password: str) -> str:
    """Provisiona usuário via admin API do GoTrue local (fluxo por convite)."""
    r = _HTTP.post(
        f"{LOCAL_API_URL}/auth/v1/admin/users",
        headers={
            "apikey": LOCAL_SERVICE_ROLE_KEY,
            "Authorization": f"Bearer {LOCAL_SERVICE_ROLE_KEY}",
            "Content-Type": "application/json",
        },
        json={"email": email, "password": password, "email_confirm": True},
        timeout=5.0,
    )
    assert r.status_code in (200, 201), r.text
    return str(r.json()["id"])


def test_supabase_auth_client_login_memberships_isolation_and_quota() -> None:
    """Valida login válido, rejeição de credencial/sem vínculo/inativo, isolamento entre tenants e cota diária."""
    suffix = uuid.uuid4().hex[:8]
    pwd = "SenhaPiloto12!"
    email_analyst = f"e12_analyst_{suffix}@example.test"
    email_viewer = f"e12_viewer_{suffix}@example.test"
    email_orphan = f"e12_orphan_{suffix}@example.test"
    email_disabled = f"e12_disabled_{suffix}@example.test"

    uid_analyst = _provision_invited_user(email_analyst, pwd)
    uid_viewer = _provision_invited_user(email_viewer, pwd)
    _provision_invited_user(email_orphan, pwd)
    uid_disabled = _provision_invited_user(email_disabled, pwd)

    org_a = str(uuid.uuid4())
    org_b = str(uuid.uuid4())

    with psycopg.connect(LOCAL_DB_URL, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO rtc_app.organizations (id, legal_name, trade_name, tax_regime)
                VALUES (%s, 'Varejo Alpha Ltda', 'Alpha Varejo', 'regime_regular'),
                       (%s, 'Varejo Beta Ltda', 'Beta Varejo', 'regime_regular')
                """,
                (org_a, org_b),
            )
            cur.execute(
                """
                INSERT INTO rtc_app.organization_members (tenant_id, user_id, role, is_active)
                VALUES (%s, %s, 'analyst', TRUE),
                       (%s, %s, 'viewer', TRUE),
                       (%s, %s, 'analyst', FALSE)
                """,
                (org_a, uid_analyst, org_a, uid_viewer, org_a, uid_disabled),
            )

    client = SupabaseAuthClient(LOCAL_API_URL, LOCAL_ANON_KEY, trust_env=False)

    # 1. Senha incorreta -> SupabaseAuthError
    with pytest.raises(SupabaseAuthError):
        client.sign_in_with_password(email_analyst, "SenhaErrada!")

    # 2. Usuário autenticado sem vínculo RTC -> rejeitado
    with pytest.raises(SupabaseAuthError, match="sem associação ativa"):
        client.sign_in_with_password(email_orphan, pwd)

    # 3. Usuário desativado (is_active = FALSE) -> rejeitado
    with pytest.raises(SupabaseAuthError, match="sem associação ativa"):
        client.sign_in_with_password(email_disabled, pwd)

    # 4. Login válido do analyst + verificação de membership e cota inicial (3 restantes)
    session = client.sign_in_with_password(email_analyst, pwd)
    assert session.user_id == uid_analyst
    assert session.is_expired is False
    active_m = session.get_active_membership()
    assert active_m is not None
    assert active_m.tenant_id == org_a
    assert active_m.display_name == "Alpha Varejo"
    assert active_m.can_write_operational is True
    assert active_m.is_admin is False

    # Isolamento: listar membros de org_b retorna lista vazia sob RLS
    assert client.list_tenant_members(session, tenant_id=org_b) == []
    assert len(client.list_tenant_members(session, tenant_id=org_a)) >= 2

    q_status = client.get_daily_quota_status(session)
    assert q_status.confirmed_count == 0
    assert q_status.daily_limit == 3
    assert q_status.remaining == 3

    # 5. Consumo atômico de cota via cliente (cria 1 analysis_run e consome 1 cota)
    run_id = str(uuid.uuid4())
    idem_key = f"e12-q-{suffix}"
    with psycopg.connect(LOCAL_DB_URL, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO rtc_app.analysis_runs (id, tenant_id, triggered_by, idempotency_key, reference_date, status)
                VALUES (%s, %s, %s, %s, '2026-06-01', 'queued')
                """,
                (run_id, org_a, uid_analyst, idem_key),
            )

    decision = client.consume_daily_quota(
        session, tenant_id=org_a, idempotency_key=idem_key, analysis_run_id=run_id
    )
    assert decision.allowed is True
    assert decision.decision == "allowed"
    assert decision.confirmed_count == 1
    assert decision.remaining == 2

    q_after = client.get_daily_quota_status(session)
    assert q_after.confirmed_count == 1
    assert q_after.remaining == 2

    # 6. Viewer faz login mas é bloqueado ao tentar consumir cota
    viewer_session = client.sign_in_with_password(email_viewer, pwd)
    assert viewer_session.get_active_membership().can_write_operational is False
    with pytest.raises(SupabaseAuthError):
        client.consume_daily_quota(
            viewer_session,
            tenant_id=org_a,
            idempotency_key=f"view-{suffix}",
            analysis_run_id=run_id,
        )

    # 7. Logout seguro
    client.sign_out(session.access_token)
    client.sign_out(viewer_session.access_token)
