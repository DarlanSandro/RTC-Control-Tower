"""Testes integrados da Etapa 6.1 — Endurecimento Enxuto do Modelo Operacional (rtc_app).

Valida contra o Supabase local (GoTrue + PostgREST + PostgreSQL 127.0.0.1):
1. Segregação RLS/Grants por papel: viewer (somente SELECT), analyst (operacional sem DELETE/gestão), admin (próprio tenant).
2. Imutabilidade (append-only) de approvals e evidences; bloqueio de escrita direta em audit_events e analysis_usage_daily.
3. Suporte a file_ext ('xlsx', 'csv'), rejeição de extensões inválidas e UNIQUE(import_id, row_number).
4. Normalização em products (unidade_medida_normalizada, is_active, finalidade canônica/legada/inválida) e product_snapshot JSONB.
5. Cota empresarial GLOBAL (3/usuário/dia em America/Bahia): usuário em 2 tenants, 10 chamadas concorrentes entre 2 tenants,
   idempotência estrita (rejeição de reuso cross-tenant/cross-run), obrigatoriedade de analysis_run_id e isolamento entre usuários.
6. Conferência de catálogo: ausência de policies permissivas antigas (roles=['public']) nas 16 tabelas operacionais.
"""

from __future__ import annotations

import uuid
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest
import requests

LOCAL_API_URL = "http://127.0.0.1:54321"
LOCAL_DB_URL = "postgresql://postgres:postgres@127.0.0.1:54322/postgres"
_HTTP = requests.Session()
_HTTP.trust_env = False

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


def _create_user_and_jwt(prefix: str) -> tuple[str, str]:
    suffix = uuid.uuid4().hex[:8]
    email = f"{prefix}_{suffix}@example.test"
    pwd = "SenhaForte61!"
    r_adm = _HTTP.post(
        f"{LOCAL_API_URL}/auth/v1/admin/users",
        headers={
            "apikey": LOCAL_SERVICE_ROLE_KEY,
            "Authorization": f"Bearer {LOCAL_SERVICE_ROLE_KEY}",
            "Content-Type": "application/json",
        },
        json={"email": email, "password": pwd, "email_confirm": True},
        timeout=5.0,
    )
    assert r_adm.status_code in (200, 201), r_adm.text
    uid = r_adm.json()["id"]

    r_tok = _HTTP.post(
        f"{LOCAL_API_URL}/auth/v1/token?grant_type=password",
        headers={"apikey": LOCAL_ANON_KEY, "Content-Type": "application/json"},
        json={"email": email, "password": pwd},
        timeout=5.0,
    )
    assert r_tok.status_code == 200, r_tok.text
    return uid, r_tok.json()["access_token"]


def _headers(jwt: str) -> dict[str, str]:
    return {
        "apikey": LOCAL_ANON_KEY,
        "Authorization": f"Bearer {jwt}",
        "Accept-Profile": "rtc_app",
        "Content-Profile": "rtc_app",
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }


