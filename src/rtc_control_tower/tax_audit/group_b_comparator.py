"""Comparador do Grupo B (dados tributários atuais do cliente) contra a análise oficial IBS/CBS."""

from __future__ import annotations

from rtc_control_tower.engine.engine_result import (
    EngineAnalysisResult,
    ValidacaoTecnicaReceita,
)
from rtc_control_tower.ingestion.models import ParsedProductRow
from rtc_control_tower.ingestion.normalizers import parse_tax_rate_string
from rtc_control_tower.tax_audit.models import GroupBDivergence


def compare_group_b(
    row: ParsedProductRow,
    engine_result: EngineAnalysisResult,
) -> tuple[GroupBDivergence, ...]:
    """Compara os campos opcionais do Grupo B com os candidatos oficiais encontrados.

    Regras obrigatórias:
    - Grupo B vazio nunca gera erro nem bloqueio.
    - Grupo B é estritamente comparativo e nunca determina sozinho o tratamento novo.
    - Nunca transpor alíquota/CST de ICMS estadual para IBS/CBS.
    """
    gb = row.group_b_payload
    if not gb:
        return ()

    divergences: list[GroupBDivergence] = []
    cod = row.cod_produto_original

    accepted_candidates = [
        c
        for c in engine_result.classificacoes_candidatas
        if c.critica_tecnica.status == ValidacaoTecnicaReceita.ACEITA
    ]
    unlinked_codes = {
        u.cltr_cd for u in engine_result.classificacoes_sem_vinculo_ncm_aplicavel
    }
    accepted_codes = {c.cltr_cd for c in accepted_candidates}
    accepted_csts = {c.cst for c in accepted_candidates}

    # 1. Comparação de CCLASS_TRIB_ATUAL (IBS/CBS)
    cclass_atual = gb.get("CCLASS_TRIB_ATUAL")
    if cclass_atual:
        cclass_clean = cclass_atual.strip()
        if accepted_candidates and cclass_clean == "000001":
            divergences.append(
                GroupBDivergence(
                    cod_produto=cod,
                    tributo="IBS_CBS",
                    campo_grupo_b="CCLASS_TRIB_ATUAL",
                    valor_informado_cliente=cclass_clean,
                    valor_referencia_ou_esperado=", ".join(sorted(accepted_codes)),
                    severidade="media",
                    motivo=(
                        f"Produto cadastrado com tributação integral ('000001'), mas o NCM "
                        f"{row.ncm_normalizado or 'não informado'} possui benefício(s) específico(s) "
                        f"aceito(s) na base oficial ({', '.join(sorted(accepted_codes))}). "
                        "Verificar se a finalidade/descrição atende às condições do anexo."
                    ),
                )
            )
        elif accepted_candidates and cclass_clean not in accepted_codes and cclass_clean not in unlinked_codes:
            divergences.append(
                GroupBDivergence(
                    cod_produto=cod,
                    tributo="IBS_CBS",
                    campo_grupo_b="CCLASS_TRIB_ATUAL",
                    valor_informado_cliente=cclass_clean,
                    valor_referencia_ou_esperado=", ".join(sorted(accepted_codes)),
                    severidade="alta",
                    motivo=(
                        f"cClassTrib atual '{cclass_clean}' não corresponde às classificações aceitas "
                        f"na crítica técnica oficial para o NCM {row.ncm_normalizado or 'não informado'} "
                        f"nem às classificações vigentes sem vínculo específico na release {engine_result.release.source_tag}."
                    ),
                )
            )
        elif not accepted_candidates and cclass_clean not in unlinked_codes:
            divergences.append(
                GroupBDivergence(
                    cod_produto=cod,
                    tributo="IBS_CBS",
                    campo_grupo_b="CCLASS_TRIB_ATUAL",
                    valor_informado_cliente=cclass_clean,
                    valor_referencia_ou_esperado="Sem benefício específico para este NCM (avaliar 000001 ou correção do NCM)",
                    severidade="alta",
                    motivo=(
                        f"cClassTrib atual '{cclass_clean}' não é aceito pela crítica técnica oficial "
                        f"para o NCM {row.ncm_normalizado or 'não informado'} na release {engine_result.release.source_tag}."
                    ),
                )
            )

    # 2. Comparação de CST_IBS_CBS_ATUAL
    cst_atual = gb.get("CST_IBS_CBS_ATUAL")
    if cst_atual:
        cst_clean = cst_atual.strip()
        unlinked_csts = {
            u.cltr_cd[:3]
            for u in engine_result.classificacoes_sem_vinculo_ncm_aplicavel
            if len(u.cltr_cd) >= 3
        }
        if accepted_csts and cst_clean not in accepted_csts and cst_clean not in unlinked_csts:
            divergences.append(
                GroupBDivergence(
                    cod_produto=cod,
                    tributo="IBS_CBS",
                    campo_grupo_b="CST_IBS_CBS_ATUAL",
                    valor_informado_cliente=cst_clean,
                    valor_referencia_ou_esperado=", ".join(sorted(accepted_csts)),
                    severidade="alta",
                    motivo=(
                        f"CST IBS/CBS atual '{cst_clean}' diverge dos CSTs vigentes compatíveis "
                        f"com os candidatos oficiais encontrados ({', '.join(sorted(accepted_csts))})."
                    ),
                )
            )

    # 3. Validação de formato de alíquotas federais (PIS / COFINS) quando informadas no Grupo B
    for rate_field, tributo_label in (
        ("ALIQUOTA_PIS", "PIS_COFINS"),
        ("ALIQUOTA_COFINS", "PIS_COFINS"),
    ):
        raw_rate = gb.get(rate_field)
        if raw_rate is not None:
            _, ok = parse_tax_rate_string(raw_rate)
            if not ok:
                divergences.append(
                    GroupBDivergence(
                        cod_produto=cod,
                        tributo=tributo_label,
                        campo_grupo_b=rate_field,
                        valor_informado_cliente=raw_rate,
                        valor_referencia_ou_esperado="Percentual numérico entre 0 e 100 (ex.: 18,00)",
                        severidade="media",
                        motivo=(
                            f"Valor '{raw_rate}' em {rate_field} possui formato ambíguo; "
                            "não foi convertido silenciosamente."
                        ),
                    )
                )

    return tuple(divergences)
