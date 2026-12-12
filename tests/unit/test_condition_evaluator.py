"""Testes unitários do avaliador determinístico de condições legais (Etapa 5C.2)."""

from __future__ import annotations

from datetime import date

from rtc_control_tower.engine import (
    CandidateClassification,
    CategoriaRelatorio,
    ConditionEvaluationState,
    OfficialCritiqueResult,
    OrigemInformacaoFinalidade,
    ProductInput,
    ResultadoEnquadramento,
    StatusVerificacaoFinalidade,
    ValidacaoTecnicaReceita,
    evaluate_candidate_conditions,
    validate_product_input,
)
from rtc_control_tower.engine.engine_result import AnnexEvidence


def _make_candidate(
    *,
    cltr_id: int,
    cltr_cd: str,
    cst: str = "200",
    anexos: tuple[AnnexEvidence, ...] = (),
    critique_status: ValidacaoTecnicaReceita = ValidacaoTecnicaReceita.ACEITA,
    dfes: tuple[str, ...] = ("NF-e (55)", "NFC-e (65)"),
    trtr_id: int = 9,
    eh_sim: bool = False,
) -> CandidateClassification:
    return CandidateClassification(
        cltr_id=cltr_id,
        cltr_cd=cltr_cd,
        cltr_descricao=f"Classificação {cltr_cd}",
        sitr_id=4,
        cst=cst,
        cst_descricao="Alíquota reduzida",
        tributos=("CBS", "IBSUF", "IBSMun"),
        trtr_id=trtr_id,
        tratamento_descricao="Alíquota fixa fictícia" if eh_sim else "Alíquota zero",
        eh_simulacao_trtr_43=eh_sim,
        fdlg_id=cltr_id,
        fdlg_texto_curto="Art. 125",
        fdlg_referencia_normativa="LC 214/2025",
        tmes_id=None,
        tomador_especifico=None,
        possui_restricao_ncm_aplicavel=True,
        vinculos_ncm=(),
        anexos=anexos,
        excecoes=(),
        percentuais_reducao={"CBS": "100.0000"},
        dfes_compativeis=dfes,
        critica_tecnica=OfficialCritiqueResult(
            status=critique_status,
            tem_regras_ncm_na_classificacao=True,
            predicado_A_tem_ncm_aplicavel=True,
            predicado_E_tem_excecao_ncm_aplicavel=False,
            predicado_S_tem_ncm_aplicavel_sem_excecao=True,
            justificativa="Teste unitário",
        ),
    )


def test_unknown_condition_never_produces_validado_nor_divergente() -> None:
    cand = _make_candidate(
        cltr_id=14,
        cltr_cd="200003",
        anexos=(AnnexEvidence(1, "I", "1", "Arroz..."),),
    )
    prod = ProductInput("P1", "Arroz 5kg", "10063021", tipo_dfe_codigo=55)
    val = validate_product_input(prod)
    elig = evaluate_candidate_conditions(cand, prod, val, date(2026, 6, 1))

    assert elig.validacao_tecnica_receita == ValidacaoTecnicaReceita.ACEITA
    assert elig.resultado_classificacao == ResultadoEnquadramento.PENDENTE
    assert elig.condicoes_insuficientes >= 1
    assert elig.condicoes_nao_satisfeitas == 0


def test_free_text_never_treated_as_legal_proof_in_horticola() -> None:
    cand = _make_candidate(
        cltr_id=25,
        cltr_cd="200014",
        anexos=(AnnexEvidence(725, "XV", "2", "Hortícolas exceto cogumelos e trufas"),),
    )
    prod = ProductInput(
        "H1",
        "Brócolis congelado",
        "07108000",
        finalidade_produto="ALIMENTACAO_HUMANA",
        caracteristicas_complementares="Não é cogumelo nem trufa",
        tipo_dfe_codigo=55,
    )
    val = validate_product_input(prod)
    elig = evaluate_candidate_conditions(cand, prod, val, date(2026, 6, 1))

    assert elig.validacao_tecnica_receita == ValidacaoTecnicaReceita.ACEITA
    assert elig.resultado_classificacao == ResultadoEnquadramento.PENDENTE
    assert any(
        c.condition_id == "CLTR25-EXCLUSAO-COGUMELOS-TRUFAS"
        and c.estado == ConditionEvaluationState.INFORMACAO_INSUFICIENTE
        and c.origem_informacao == "TEXTO_LIVRE_NAO_PROBATORIO"
        for c in elig.condicoes_avaliadas
    )


