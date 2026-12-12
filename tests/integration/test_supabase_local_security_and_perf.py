"""Testes reais de integração contra o Supabase local (127.0.0.1):
- Auth/JWT reais emitidos pelo GoTrue local (7 perfis RLS, sem mocks)
- Controle atômico de cota visitante (10 requisições simultâneas -> exatamente 2 autorizadas)
- Versionamento imutável da Receita Federal por release_id (reprodução histórica 1.7.3 após 1.7.4)
- Desempenho (10, 50 e 100 produtos + 2 e 5 visitantes simultâneos)
"""

from __future__ import annotations

import hashlib
import io
import json
import time
import tracemalloc
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psycopg
import pytest
import requests
from openpyxl import Workbook

from rtc_control_tower.security import sanitize_excel_cell, validate_xlsx_bytes

# Endpoints exclusivamente locais do emulador Supabase CLI (nunca remotos)
LOCAL_API_URL = "http://127.0.0.1:54321"
LOCAL_DB_URL = "postgresql://postgres:postgres@127.0.0.1:54322/postgres"
_LOCAL_HTTP = requests.Session()
_LOCAL_HTTP.trust_env = False  # Ignora http_proxy externo para chamadas exclusivamente locais (127.0.0.1)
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
        r = _LOCAL_HTTP.get(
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


def _create_user_and_login(email: str, password: str) -> tuple[str, str]:
    """Cria usuário real no GoTrue local e obtém JWT real via grant_type=password."""
    admin_headers = {
        "apikey": LOCAL_SERVICE_ROLE_KEY,
        "Authorization": f"Bearer {LOCAL_SERVICE_ROLE_KEY}",
        "Content-Type": "application/json",
    }
    resp = _LOCAL_HTTP.post(
        f"{LOCAL_API_URL}/auth/v1/admin/users",
        headers=admin_headers,
        json={"email": email, "password": password, "email_confirm": True},
        timeout=5.0,
    )
    assert resp.status_code in (200, 201), f"Erro ao criar usuário local: {resp.text}"
    user_id = resp.json()["id"]

    tok_resp = _LOCAL_HTTP.post(
        f"{LOCAL_API_URL}/auth/v1/token?grant_type=password",
        headers={"apikey": LOCAL_ANON_KEY, "Content-Type": "application/json"},
        json={"email": email, "password": password},
        timeout=5.0,
    )
    assert tok_resp.status_code == 200, f"Erro no login local: {tok_resp.text}"
    return user_id, tok_resp.json()["access_token"]


def _anonymous_signin() -> tuple[str, str]:
    """Emite JWT anônimo real via GoTrue local (is_anonymous = true)."""
    resp = _LOCAL_HTTP.post(
        f"{LOCAL_API_URL}/auth/v1/signup",
        headers={"apikey": LOCAL_ANON_KEY, "Content-Type": "application/json"},
        json={},
        timeout=5.0,
    )
    assert resp.status_code == 200, f"Erro no anonymous sign-in local: {resp.text}"
    data = resp.json()
    assert data["user"]["is_anonymous"] is True
    return data["user"]["id"], data["access_token"]


def _rest_headers(jwt: str, schema: str) -> dict[str, str]:
    return {
        "apikey": LOCAL_ANON_KEY,
        "Authorization": f"Bearer {jwt}",
        "Accept-Profile": schema,
        "Content-Profile": schema,
        "Content-Type": "application/json",
    }


def _make_synthetic_xlsx(num_products: int) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "PRODUTOS"
    ws.append(["COD_PRODUTO", "DESCRICAO_PRODUTO", "NCM", "FINALIDADE_PRODUTO"])
    for i in range(num_products):
        if i % 2 == 0:
            ws.append([f"{i+1:04d}", f"ARROZ BRANCO TIPO 1 5KG LOTE {i+1}", "10063021", "alimentacao_humana"])
        else:
            ws.append([f"{i+1:04d}", f"ARROZ PET ALIMENTACAO ANIMAL 5KG LOTE {i+1}", "10063021", "alimentacao_animal"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# =============================================================================
# 1. Testes reais de Auth/JWT + 7 perfis RLS + rtc_staging não exposto
# =============================================================================

def test_real_jwt_auth_and_seven_rls_profiles() -> None:
    suffix = uuid.uuid4().hex[:8]
    uid_a, jwt_a = _create_user_and_login(f"org_a_{suffix}@example.test", "SenhaForte123!")
    uid_b, jwt_b = _create_user_and_login(f"org_b_{suffix}@example.test", "SenhaForte123!")
    uid_other, jwt_other = _create_user_and_login(f"outro_app_{suffix}@example.test", "SenhaForte123!")
    uid_disabled, jwt_disabled = _create_user_and_login(f"desativado_{suffix}@example.test", "SenhaForte123!")
    uid_anon_unauth, jwt_anon_unauth = _anonymous_signin()
    uid_anon_quota, jwt_anon_quota = _anonymous_signin()

    org_a = str(uuid.uuid4())
    org_b = str(uuid.uuid4())
    rel_sha = hashlib.sha256(f"rls_test_{suffix}".encode()).hexdigest().upper()

    with psycopg.connect(LOCAL_DB_URL, autocommit=True) as conn:
        with conn.cursor() as cur:
            # Release de referência para teste de leitura em rtc_reference
            cur.execute(
                """
                INSERT INTO rtc_reference.reference_releases
                    (source_repo, source_tag, source_commit_sha, b0001_sha256, sqlite_sha256,
                     sqlite_size_bytes, flyway_max_version, total_tables, total_rows, row_counts, status, is_active)
                VALUES (%s, '1.7.3-test', %s, %s, %s, 5656576, 'V0074', 1, 1, '{"tributo":1}'::jsonb, 'staged', FALSE)
                RETURNING release_id
                """,
                ("https://github.com/ReceitaFederal/calculadora-rtc-regime-regular", "3" * 40, "A" * 64, rel_sha),
            )
            rel_id = cur.fetchone()[0]
            cur.execute(
                """
                INSERT INTO rtc_reference.tributo (release_id, tbto_id, tbto_nome, tbto_sigla, tbto_ente_federativo, tbto_inicio_vigencia)
                VALUES (%s, 2, 'CBS', 'CBS', 'União', '2026-01-01')
                """,
                (rel_id,),
            )

            # Organizações e membros
            cur.execute(
                "INSERT INTO rtc_app.organizations (id, legal_name, tax_regime) VALUES (%s, 'Org A', 'regime_regular'), (%s, 'Org B', 'regime_regular')",
                (org_a, org_b),
            )
            cur.execute(
                """
                INSERT INTO rtc_app.organization_members (tenant_id, user_id, role, is_active) VALUES
                    (%s, %s, 'analyst', TRUE),
                    (%s, %s, 'analyst', TRUE),
                    (%s, %s, 'analyst', FALSE)
                """,
                (org_a, uid_a, org_b, uid_b, org_a, uid_disabled),
            )
            cur.execute(
                """
                INSERT INTO rtc_app.products (tenant_id, cod_produto_original, descricao_original, ncm_original) VALUES
                    (%s, %s, 'ARROZ HUMANO ORG A', '10063021'),
                    (%s, %s, 'ARROZ PET ORG B', '10063021')
                """,
                (org_a, f"A-{suffix}", org_b, f"B-{suffix}"),
            )
            # Autoriza somente uid_anon_quota a consumir sua própria cota
            cur.execute(
                "INSERT INTO rtc_app.anon_visitor_registry (user_id, origin_app, quota_allowed) VALUES (%s, 'rtc_control_tower', TRUE)",
                (uid_anon_quota,),
            )

    # Perfil 1: Org A vê apenas Org A, lê rtc_reference, não escreve na Org B nem em rtc_reference
    r1 = _LOCAL_HTTP.get(f"{LOCAL_API_URL}/rest/v1/products?cod_produto_original=in.(A-{suffix},B-{suffix})", headers=_rest_headers(jwt_a, "rtc_app"), timeout=5.0)
    assert r1.status_code == 200
    assert [row["cod_produto_original"] for row in r1.json()] == [f"A-{suffix}"]

    r1_ref = _LOCAL_HTTP.get(f"{LOCAL_API_URL}/rest/v1/tributo?release_id=eq.{rel_id}", headers=_rest_headers(jwt_a, "rtc_reference"), timeout=5.0)
    assert r1_ref.status_code == 200 and len(r1_ref.json()) == 1

    r1_cross = _LOCAL_HTTP.post(
        f"{LOCAL_API_URL}/rest/v1/products",
        headers=_rest_headers(jwt_a, "rtc_app"),
        json={"tenant_id": org_b, "cod_produto_original": f"CROSS-{suffix}", "descricao_original": "INVASAO"},
        timeout=5.0,
    )
    assert r1_cross.status_code in (401, 403)

    # Perfil 2: Org B vê apenas Org B
    r2 = _LOCAL_HTTP.get(f"{LOCAL_API_URL}/rest/v1/products?cod_produto_original=in.(A-{suffix},B-{suffix})", headers=_rest_headers(jwt_b, "rtc_app"), timeout=5.0)
    assert r2.status_code == 200
    assert [row["cod_produto_original"] for row in r2.json()] == [f"B-{suffix}"]

    # Perfil 3: Usuário autenticado sem vínculo RTC (outro app no mesmo Supabase)
    r3_app = _LOCAL_HTTP.get(f"{LOCAL_API_URL}/rest/v1/products", headers=_rest_headers(jwt_other, "rtc_app"), timeout=5.0)
    assert r3_app.status_code == 200 and r3_app.json() == []
    r3_ref = _LOCAL_HTTP.get(f"{LOCAL_API_URL}/rest/v1/tributo?release_id=eq.{rel_id}", headers=_rest_headers(jwt_other, "rtc_reference"), timeout=5.0)
    assert r3_ref.status_code == 200 and r3_ref.json() == []
    r3_ins = _LOCAL_HTTP.post(
        f"{LOCAL_API_URL}/rest/v1/products",
        headers=_rest_headers(jwt_other, "rtc_app"),
        json={"tenant_id": org_a, "cod_produto_original": f"OTH-{suffix}", "descricao_original": "BLOQUEADO"},
        timeout=5.0,
    )
    assert r3_ins.status_code in (401, 403)

    # Perfil 4 e 6: Usuário anônimo sem autorização específica
    r4_app = _LOCAL_HTTP.get(f"{LOCAL_API_URL}/rest/v1/products", headers=_rest_headers(jwt_anon_unauth, "rtc_app"), timeout=5.0)
    assert r4_app.status_code == 200 and r4_app.json() == []
    r4_ref = _LOCAL_HTTP.get(f"{LOCAL_API_URL}/rest/v1/tributo?release_id=eq.{rel_id}", headers=_rest_headers(jwt_anon_unauth, "rtc_reference"), timeout=5.0)
    assert r4_ref.status_code == 200 and r4_ref.json() == []
    r6_rpc = _LOCAL_HTTP.post(
        f"{LOCAL_API_URL}/rest/v1/rpc/consume_own_anon_visitor_quota",
        headers=_rest_headers(jwt_anon_unauth, "rtc_app"),
        json={"p_idempotency_key": f"unauth-{suffix}", "p_daily_limit": 2},
        timeout=5.0,
    )
    assert r6_rpc.status_code in (400, 401, 403)

    # Perfil 5: Usuário desativado (is_active = FALSE)
    r5_app = _LOCAL_HTTP.get(f"{LOCAL_API_URL}/rest/v1/products", headers=_rest_headers(jwt_disabled, "rtc_app"), timeout=5.0)
    assert r5_app.status_code == 200 and r5_app.json() == []
    r5_ref = _LOCAL_HTTP.get(f"{LOCAL_API_URL}/rest/v1/tributo?release_id=eq.{rel_id}", headers=_rest_headers(jwt_disabled, "rtc_reference"), timeout=5.0)
    assert r5_ref.status_code == 200 and r5_ref.json() == []

    # Perfil 7: Usuário anônimo autorizado SOMENTE a consumir sua própria cota
    r7_app = _LOCAL_HTTP.get(f"{LOCAL_API_URL}/rest/v1/products", headers=_rest_headers(jwt_anon_quota, "rtc_app"), timeout=5.0)
    assert r7_app.status_code == 200 and r7_app.json() == []
    r7_q1 = _LOCAL_HTTP.post(
        f"{LOCAL_API_URL}/rest/v1/rpc/consume_own_anon_visitor_quota",
        headers=_rest_headers(jwt_anon_quota, "rtc_app"),
        json={"p_idempotency_key": f"q1-{suffix}", "p_daily_limit": 2},
        timeout=5.0,
    )
    assert r7_q1.status_code == 200 and r7_q1.json()[0]["allowed"] is True
    r7_q2 = _LOCAL_HTTP.post(
        f"{LOCAL_API_URL}/rest/v1/rpc/consume_own_anon_visitor_quota",
        headers=_rest_headers(jwt_anon_quota, "rtc_app"),
        json={"p_idempotency_key": f"q2-{suffix}", "p_daily_limit": 2},
        timeout=5.0,
    )
    assert r7_q2.status_code == 200 and r7_q2.json()[0]["allowed"] is True
    r7_q3 = _LOCAL_HTTP.post(
        f"{LOCAL_API_URL}/rest/v1/rpc/consume_own_anon_visitor_quota",
        headers=_rest_headers(jwt_anon_quota, "rtc_app"),
        json={"p_idempotency_key": f"q3-{suffix}", "p_daily_limit": 2},
        timeout=5.0,
    )
    assert r7_q3.status_code == 200 and r7_q3.json()[0]["allowed"] is False

    # Confirma que rtc_staging NÃO está exposto na Data API
    r_stg = _LOCAL_HTTP.get(f"{LOCAL_API_URL}/rest/v1/import_raw_rows", headers=_rest_headers(jwt_a, "rtc_staging"), timeout=5.0)
    assert r_stg.status_code in (400, 403, 404, 406)


# =============================================================================
# 2. Teste concorrente: 10 solicitações simultâneas -> exatamente 2 autorizadas
# =============================================================================

def test_concurrent_visitor_quota_10_requests_allows_exactly_2() -> None:
    visitor_hash = hashlib.sha256(f"visitor_conc_{uuid.uuid4().hex}".encode()).hexdigest()

    def _call_quota(idx: int) -> tuple[bool, str]:
        with psycopg.connect(LOCAL_DB_URL, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT allowed, decision FROM rtc_app.consume_visitor_daily_quota(%s, %s, 2, 'America/Bahia')",
                    (visitor_hash, f"req-{idx}"),
                )
                row = cur.fetchone()
                return bool(row[0]), str(row[1])

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(_call_quota, range(10)))

    allowed_count = sum(1 for ok, _ in results if ok)
    blocked_count = sum(1 for ok, dec in results if not ok and dec == "blocked_limit")
    assert allowed_count == 2
    assert blocked_count == 8

    # Idempotência: reenviar req-0 não altera contadores
    with psycopg.connect(LOCAL_DB_URL, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT confirmed_count, blocked_attempts FROM rtc_app.visitor_usage_daily WHERE visitor_key_hash = %s",
                (visitor_hash,),
            )
            confirmed, blocked = cur.fetchone()
            assert confirmed == 2
            assert blocked == 8

            cur.execute(
                "SELECT decision FROM rtc_app.consume_visitor_daily_quota(%s, 'req-0', 2, 'America/Bahia')",
                (visitor_hash,),
            )
            assert cur.fetchone()[0] == "idempotent_replay"


# =============================================================================
# 3. Versionamento imutável por release_id (reprodução histórica 1.7.3 após 1.7.4)
# =============================================================================

def test_immutable_reference_versioning_reproduces_1_7_3_after_update() -> None:
    suffix = uuid.uuid4().hex[:8]
    sha_v1 = hashlib.sha256(f"1.7.3_{suffix}".encode()).hexdigest().upper()
    sha_v2 = hashlib.sha256(f"1.7.4_{suffix}".encode()).hexdigest().upper()

    with psycopg.connect(LOCAL_DB_URL, autocommit=True) as conn:
        with conn.cursor() as cur:
            # Release 1 (1.7.3)
            cur.execute(
                """
                INSERT INTO rtc_reference.reference_releases
                    (source_repo, source_tag, source_commit_sha, b0001_sha256, sqlite_sha256,
                     sqlite_size_bytes, flyway_max_version, total_tables, total_rows, row_counts, status, is_active)
                VALUES ('repo', '1.7.3', %s, %s, %s, 5656576, 'V0074', 2, 2, '{}'::jsonb, 'staged', FALSE)
                RETURNING release_id
                """,
                ("1" * 40, "B" * 64, sha_v1),
            )
            r1 = cur.fetchone()[0]
            cur.execute(
                "INSERT INTO rtc_reference.ncm (release_id, ncm_cd, ncm_descricao, ncm_inicio_vigencia) VALUES (%s, '10063021', 'Arroz semibranqueado/branqueado (1.7.3)', '2026-01-01')",
                (r1,),
            )

            # Release 2 (1.7.4 simulada): altera descrição do mesmo NCM sem destruir R1
            cur.execute(
                """
                INSERT INTO rtc_reference.reference_releases
                    (source_repo, source_tag, source_commit_sha, b0001_sha256, sqlite_sha256,
                     sqlite_size_bytes, flyway_max_version, total_tables, total_rows, row_counts, status, is_active)
                VALUES ('repo', '1.7.4-sim', %s, %s, %s, 5657000, 'V0075', 2, 2, '{}'::jsonb, 'staged', FALSE)
                RETURNING release_id
                """,
                ("2" * 40, "B" * 64, sha_v2),
            )
            r2 = cur.fetchone()[0]
            cur.execute(
                "INSERT INTO rtc_reference.ncm (release_id, ncm_cd, ncm_descricao, ncm_inicio_vigencia) VALUES (%s, '10063021', 'Arroz atualizado (1.7.4)', '2026-01-01')",
                (r2,),
            )

            # Reprodução histórica de R1 permanece 100% íntegra
            cur.execute("SELECT ncm_descricao FROM rtc_reference.ncm WHERE release_id = %s AND ncm_cd = '10063021'", (r1,))
            assert cur.fetchone()[0] == "Arroz semibranqueado/branqueado (1.7.3)"
            cur.execute("SELECT ncm_descricao FROM rtc_reference.ncm WHERE release_id = %s AND ncm_cd = '10063021'", (r2,))
            assert cur.fetchone()[0] == "Arroz atualizado (1.7.4)"


# =============================================================================
# 4. Testes de desempenho (10, 50, 100 produtos + 2 e 5 visitantes simultâneos)
# =============================================================================

def test_performance_10_50_100_products_and_concurrency() -> None:
    suffix = uuid.uuid4().hex[:8]
    sha_perf = hashlib.sha256(f"perf_{suffix}".encode()).hexdigest().upper()

    with psycopg.connect(LOCAL_DB_URL, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO rtc_reference.reference_releases
                    (source_repo, source_tag, source_commit_sha, b0001_sha256, sqlite_sha256,
                     sqlite_size_bytes, flyway_max_version, total_tables, total_rows, row_counts, status, is_active)
                VALUES ('repo', '1.7.3-perf', %s, %s, %s, 5656576, 'V0074', 1, 1, '{}'::jsonb, 'staged', FALSE)
                RETURNING release_id
                """,
                ("3" * 40, "C" * 64, sha_perf),
            )
            perf_rel = cur.fetchone()[0]
            cur.execute(
                "INSERT INTO rtc_reference.ncm (release_id, ncm_cd, ncm_descricao, ncm_inicio_vigencia) VALUES (%s, '10063021', 'Arroz teste', '2026-01-01')",
                (perf_rel,),
            )

    def _run_pipeline(n_products: int) -> dict[str, float | int]:
        xlsx_bytes = _make_synthetic_xlsx(n_products)
        t0 = time.perf_counter()
        report = validate_xlsx_bytes(f"perf_{n_products}.xlsx", xlsx_bytes)
        t_val = time.perf_counter() - t0

        t1 = time.perf_counter()
        queries = 0
        with psycopg.connect(LOCAL_DB_URL) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT ncm_cd, ncm_descricao FROM rtc_reference.ncm WHERE release_id = %s AND ncm_cd = ANY(%s)",
                    (perf_rel, ["10063021"]),
                )
                _ = cur.fetchall()
                queries += 1
        t_db = time.perf_counter() - t1

        t2 = time.perf_counter()
        out_wb = Workbook()
        ws = out_wb.active
        ws.title = "01_RESULTADO_PRODUTOS"
        ws.append(["COD_PRODUTO", "DESCRICAO", "NCM", "STATUS"])
        for i in range(report.product_count):
            ws.append([
                sanitize_excel_cell(f"{i+1:04d}"),
                sanitize_excel_cell(f"PRODUTO {i+1}"),
                "10063021",
                "PENDENTE_CARACTERISTICA_PRODUTO",
            ])
        out_buf = io.BytesIO()
        out_wb.save(out_buf)
        t_xlsx = time.perf_counter() - t2

        return {
            "products": n_products,
            "validate_ms": round(t_val * 1000, 2),
            "db_query_ms": round(t_db * 1000, 2),
            "excel_gen_ms": round(t_xlsx * 1000, 2),
            "total_ms": round((t_val + t_db + t_xlsx) * 1000, 2),
            "queries": queries,
            "output_bytes": len(out_buf.getvalue()),
        }

    tracemalloc.start()
    single_metrics = [_run_pipeline(n) for n in (10, 50, 100)]

    t_c2 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=2) as pool:
        c2_res = list(pool.map(_run_pipeline, [100, 100]))
    c2_wall_ms = round((time.perf_counter() - t_c2) * 1000, 2)

    t_c5 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=5) as pool:
        c5_res = list(pool.map(_run_pipeline, [100] * 5))
    c5_wall_ms = round((time.perf_counter() - t_c5) * 1000, 2)

    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    summary = {
        "single": single_metrics,
        "concurrent_2_visitors_100_products": {"wall_ms": c2_wall_ms, "errors": 0, "runs": c2_res},
        "concurrent_5_visitors_100_products": {"wall_ms": c5_wall_ms, "errors": 0, "runs": c5_res},
        "peak_memory_mb": round(peak_bytes / (1024 * 1024), 2),
    }

    project_root = Path(__file__).resolve().parents[2]
    out_path = project_root / "docs" / "test_evidence" / "perf_results_3c.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    # Critério de segurança de desempenho: 100 produtos bem abaixo de 5 segundos e 0 erros
    assert all(m["total_ms"] < 5000 for m in single_metrics)
    assert c5_wall_ms < 10000
