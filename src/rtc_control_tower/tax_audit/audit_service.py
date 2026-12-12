"""Orquestrador da Etapa 8 — integra importação, motor determinístico IBS/CBS/IS, Grupo B e persistência."""

from __future__ import annotations

import json
import uuid
from dataclasses import replace
from datetime import date
from typing import Any

import psycopg

from rtc_control_tower.engine.deterministic_engine import DeterministicTaxEngine
from rtc_control_tower.engine.engine_result import (
    EngineAnalysisResult,
    OrigemInformacaoFinalidade,
    ProductInput,
    StatusVerificacaoFinalidade,
    ValidacaoTecnicaReceita,
)
from rtc_control_tower.ingestion.models import ImportPreviewResult, ParsedProductRow
from rtc_control_tower.tax_audit.conference_resolver import (
    detect_file_inconsistencies,
    load_official_ibs_cbs_catalog,
    resolve_product_conference,
)
from rtc_control_tower.tax_audit.group_b_comparator import compare_group_b
from rtc_control_tower.tax_audit.models import (
    AuditBatchResult,
    AuditedProductRecord,
    ConditionalQuestion,
)


def _row_to_product_input(row: ParsedProductRow) -> ProductInput:
    """Converte uma linha importada aceita em ProductInput sem inferir características."""
    fin = row.finalidade_normalizada
    return ProductInput(
        cod_produto=row.cod_produto_original,
        descricao_produto=row.descricao_original,
        ncm=row.ncm_original,
        cest=row.cest_original,
        gtin=row.gtin_ean_original,
        unidade_medida=row.unidade_medida_original,
        categoria=row.categoria,
        marca=row.marca,
        origem=row.origem_produto,
        finalidade_produto=fin,
        origem_informacao_finalidade=(
            OrigemInformacaoFinalidade.DECLARACAO_USUARIO if fin else None
        ),
        status_verificacao_finalidade=(
            StatusVerificacaoFinalidade.NAO_VERIFICADA if fin else None
        ),
    )


def _build_product_snapshot(row: ParsedProductRow) -> dict[str, Any]:
    """Cria retrato completo do produto no momento da análise para reprodução histórica."""
    return {
        "row_number": row.row_number,
        "cod_produto_original": row.cod_produto_original,
        "descricao_original": row.descricao_original,
        "descricao_normalizada": row.descricao_normalizada,
        "ncm_original": row.ncm_original,
        "ncm_normalizado": row.ncm_normalizado,
        "cest_original": row.cest_original,
        "gtin_ean_original": row.gtin_ean_original,
        "unidade_medida_original": row.unidade_medida_original,
        "unidade_medida_normalizada": row.unidade_medida_normalizada,
        "categoria": row.categoria,
        "marca": row.marca,
        "origem_produto": row.origem_produto,
        "finalidade_original": row.finalidade_original,
        "finalidade_normalizada": row.finalidade_normalizada,
        "group_b_payload": row.group_b_payload,
    }


def _build_conditional_questions(
    row: ParsedProductRow,
    engine_result: EngineAnalysisResult,
) -> tuple[ConditionalQuestion, ...]:
    """Gera perguntas condicionais objetivas somente para informações realmente ausentes."""
    cod = row.cod_produto_original
    questions: list[ConditionalQuestion] = []

    if not row.ncm_normalizado:
        questions.append(
            ConditionalQuestion(
                cod_produto=cod,
                question_code="NCM_AUSENTE_OU_INVALIDO",
                question_text="Qual é o código NCM completo de 8 dígitos deste produto?",
                reason="Sem NCM válido de 8 dígitos não é possível consultar vínculos específicos em NCM_APLICAVEL.",
                suggested_action="Informar o NCM completo de 8 dígitos no cadastro do produto.",
            )
        )

    if not row.finalidade_normalizada or row.finalidade_normalizada == "NAO_INFORMADO":
        if len(engine_result.classificacoes_candidatas) > 0:
            questions.append(
                ConditionalQuestion(
                    cod_produto=cod,
                    question_code="FINALIDADE_PRODUTO",
                    question_text="Qual é a finalidade principal deste produto (alimentação humana, alimentação animal, uso industrial ou outra)?",
                    reason=(
                        "O NCM possui múltiplos tratamentos possíveis que dependem da destinação "
                        "(ex.: alimentação humana × alimentação animal)."
                    ),
                    suggested_action="Preencher FINALIDADE_PRODUTO e confirmar com ficha técnica/rotulagem.",
                )
            )
    elif row.finalidade_normalizada == "ALIMENTACAO_ANIMAL":
        questions.append(
            ConditionalQuestion(
                cod_produto=cod,
                question_code="DESTINACAO_ANIMAL",
                question_text="O produto de alimentação animal destina-se a animais domésticos (pet) ou diretamente à produção agropecuária/fabricação de ração?",
                reason=(
                    "O Anexo IX, item 19 da LC 214/2025 exclui expressamente animais domésticos (pet) "
                    "e exige destinação direta à alimentação animal ou fabricação de ração."
                ),
                suggested_action="Confirmar DESTINACAO_ANIMAL e TIPO_DESTINACAO_ANIMAL com evidência documental.",
            )
        )

    if "TIPO_DFE" in engine_result.dados_ausentes and len(engine_result.classificacoes_candidatas) > 0:
        questions.append(
            ConditionalQuestion(
                cod_produto=cod,
                question_code="TIPO_DFE",
                question_text="Qual modelo de documento fiscal eletrônico será emitido na operação (ex.: NF-e 55 ou NFC-e 65)?",
                reason="A compatibilidade de classificação por DF-e em tipo_dfe_classificacao não é presumida automaticamente.",
                suggested_action="Informar o tipo de DF-e da operação antes de concluir o enquadramento operacional.",
            )
        )

    return tuple(questions)