def test_unmet_mandatory_condition_produces_divergente() -> None:
    cand = _make_candidate(
        cltr_id=14,
        cltr_cd="200003",
        anexos=(AnnexEvidence(1, "I", "1", "Arroz..."),),
    )
    prod = ProductInput(
        "P2",
        "Arroz pet",
        "10063021",
        finalidade_produto="ALIMENTACAO_ANIMAL",
        destinacao_animal="ANIMAIS_DOMESTICOS",
        tipo_dfe_codigo=55,
    )
    val = validate_product_input(prod)
    elig = evaluate_candidate_conditions(cand, prod, val, date(2026, 6, 1))

    assert elig.validacao_tecnica_receita == ValidacaoTecnicaReceita.ACEITA
    assert elig.resultado_classificacao == ResultadoEnquadramento.DIVERGENTE
    assert elig.condicoes_nao_satisfeitas == 1


def test_unimplemented_condition_produces_pendente_and_preserves_provenance_on_validado() -> None:
    # Regra não implementada -> PENDENTE
    cand_unimpl = _make_candidate(cltr_id=42, cltr_cd="200031")
    prod_ok = ProductInput(
        "P3",
        "Dispositivo acessibilidade",
        "85171300",
        finalidade_produto="OUTRO",
        tipo_dfe_codigo=55,
    )
    elig_unimpl = evaluate_candidate_conditions(
        cand_unimpl, prod_ok, validate_product_input(prod_ok), date(2026, 6, 1)
    )
    assert elig_unimpl.resultado_classificacao == ResultadoEnquadramento.PENDENTE
    assert elig_unimpl.condicoes_nao_implementadas == 1

    # Todas satisfeitas com declaração do usuário -> VALIDADO_COM_BASE_DECLARACAO
    cand_arroz = _make_candidate(
        cltr_id=14,
        cltr_cd="200003",
        anexos=(AnnexEvidence(1, "I", "1", "Arroz..."),),
    )
    prod_arroz = ProductInput(
        "P4",
        "Arroz tipo 1",
        "10063021",
        finalidade_produto="ALIMENTACAO_HUMANA",
        tipo_dfe_codigo=55,
    )
    elig_decl = evaluate_candidate_conditions(
        cand_arroz, prod_arroz, validate_product_input(prod_arroz), date(2026, 6, 1)
    )
    assert elig_decl.resultado_classificacao == ResultadoEnquadramento.VALIDADO
    assert elig_decl.categoria_relatorio == CategoriaRelatorio.VALIDADO_COM_BASE_DECLARACAO

    # Com evidência documental -> VALIDADO_COM_EVIDENCIA_DOCUMENTAL
    prod_doc = ProductInput(
        "P4-DOC",
        "Arroz tipo 1",
        "10063021",
        finalidade_produto="ALIMENTACAO_HUMANA",
        origem_informacao_finalidade=OrigemInformacaoFinalidade.DOCUMENTO,
        status_verificacao_finalidade=StatusVerificacaoFinalidade.VERIFICADA_DOCUMENTALMENTE,
        tipo_dfe_codigo=55,
    )
    elig_doc = evaluate_candidate_conditions(
        cand_arroz, prod_doc, validate_product_input(prod_doc), date(2026, 6, 1)
    )
    assert elig_doc.resultado_classificacao == ResultadoEnquadramento.VALIDADO
    assert elig_doc.categoria_relatorio == CategoriaRelatorio.VALIDADO_COM_EVIDENCIA_DOCUMENTAL


def test_simulation_trtr_43_and_2027_not_covered() -> None:
    cand_sim = _make_candidate(cltr_id=67, cltr_cd="221001", cst="221", trtr_id=43, eh_sim=True)
    prod = ProductInput("SIM", "Locação", "10063021", tipo_dfe_codigo=55)
    elig_sim = evaluate_candidate_conditions(
        cand_sim, prod, validate_product_input(prod), date(2026, 6, 1)
    )
    assert elig_sim.resultado_classificacao == ResultadoEnquadramento.SIMULACAO

    cand_arroz = _make_candidate(
        cltr_id=14,
        cltr_cd="200003",
        anexos=(AnnexEvidence(1, "I", "1", "Arroz..."),),
    )
    elig_2027 = evaluate_candidate_conditions(
        cand_arroz, prod, validate_product_input(prod), date(2027, 2, 2)
    )
    assert elig_2027.resultado_classificacao == ResultadoEnquadramento.NAO_COBERTO_PELA_BASE
