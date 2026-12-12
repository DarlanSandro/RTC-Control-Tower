"""Avaliação de vínculos NCM_APLICAVEL e EXCECAO_NCM_APLICAVEL sem inferências textuais."""

from __future__ import annotations

from rtc_control_tower.engine.engine_result import (
    NcmLinkEvidence,
    OfficialCritiqueResult,
)
from rtc_control_tower.engine.official_critique import evaluate_official_critique


def matches_prefix(ncm_8d: str, prefix: str) -> bool:
    """Verifica correspondência oficial de prefixo (SUBSTRING(:ncm, 1, LENGTH(prefix)))."""
    if not ncm_8d or not prefix or len(prefix) > len(ncm_8d):
        return False
    return ncm_8d.startswith(prefix)


def compute_aes_predicates(
    ncm_8d: str,
    links_covering_ncm: tuple[NcmLinkEvidence, ...] | list[NcmLinkEvidence],
) -> tuple[bool, bool, bool]:
    """Calcula os predicados (A, E, S) a partir dos vínculos vigentes que cobrem o NCM.

    - A: existe ao menos um vínculo vigente em NCM_APLICAVEL cobrindo ncm_8d.
    - E: existe ao menos uma exceção vigente ligada a um vínculo que cobre ncm_8d
         cujo prefixo encm_ncm_cd também cobre ncm_8d.
    - S: existe ao menos um vínculo vigente cobrindo ncm_8d que NÃO possui nenhuma
         exceção vigente associada a ele (fiel a NcmAplicavelRepository.temNcmAplicavelSemExcecao).
    """
    A = len(links_covering_ncm) > 0
    E = False
    S = False
    for link in links_covering_ncm:
        if len(link.excecoes_vigentes) == 0:
            S = True
        for exc in link.excecoes_vigentes:
            if exc.cobre_ncm_consultado or matches_prefix(ncm_8d, exc.encm_ncm_cd):
                E = True
    return (A, E, S)


def evaluate_classification_exceptions(
    *,
    ncm_8d: str | None,
    tem_regras_ncm_na_classificacao: bool,
    links_covering_ncm: tuple[NcmLinkEvidence, ...] | list[NcmLinkEvidence],
) -> OfficialCritiqueResult:
    """Avalia exceções de uma classificação e executa a crítica oficial A/E/S."""
    if not ncm_8d or len(ncm_8d) != 8 or not ncm_8d.isdigit():
        return evaluate_official_critique(
            ncm_8d=ncm_8d,
            tem_regras_ncm_na_classificacao=tem_regras_ncm_na_classificacao,
            predicado_A=False,
            predicado_E=False,
            predicado_S=False,
        )

    A, E, S = compute_aes_predicates(ncm_8d, links_covering_ncm)
    return evaluate_official_critique(
        ncm_8d=ncm_8d,
        tem_regras_ncm_na_classificacao=tem_regras_ncm_na_classificacao,
        predicado_A=A,
        predicado_E=E,
        predicado_S=S,
    )