def run_batch_audit(
    conn: psycopg.Connection,
    preview: ImportPreviewResult,
    *,
    ref_date: date,
    is_synthetic_demo: bool = False,
    product_id_by_code: dict[str, str] | None = None,
) -> AuditBatchResult:
    """Executa auditoria determinística completa de Reforma Tributária (IBS/CBS/IS) sobre um lote importado."""
    engine = DeterministicTaxEngine(conn)
    official_catalog = load_official_ibs_cbs_catalog(conn, engine.release.release_id)
    pid_map = product_id_by_code or {}
    audited_items: list[AuditedProductRecord] = []

    for row in preview.accepted_rows:
        prod_input = _row_to_product_input(row)
        eng_res = engine.analyze_product(prod_input, ref_date)
        conf_res = resolve_product_conference(row, eng_res, official_catalog)
        divs = compare_group_b(row, eng_res)
        questions = _build_conditional_questions(row, eng_res)
        snapshot = _build_product_snapshot(row)

        audited_items.append(
            AuditedProductRecord(
                row=row,
                product_id=pid_map.get(row.cod_produto_original),
                engine_result=eng_res,
                conference=conf_res,
                divergences=divs,
                conditional_questions=questions,
                product_snapshot=snapshot,
            )
        )

    inconsistencies = detect_file_inconsistencies(audited_items, preview.rejected_rows)

    return AuditBatchResult(
        file_name=preview.file_name,
        file_sha256=preview.file_sha256,
        template_version=preview.template_version,
        reference_date=ref_date,
        release=engine.release,
        is_synthetic_demo=is_synthetic_demo,
        items=tuple(audited_items),
        rejected_rows=preview.rejected_rows,
        file_inconsistencies=inconsistencies,
    )


def _pick_primary_candidate_summary(
    eng: EngineAnalysisResult,
) -> tuple[str | None, str | None, int | None, str | None]:
    """Seleciona metadados de referência somente quando houver exatamente 1 candidato aceito inequívoco."""
    accepted = [
        c
        for c in eng.classificacoes_candidatas
        if c.critica_tecnica.status == ValidacaoTecnicaReceita.ACEITA
    ]
    if len(accepted) == 1:
        c = accepted[0]
        return c.cst, c.cltr_cd, c.cltr_id, c.tratamento_descricao
    return None, None, None, None


