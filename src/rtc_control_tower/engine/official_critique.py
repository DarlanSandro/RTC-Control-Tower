"""Implementação fiel da tabela-verdade A/E/S de NcmAplicavelService.criticar()."""

from __future__ import annotations

from rtc_control_tower.engine.engine_result import (
    OfficialCritiqueResult,
    ValidacaoTecnicaReceita,
)


def evaluate_official_critique(
    *,
    ncm_8d: str | None,
    tem_regras_ncm_na_classificacao: bool,
    predicado_A: bool,
    predicado_E: bool,
    predicado_S: bool,
) -> OfficialCritiqueResult:
    """Reproduz exatamente a lógica oficial de NcmAplicavelService.criticar().

    Regras comprovadas no código Java oficial (release 1.7.3):
    1. Sem NCM válido de 8 dígitos -> NAO_EXECUTADA.
    2. Se a classificação não possui linhas vigentes em NCM_APLICAVEL
       (!repository.tem(cltr_id, data)) -> ACEITA sem crítica de NCM
       (não implica enquadramento automático).
    3. Caso possua linhas vigentes em NCM_APLICAVEL:
       - Rejeita se (!A) ou (E && !S) -> REJEITADA.
       - Caso contrário -> ACEITA.
    """
    if not ncm_8d or len(ncm_8d) != 8 or not ncm_8d.isdigit():
        return OfficialCritiqueResult(
            status=ValidacaoTecnicaReceita.NAO_EXECUTADA,
            tem_regras_ncm_na_classificacao=tem_regras_ncm_na_classificacao,
            predicado_A_tem_ncm_aplicavel=None,
            predicado_E_tem_excecao_ncm_aplicavel=None,
            predicado_S_tem_ncm_aplicavel_sem_excecao=None,
            justificativa="Crítica técnica não executada: NCM completo de 8 dígitos não disponível.",
        )

    if not tem_regras_ncm_na_classificacao:
        return OfficialCritiqueResult(
            status=ValidacaoTecnicaReceita.ACEITA,
            tem_regras_ncm_na_classificacao=False,
            predicado_A_tem_ncm_aplicavel=False,
            predicado_E_tem_excecao_ncm_aplicavel=False,
            predicado_S_tem_ncm_aplicavel_sem_excecao=False,
            justificativa=(
                "Classificação sem registros vigentes em NCM_APLICAVEL: "
                "NcmAplicavelService aceita qualquer NCM sem crítica técnica "
                "(não implica enquadramento automático)."
            ),
        )

    rejeitada = (not predicado_A) or (predicado_E and not predicado_S)
    if rejeitada:
        motivo = (
            "A=False: nenhum prefixo vigente em NCM_APLICAVEL cobre o NCM."
            if not predicado_A
            else "A=True, E=True, S=False: NCM alcançado por exceção vigente sem vínculo alternativo sem exceção."
        )
        return OfficialCritiqueResult(
            status=ValidacaoTecnicaReceita.REJEITADA,
            tem_regras_ncm_na_classificacao=True,
            predicado_A_tem_ncm_aplicavel=predicado_A,
            predicado_E_tem_excecao_ncm_aplicavel=predicado_E,
            predicado_S_tem_ncm_aplicavel_sem_excecao=predicado_S,
            justificativa=f"Rejeitada pela crítica oficial A/E/S ({motivo}).",
        )

    motivo_aceite = (
        "A=True, E=True, S=True: embora haja exceção em vínculo genérico, existe vínculo vigente sem exceção cobrindo o NCM."
        if predicado_E
        else "A=True, E=False, S=True: vínculo vigente em NCM_APLICAVEL cobre o NCM sem exceção aplicável."
    )
    return OfficialCritiqueResult(
        status=ValidacaoTecnicaReceita.ACEITA,
        tem_regras_ncm_na_classificacao=True,
        predicado_A_tem_ncm_aplicavel=predicado_A,
        predicado_E_tem_excecao_ncm_aplicavel=predicado_E,
        predicado_S_tem_ncm_aplicavel_sem_excecao=predicado_S,
        justificativa=f"Aceita pela crítica oficial A/E/S ({motivo_aceite}).",
    )
