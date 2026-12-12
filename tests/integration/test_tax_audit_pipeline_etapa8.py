"""Teste de integração ponta a ponta (Etapa 7 + Etapa 8): Importação -> Motor 1.7.3 -> Grupo B -> Persistência rtc_app."""

from __future__ import annotations

import uuid
from datetime import date

import psycopg
import pytest

from rtc_control_tower.engine.engine_result import ResultadoEnquadramento
from rtc_control_tower.ingestion import parse_and_validate_upload, stage_and_promote_import
from rtc_control_tower.tax_audit import persist_audit_batch, run_batch_audit

LOCAL_DB_URL = "postgresql://postgres:postgres@127.0.0.1:54322/postgres"


def _local_pg_available() -> bool:
    try:
        with psycopg.connect(LOCAL_DB_URL, connect_timeout=2) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                return True
    except psycopg.Error:
        return False


pytestmark = pytest.mark.skipif(
    not _local_pg_available(),
    reason="PostgreSQL local (127.0.0.1:54322) não está acessível.",
)


def test_end_to_end_import_audit_arroz_humano_vs_pet_group_b_and_persistence() -> None:
    """Valida pipeline completo: CSV -> staging/rtc_app -> motor 1.7.3 -> Grupo B -> persistência idempotente (IBS/CBS)."""
    org_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    idem_key = f"audit-e8-{uuid.uuid4().hex[:8]}"

    csv_bytes = (
        "COD_PRODUTO;DESCRICAO_PRODUTO;NCM;UNIDADE_MEDIDA;FINALIDADE_PRODUTO;CST_PIS;ALIQUOTA_PIS;CST_IBS_CBS_ATUAL;CCLASS_TRIB_ATUAL\n"
        "0001;ARROZ BRANCO TIPO 1 5KG;10063021;pct;ALIMENTACAO_HUMANA;06;0,00;200;200003\n"
        "0002;ARROZ PARA CAES E GATOS PET 5KG;10063021;pct;ALIMENTACAO_ANIMAL;01;1,65;;\n"
        "0003;ARROZ COM CCLASS DIVERGENTE;10063021;pct;ALIMENTACAO_HUMANA;01;1,65%;999;999999\n"
        "0004;PRODUTO SEM NCM CADASTRADO;;un;;;;;\n"
    ).encode("utf-8-sig")

    preview = parse_and_validate_upload("lote_auditoria_e8.csv", csv_bytes)
    assert len(preview.accepted_rows) == 4

    with psycopg.connect(LOCAL_DB_URL, autocommit=False) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO rtc_app.organizations (id, legal_name, tax_regime) VALUES (%s, 'Org Etapa 8', 'regime_regular')",
                (org_id,),
            )

        # 1. Etapa 7: staging e promoção
        imp_res = stage_and_promote_import(
            conn, tenant_id=org_id, uploaded_by=user_id, preview=preview
        )
        assert imp_res.promoted_products == 4

        # 2. Etapa 8: execução do motor determinístico IBS/CBS + Grupo B
        batch = run_batch_audit(
            conn, preview, ref_date=date(2026, 6, 1), is_synthetic_demo=False
        )
        assert batch.release.source_tag == "1.7.3"
        assert len(batch.items) == 4

        by_code = {it.row.cod_produto_original: it for it in batch.items}

        # Arroz humano (0001) vs Arroz animal/pet (0002): mesmo NCM 10063021, avaliações distintas!
        it_hum = by_code["0001"]
        it_pet = by_code["0002"]
        assert it_hum.row.ncm_normalizado == it_pet.row.ncm_normalizado == "10063021"

        eval_hum = {e.cltr_id: e for e in it_hum.engine_result.avaliacoes_condicoes_por_classificacao}
        eval_pet = {e.cltr_id: e for e in it_pet.engine_result.avaliacoes_condicoes_por_classificacao}
        # CLTR_ID=14 (200003, Cesta Básica alimentação humana): PENDENTE (falta DF-e) para humano, mas DIVERGENTE para alimentação animal!
        assert eval_hum[14].resultado_classificacao == ResultadoEnquadramento.PENDENTE
        assert eval_pet[14].resultado_classificacao == ResultadoEnquadramento.DIVERGENTE
        # Pergunta condicional DESTINACAO_ANIMAL gerada apenas para 0002 (alimentação animal)
        assert any(q.question_code == "DESTINACAO_ANIMAL" for q in it_pet.conditional_questions)
        assert not any(q.question_code == "DESTINACAO_ANIMAL" for q in it_hum.conditional_questions)

        # Grupo B divergente em 0003: detecta CCLASS_TRIB_ATUAL, CST_IBS_CBS_ATUAL e ALIQUOTA_PIS ambígua
        div_fields_0003 = {d.campo_grupo_b for d in by_code["0003"].divergences}
        assert {"CCLASS_TRIB_ATUAL", "CST_IBS_CBS_ATUAL", "ALIQUOTA_PIS"}.issubset(div_fields_0003)
        # 0001 com CCLASS_TRIB_ATUAL=200003 e CST=200 compatíveis: 0 divergências
        assert by_code["0001"].divergences == ()

        # Produto sem NCM (0004) gera pergunta NCM_AUSENTE_OU_INVALIDO
        assert any(q.question_code == "NCM_AUSENTE_OU_INVALIDO" for q in by_code["0004"].conditional_questions)

        # 3. Persistência em rtc_app + idempotência
        persisted = persist_audit_batch(
            conn,
            tenant_id=org_id,
            triggered_by=user_id,
            import_id=imp_res.import_id,
            idempotency_key=idem_key,
            batch=batch,
        )
        assert persisted.analysis_run_id is not None

        # Replay idempotente retorna o mesmo analysis_run_id sem duplicar registros
        persisted_replay = persist_audit_batch(
            conn,
            tenant_id=org_id,
            triggered_by=user_id,
            import_id=imp_res.import_id,
            idempotency_key=idem_key,
            batch=batch,
        )
        assert persisted_replay.analysis_run_id == persisted.analysis_run_id

        with conn.cursor() as cur:
            cur.execute(
                "SELECT reference_release_id, status FROM rtc_app.analysis_runs WHERE id = %s",
                (persisted.analysis_run_id,),
            )
            rel_id, run_status = cur.fetchone()
            assert rel_id == batch.release.release_id
            assert run_status == "completed"

            # 4 produtos x 1 trilha exclusiva Reforma Tributária (IBS_CBS FEDERAL) = 4 linhas em analysis_products
            cur.execute(
                """
                SELECT tributo_analisado, jurisdicao, COUNT(*)
                FROM rtc_app.analysis_products
                WHERE analysis_run_id = %s
                GROUP BY tributo_analisado, jurisdicao
                ORDER BY tributo_analisado
                """,
                (persisted.analysis_run_id,),
            )
            trails = cur.fetchall()
            assert trails == [("IBS_CBS", "FEDERAL", 4)]

            # Confirma product_snapshot JSONB gravado e evidências/pendências populadas
            cur.execute(
                "SELECT COUNT(*) FROM rtc_app.analysis_products WHERE analysis_run_id = %s AND product_snapshot ? 'cod_produto_original'",
                (persisted.analysis_run_id,),
            )
            assert cur.fetchone()[0] == 4

            cur.execute(
                "SELECT COUNT(*) FROM rtc_app.evidences e JOIN rtc_app.analysis_products ap ON ap.id = e.analysis_product_id WHERE ap.analysis_run_id = %s",
                (persisted.analysis_run_id,),
            )
            assert cur.fetchone()[0] == 4

            cur.execute(
                "SELECT COUNT(*) FROM rtc_app.pendencies WHERE analysis_run_id = %s",
                (persisted.analysis_run_id,),
            )
            assert cur.fetchone()[0] >= 4

        conn.rollback()