def persist_audit_batch(
    conn: psycopg.Connection,
    *,
    tenant_id: str,
    triggered_by: str,
    import_id: str | None,
    idempotency_key: str,
    batch: AuditBatchResult,
) -> AuditBatchResult:
    """Persiste atomicamente a execução da auditoria em rtc_app (idempotente por tenant_id + idempotency_key)."""
    with conn.cursor() as cur:
        # 1. Idempotência em analysis_runs
        cur.execute(
            """
            SELECT id
            FROM rtc_app.analysis_runs
            WHERE tenant_id = %s
              AND idempotency_key = %s
            LIMIT 1
            """,
            (tenant_id, idempotency_key),
        )
        existing = cur.fetchone()
        if existing is not None:
            return replace(batch, analysis_run_id=str(existing[0]))

        # 2. Resolve product_id dos produtos já promovidos em rtc_app.products
        codes = [it.row.cod_produto_original for it in batch.items]
        db_pid_map: dict[str, str] = {}
        if codes:
            cur.execute(
                """
                SELECT cod_produto_original, id
                FROM rtc_app.products
                WHERE tenant_id = %s
                  AND cod_produto_original = ANY(%s)
                """,
                (tenant_id, codes),
            )
            for cod, pid in cur.fetchall():
                db_pid_map[str(cod)] = str(pid)

        # 3. Cria analysis_run com vínculo explícito à release oficial (reference_release_id)
        run_id = str(uuid.uuid4())
        cur.execute(
            """
            INSERT INTO rtc_app.analysis_runs (
                id, tenant_id, import_id, triggered_by, idempotency_key,
                reference_release_id, reference_date, status,
                ai_enabled, calculator_enabled, summary_metrics, finished_at
            ) VALUES (
                %s, %s, %s, %s, %s,
                %s, %s, 'completed',
                FALSE, FALSE, %s::jsonb, NOW()
            )
            """,
            (
                run_id,
                tenant_id,
                import_id,
                triggered_by,
                idempotency_key,
                batch.release.release_id,
                batch.reference_date,
                json.dumps(batch.summary_metrics, ensure_ascii=False),
            ),
        )

        # 4. Persiste resultados (IBS/CBS/IS), evidências e pendências
        for item in batch.items:
            prod_id = item.product_id or db_pid_map.get(item.row.cod_produto_original)
            if not prod_id:
                raise ValueError(
                    f"Produto '{item.row.cod_produto_original}' não encontrado em rtc_app.products para persistência."
                )

            eng = item.engine_result
            cst_id, cclass_id, cltr_id, trat_desc = _pick_primary_candidate_summary(eng)
            info_faltante = ", ".join(eng.dados_ausentes) if eng.dados_ausentes else None
            snapshot_json = json.dumps(item.product_snapshot, ensure_ascii=False)

            # 4a. Trilha Federal (IBS/CBS)
            ap_fed_id = str(uuid.uuid4())
            cur.execute(
                """
                INSERT INTO rtc_app.analysis_products (
                    id, tenant_id, analysis_run_id, product_id,
                    tributo_analisado, jurisdicao,
                    cst_identificado, cclasstrib_identificado, cltr_id_referencia,
                    tratamento_identificado, status_analise, informacao_faltante,
                    revisao_humana_status, product_snapshot
                ) VALUES (
                    %s, %s, %s, %s,
                    'IBS_CBS', 'FEDERAL',
                    %s, %s, %s,
                    %s, %s, %s,
                    'pendente', %s::jsonb
                )
                """,
                (
                    ap_fed_id,
                    tenant_id,
                    run_id,
                    prod_id,
                    cst_id,
                    cclass_id,
                    cltr_id,
                    trat_desc,
                    eng.resultado_enquadramento.value,
                    info_faltante,
                    snapshot_json,
                ),
            )

            # Evidência da trilha federal (append-only)
            legal_refs = sorted(
                {
                    c.fdlg_texto_curto
                    for c in eng.classificacoes_candidatas
                    if c.fdlg_texto_curto
                }
            )
            cur.execute(
                """
                INSERT INTO rtc_app.evidences (
                    tenant_id, analysis_product_id,
                    source_name, source_version, legal_reference, payload
                ) VALUES (
                    %s, %s,
                    'RFB_CALCULADORA_RTC', %s, %s, %s::jsonb
                )
                """,
                (
                    tenant_id,
                    ap_fed_id,
                    batch.release.source_tag,
                    "; ".join(legal_refs) if legal_refs else "LC 214/2025",
                    json.dumps(
                        {
                            "validacao_tecnica_receita": eng.validacao_tecnica_receita.value,
                            "resultado_enquadramento": eng.resultado_enquadramento.value,
                            "categoria_relatorio": eng.categoria_relatorio.value,
                            "candidatos_count": len(eng.classificacoes_candidatas),
                            "candidatos_cltr_ids": [c.cltr_id for c in eng.classificacoes_candidatas],
                            "divergencias_grupo_b": [d.__dict__ for d in item.divergences],
                            "justificativa_tecnica": eng.justificativa_tecnica,
                        },
                        ensure_ascii=False,
                    ),
                ),
            )

            # 4b. Perguntas condicionais em rtc_app.pendencies
            for q in item.conditional_questions:
                cur.execute(
                    """
                    INSERT INTO rtc_app.pendencies (
                        tenant_id, analysis_run_id, product_id,
                        question_code, question_text, reason, status
                    ) VALUES (%s, %s, %s, %s, %s, %s, 'open')
                    """,
                    (
                        tenant_id,
                        run_id,
                        prod_id,
                        q.question_code,
                        q.question_text,
                        q.reason,
                    ),
                )

    return replace(batch, analysis_run_id=run_id)