@pytest.fixture(scope="module")
def tenant_setup():
    """Provisiona duas organizações (Org A e Org B) e usuários admin, analyst, viewer e multi-tenant."""
    uid_admin_a, jwt_admin_a = _create_user_and_jwt("admin_a")
    uid_analyst_a, jwt_analyst_a = _create_user_and_jwt("analyst_a")
    uid_viewer_a, jwt_viewer_a = _create_user_and_jwt("viewer_a")
    uid_multi, jwt_multi = _create_user_and_jwt("multi_ab")
    uid_admin_b, jwt_admin_b = _create_user_and_jwt("admin_b")

    org_a = str(uuid.uuid4())
    org_b = str(uuid.uuid4())
    prod_a = str(uuid.uuid4())

    with psycopg.connect(LOCAL_DB_URL, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO rtc_app.organizations (id, legal_name, tax_regime)
                VALUES (%s, 'Empresa A 6.1', 'regime_regular'),
                       (%s, 'Empresa B 6.1', 'regime_regular')
                """,
                (org_a, org_b),
            )
            cur.execute(
                """
                INSERT INTO rtc_app.organization_members (tenant_id, user_id, role, is_active)
                VALUES (%s, %s, 'admin', TRUE),
                       (%s, %s, 'analyst', TRUE),
                       (%s, %s, 'viewer', TRUE),
                       (%s, %s, 'analyst', TRUE),
                       (%s, %s, 'analyst', TRUE),
                       (%s, %s, 'admin', TRUE)
                """,
                (
                    org_a, uid_admin_a,
                    org_a, uid_analyst_a,
                    org_a, uid_viewer_a,
                    org_a, uid_multi,
                    org_b, uid_multi,
                    org_b, uid_admin_b,
                ),
            )
            cur.execute(
                """
                INSERT INTO rtc_app.products (
                    id, tenant_id, cod_produto_original, descricao_original,
                    ncm_original, ncm_normalizado, unidade_medida_original,
                    unidade_medida_normalizada, finalidade_produto
                ) VALUES (
                    %s, %s, '0001', 'ARROZ TIPO 1 5KG',
                    '1006.30.21', '10063021', 'kg', 'KG', 'ALIMENTACAO_HUMANA'
                )
                """,
                (prod_a, org_a),
            )

    return {
        "org_a": org_a,
        "org_b": org_b,
        "prod_a": prod_a,
        "uid_admin_a": uid_admin_a,
        "jwt_admin_a": jwt_admin_a,
        "uid_analyst_a": uid_analyst_a,
        "jwt_analyst_a": jwt_analyst_a,
        "uid_viewer_a": uid_viewer_a,
        "jwt_viewer_a": jwt_viewer_a,
        "uid_multi": uid_multi,
        "jwt_multi": jwt_multi,
        "uid_admin_b": uid_admin_b,
        "jwt_admin_b": jwt_admin_b,
    }


def test_1_viewer_is_strictly_read_only(tenant_setup) -> None:
    """Viewer lê dados do próprio tenant mas é bloqueado em qualquer INSERT/UPDATE/DELETE e cota."""
    org_a = tenant_setup["org_a"]
    prod_a = tenant_setup["prod_a"]
    h = _headers(tenant_setup["jwt_viewer_a"])

    # SELECT permitido
    r_sel = _HTTP.get(f"{LOCAL_API_URL}/rest/v1/products?id=eq.{prod_a}", headers=h, timeout=5.0)
    assert r_sel.status_code == 200 and len(r_sel.json()) == 1

    # INSERT bloqueado em products e imports
    r_ins_p = _HTTP.post(
        f"{LOCAL_API_URL}/rest/v1/products",
        headers=h,
        json={"tenant_id": org_a, "cod_produto_original": "VIEW-1", "descricao_original": "BLOQ"},
        timeout=5.0,
    )
    assert r_ins_p.status_code in (401, 403)

    r_ins_i = _HTTP.post(
        f"{LOCAL_API_URL}/rest/v1/imports",
        headers=h,
        json={
            "tenant_id": org_a,
            "uploaded_by": tenant_setup["uid_viewer_a"],
            "file_name": "v.csv",
            "file_ext": "csv",
            "file_size_bytes": 100,
            "file_sha256": "a" * 64,
            "status": "validating",
        },
        timeout=5.0,
    )
    assert r_ins_i.status_code in (401, 403)

    # UPDATE bloqueado em products (0 linhas afetadas ou 403)
    r_upd = _HTTP.patch(
        f"{LOCAL_API_URL}/rest/v1/products?id=eq.{prod_a}",
        headers=h,
        json={"descricao_original": "ALTERADO_VIEWER"},
        timeout=5.0,
    )
    assert r_upd.status_code in (200, 401, 403)
    if r_upd.status_code == 200:
        assert r_upd.json() == []

    # DELETE revogado em products
    r_del = _HTTP.delete(f"{LOCAL_API_URL}/rest/v1/products?id=eq.{prod_a}", headers=h, timeout=5.0)
    assert r_del.status_code in (401, 403)

    # RPC de cota bloqueada para viewer
    r_rpc = _HTTP.post(
        f"{LOCAL_API_URL}/rest/v1/rpc/consume_pilot_daily_quota",
        headers=h,
        json={
            "p_tenant_id": org_a,
            "p_idempotency_key": f"view-{uuid.uuid4().hex}",
            "p_analysis_run_id": str(uuid.uuid4()),
        },
        timeout=5.0,
    )
    assert r_rpc.status_code in (400, 401, 403)


def test_2_analyst_operational_only_no_admin_no_delete(tenant_setup) -> None:
    """Analyst executa operações de produto/análise, mas não gere organização/membros/estabelecimentos nem deleta."""
    org_a = tenant_setup["org_a"]
    prod_a = tenant_setup["prod_a"]
    h = _headers(tenant_setup["jwt_analyst_a"])

    # Pode criar e atualizar produto
    cod = f"ANL-{uuid.uuid4().hex[:6]}"
    r_ins = _HTTP.post(
        f"{LOCAL_API_URL}/rest/v1/products",
        headers=h,
        json={
            "tenant_id": org_a,
            "cod_produto_original": cod,
            "descricao_original": "ARROZ PET",
            "unidade_medida_original": "un",
            "unidade_medida_normalizada": "UN",
            "finalidade_produto": "alimentacao_animal",  # legado aceito
        },
        timeout=5.0,
    )
    assert r_ins.status_code == 201, r_ins.text
    created_id = r_ins.json()[0]["id"]

    # NÃO pode deletar produto (grant revogado)
    r_del = _HTTP.delete(f"{LOCAL_API_URL}/rest/v1/products?id=eq.{created_id}", headers=h, timeout=5.0)
    assert r_del.status_code in (401, 403)

    # NÃO pode alterar organizations
    r_org = _HTTP.patch(
        f"{LOCAL_API_URL}/rest/v1/organizations?id=eq.{org_a}",
        headers=h,
        json={"trade_name": "INVADIDO"},
        timeout=5.0,
    )
    assert r_org.status_code in (200, 401, 403)
    if r_org.status_code == 200:
        assert r_org.json() == []

    # NÃO pode criar estabelecimento
    r_est = _HTTP.post(
        f"{LOCAL_API_URL}/rest/v1/establishments",
        headers=h,
        json={"tenant_id": org_a, "establishment_type": "comercio"},
        timeout=5.0,
    )
    assert r_est.status_code in (401, 403)

    # NÃO pode gravar diretamente em audit_events ou analysis_usage_daily
    r_aud = _HTTP.post(
        f"{LOCAL_API_URL}/rest/v1/audit_events",
        headers=h,
        json={"tenant_id": org_a, "event_type": "fake"},
        timeout=5.0,
    )
    assert r_aud.status_code in (401, 403)

    r_use = _HTTP.post(
        f"{LOCAL_API_URL}/rest/v1/analysis_usage_daily",
        headers=h,
        json={"tenant_id": org_a, "user_id": tenant_setup["uid_analyst_a"], "usage_date": "2026-06-01"},
        timeout=5.0,
    )
    assert r_use.status_code in (401, 403)
    assert prod_a


def test_3_admin_manages_own_tenant_only_and_append_only_tables(tenant_setup) -> None:
    """Admin gerencia própria organização/estabelecimentos, é bloqueado em Org B, e approvals/evidences são append-only."""
    org_a = tenant_setup["org_a"]
    org_b = tenant_setup["org_b"]
    prod_a = tenant_setup["prod_a"]
    h_a = _headers(tenant_setup["jwt_admin_a"])

    # Admin A atualiza própria organização
    r_org = _HTTP.patch(
        f"{LOCAL_API_URL}/rest/v1/organizations?id=eq.{org_a}",
        headers=h_a,
        json={"trade_name": "Fantasia A Atualizada"},
        timeout=5.0,
    )
    assert r_org.status_code == 200 and len(r_org.json()) == 1

    # Admin A cria estabelecimento na Org A, mas é bloqueado na Org B
    r_est_a = _HTTP.post(
        f"{LOCAL_API_URL}/rest/v1/establishments",
        headers=h_a,
        json={"tenant_id": org_a, "establishment_type": "comercio"},
        timeout=5.0,
    )
    assert r_est_a.status_code == 201

    r_est_b = _HTTP.post(
        f"{LOCAL_API_URL}/rest/v1/establishments",
        headers=h_a,
        json={"tenant_id": org_b, "establishment_type": "comercio"},
        timeout=5.0,
    )
    assert r_est_b.status_code in (401, 403)

    # Admin A NÃO pode deletar organization_members (grant revogado)
    r_del_m = _HTTP.delete(
        f"{LOCAL_API_URL}/rest/v1/organization_members?tenant_id=eq.{org_a}",
        headers=h_a,
        timeout=5.0,
    )
    assert r_del_m.status_code in (401, 403)

    # Cria analysis_run + analysis_product com product_snapshot JSONB + approval + evidence
    r_run = _HTTP.post(
        f"{LOCAL_API_URL}/rest/v1/analysis_runs",
        headers=h_a,
        json={
            "tenant_id": org_a,
            "triggered_by": tenant_setup["uid_admin_a"],
            "idempotency_key": f"run-ao-{uuid.uuid4().hex[:8]}",
            "reference_date": "2026-06-01",
            "status": "queued",
        },
        timeout=5.0,
    )
    assert r_run.status_code == 201, r_run.text
    run_id = r_run.json()[0]["id"]

    r_ap = _HTTP.post(
        f"{LOCAL_API_URL}/rest/v1/analysis_products",
        headers=h_a,
        json={
            "tenant_id": org_a,
            "analysis_run_id": run_id,
            "product_id": prod_a,
            "tributo_analisado": "IBS_CBS",
            "jurisdicao": "FEDERAL",
            "status_analise": "PENDENTE",
            "product_snapshot": {"cod_produto_original": "0001", "ncm_normalizado": "10063021"},
        },
        timeout=5.0,
    )
    assert r_ap.status_code == 201, r_ap.text
    ap_id = r_ap.json()[0]["id"]
    assert r_ap.json()[0]["product_snapshot"]["ncm_normalizado"] == "10063021"

    r_app = _HTTP.post(
        f"{LOCAL_API_URL}/rest/v1/approvals",
        headers=h_a,
        json={
            "tenant_id": org_a,
            "analysis_product_id": ap_id,
            "reviewer_id": tenant_setup["uid_admin_a"],
            "decision": "approved",
            "notes": "Revisado",
        },
        timeout=5.0,
    )
    assert r_app.status_code == 201, r_app.text
    app_id = r_app.json()[0]["id"]

    r_ev = _HTTP.post(
        f"{LOCAL_API_URL}/rest/v1/evidences",
        headers=h_a,
        json={
            "tenant_id": org_a,
            "analysis_product_id": ap_id,
            "source_name": "RFB_1_7_3",
            "source_version": "1.7.3",
        },
        timeout=5.0,
    )
    assert r_ev.status_code == 201, r_ev.text
    ev_id = r_ev.json()[0]["id"]

    # approvals e evidences: UPDATE e DELETE revogados mesmo para admin
    assert _HTTP.patch(f"{LOCAL_API_URL}/rest/v1/approvals?id=eq.{app_id}", headers=h_a, json={"notes": "edit"}, timeout=5.0).status_code in (401, 403)
    assert _HTTP.delete(f"{LOCAL_API_URL}/rest/v1/approvals?id=eq.{app_id}", headers=h_a, timeout=5.0).status_code in (401, 403)
    assert _HTTP.patch(f"{LOCAL_API_URL}/rest/v1/evidences?id=eq.{ev_id}", headers=h_a, json={"source_version": "9.9"}, timeout=5.0).status_code in (401, 403)
    assert _HTTP.delete(f"{LOCAL_API_URL}/rest/v1/evidences?id=eq.{ev_id}", headers=h_a, timeout=5.0).status_code in (401, 403)


def test_4_imports_xlsx_csv_unique_row_and_invalid_finalidade(tenant_setup) -> None:
    """Aceita xlsx e csv, rejeita xls/xlsm, impõe UNIQUE(import_id, row_number) e rejeita finalidade inválida."""
    org_a = tenant_setup["org_a"]
    h = _headers(tenant_setup["jwt_analyst_a"])

    # Aceita xlsx e csv
    for ext in ("xlsx", "csv"):
        r = _HTTP.post(
            f"{LOCAL_API_URL}/rest/v1/imports",
            headers=h,
            json={
                "tenant_id": org_a,
                "uploaded_by": tenant_setup["uid_analyst_a"],
                "file_name": f"carga.{ext}",
                "file_ext": ext,
                "file_size_bytes": 512,
                "file_sha256": "b" * 64,
                "status": "validating",
            },
            timeout=5.0,
        )
        assert r.status_code == 201, r.text
        if ext == "csv":
            csv_import_id = r.json()[0]["id"]

    # Rejeita extensão não permitida
    r_bad_ext = _HTTP.post(
        f"{LOCAL_API_URL}/rest/v1/imports",
        headers=h,
        json={
            "tenant_id": org_a,
            "uploaded_by": tenant_setup["uid_analyst_a"],
            "file_name": "macro.xlsm",
            "file_ext": "xlsm",
            "file_size_bytes": 512,
            "file_sha256": "c" * 64,
            "status": "validating",
        },
        timeout=5.0,
    )
    assert r_bad_ext.status_code == 400

    # UNIQUE(import_id, row_number) em import_rows
    row_payload = {
        "tenant_id": org_a,
        "import_id": csv_import_id,
        "row_number": 1,
        "raw_payload": {"COD_PRODUTO": "0001"},
        "validation_status": "ok",
    }
    assert _HTTP.post(f"{LOCAL_API_URL}/rest/v1/import_rows", headers=h, json=row_payload, timeout=5.0).status_code == 201
    assert _HTTP.post(f"{LOCAL_API_URL}/rest/v1/import_rows", headers=h, json=row_payload, timeout=5.0).status_code == 409

    # Rejeita finalidade fora do domínio
    r_bad_fin = _HTTP.post(
        f"{LOCAL_API_URL}/rest/v1/products",
        headers=h,
        json={
            "tenant_id": org_a,
            "cod_produto_original": f"BADFIN-{uuid.uuid4().hex[:6]}",
            "descricao_original": "PRODUTO INVALIDO",
            "finalidade_produto": "QUALQUER_COISA",
        },
        timeout=5.0,
    )
    assert r_bad_fin.status_code == 400


def test_5_global_pilot_quota_3_per_day_across_two_tenants_concurrency_and_idempotency(tenant_setup) -> None:
    """Usuário em 2 tenants tem cota global de 3/dia; 10 chamadas concorrentes entre Org A e Org B liberam exatamente 3."""
    org_a = tenant_setup["org_a"]
    org_b = tenant_setup["org_b"]
    uid_m = tenant_setup["uid_multi"]
    h_m = _headers(tenant_setup["jwt_multi"])

    # Cria 10 analysis_runs (5 na Org A, 5 na Org B)
    runs: list[tuple[str, str, str]] = []
    for i in range(10):
        tid = org_a if i % 2 == 0 else org_b
        idem = f"q61-{uuid.uuid4().hex[:8]}-{i}"
        r = _HTTP.post(
            f"{LOCAL_API_URL}/rest/v1/analysis_runs",
            headers=h_m,
            json={
                "tenant_id": tid,
                "triggered_by": uid_m,
                "idempotency_key": idem,
                "reference_date": "2026-06-01",
                "status": "queued",
            },
            timeout=5.0,
        )
        assert r.status_code == 201, r.text
        runs.append((tid, idem, r.json()[0]["id"]))

    # Dispara 10 consumos concorrentes entre Org A e Org B
    def _consume(item: tuple[str, str, str]) -> tuple[bool, str]:
        tid, idem, rid = item
        sess = requests.Session()
        sess.trust_env = False
        resp = sess.post(
            f"{LOCAL_API_URL}/rest/v1/rpc/consume_pilot_daily_quota",
            headers=h_m,
            json={"p_tenant_id": tid, "p_idempotency_key": idem, "p_analysis_run_id": rid},
            timeout=10.0,
        )
        assert resp.status_code == 200, resp.text
        row = resp.json()[0]
        return bool(row["allowed"]), str(row["decision"])

    with ThreadPoolExecutor(max_workers=10) as pool:
        outcomes = list(pool.map(_consume, runs))

    assert sum(1 for ok, dec in outcomes if ok and dec == "allowed") == 3
    assert sum(1 for ok, dec in outcomes if not ok and dec == "blocked_limit") == 7

    # Idempotência: reenviar a mesma chave/tenant/run retorna idempotent_replay sem alterar contagem
    tid0, idem0, rid0 = runs[0]
    r_rep = _HTTP.post(
        f"{LOCAL_API_URL}/rest/v1/rpc/consume_pilot_daily_quota",
        headers=h_m,
        json={"p_tenant_id": tid0, "p_idempotency_key": idem0, "p_analysis_run_id": rid0},
        timeout=5.0,
    )
    assert r_rep.status_code == 200 and r_rep.json()[0]["decision"] == "idempotent_replay"
    assert r_rep.json()[0]["confirmed_count"] == 3

    # Reuso da mesma idempotency_key em outra análise/tenant é rejeitado (23505 -> 409)
    tid1, _, rid1 = runs[1]
    r_reuse = _HTTP.post(
        f"{LOCAL_API_URL}/rest/v1/rpc/consume_pilot_daily_quota",
        headers=h_m,
        json={"p_tenant_id": tid1, "p_idempotency_key": idem0, "p_analysis_run_id": rid1},
        timeout=5.0,
    )
    assert r_reuse.status_code in (400, 409)

    # Consumo sem analysis_run_id é rejeitado
    r_no_run = _HTTP.post(
        f"{LOCAL_API_URL}/rest/v1/rpc/consume_pilot_daily_quota",
        headers=h_m,
        json={"p_tenant_id": org_a, "p_idempotency_key": "no-run", "p_analysis_run_id": None},
        timeout=5.0,
    )
    assert r_no_run.status_code == 400

    # Isolamento de cotas: admin_a não enxerga linha de analysis_usage_daily de uid_multi
    r_other_q = _HTTP.get(
        f"{LOCAL_API_URL}/rest/v1/analysis_usage_daily?user_id=eq.{uid_m}",
        headers=_headers(tenant_setup["jwt_admin_a"]),
        timeout=5.0,
    )
    assert r_other_q.status_code == 200 and r_other_q.json() == []


def test_6_catalog_no_legacy_public_policies_and_grants_aligned() -> None:
    """Confirma no catálogo que nenhuma policy operacional antiga (roles=['public']) restou em rtc_app."""
    with psycopg.connect(LOCAL_DB_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT tablename, policyname, roles
                FROM pg_policies
                WHERE schemaname = 'rtc_app'
                  AND tablename <> 'anon_visitor_registry'
                  AND 'public' = ANY(roles)
                """
            )
            legacy = cur.fetchall()
            assert legacy == [], f"Policies antigas com role public encontradas: {legacy}"

            cur.execute(
                """
                SELECT table_name, string_agg(privilege_type, ',' ORDER BY privilege_type)
                FROM information_schema.role_table_grants
                WHERE table_schema = 'rtc_app'
                  AND grantee = 'authenticated'
                  AND table_name IN ('organizations', 'organization_members')
                GROUP BY table_name
                ORDER BY table_name
                """
            )
            grants = dict(cur.fetchall())
            assert grants["organizations"] == "SELECT,UPDATE"
            assert grants["organization_members"] == "INSERT,SELECT,UPDATE"
