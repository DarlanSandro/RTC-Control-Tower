"""Testes obrigatórios da Etapa 5C.2.1 — Escopo de condições e separação 200038 vs 515001."""

from __future__ import annotations

from datetime import date

import pytest

from rtc_control_tower.engine import (
    ConditionEvaluationState,
    ConditionScope,
    DeterministicTaxEngine,
    OperationalContext,
    ProductInput,
    ResultadoEnquadramento,
    open_readonly_connection,
)


@pytest.fixture(scope="module")
def engine():
    conn = open_readonly_connection()
    try:
        yield DeterministicTaxEngine(conn)
    finally:
        conn.close()


def test_1_200038_product_conditions_satisfied_without_operational_context(engine) -> None:
    """1. 200038 com condições de produto satisfeitas, mas contexto operacional ausente."""
    # Cenário simulado com MAPA declarado como não exigido, SEM nenhum dado operacional do § 2º
    prod = ProductInput(
        cod_produto="5C21-T1",
        descricao_produto="Arroz em grão para ração de aves",
        ncm="10063021",
        finalidade_produto="ALIMENTACAO_ANIMAL",
        destinacao_animal="PRODUCAO_AGROPECUARIA",
        tipo_destinacao_animal="FABRICACAO_RACAO_ANIMAL",
        tipo_dfe_codigo=55,
        contexto_operacional=OperationalContext(
            registro_mapa_exigido=False,
            cenario_simulado_para_teste=True,
        ),
    )
    res = engine.analyze_product(prod, date(2026, 6, 1))
    el = {e.cltr_id: e for e in res.avaliacoes_condicoes_por_classificacao}

    # 200038 (cltr_id=49) NÃO exige dados operacionais do § 2º -> VALIDADO com base em declaração!
    e49 = el[49]
    assert e49.resultado_classificacao == ResultadoEnquadramento.VALIDADO
    scopes_49 = {c.escopo_condicao for c in e49.condicoes_avaliadas}
    assert ConditionScope.FORNECEDOR not in scopes_49
    assert ConditionScope.ADQUIRENTE not in scopes_49
    assert ConditionScope.OPERACAO not in scopes_49


def test_2_515001_without_operational_context_is_pendente_not_divergente(engine) -> None:
    """2. 515001 sem contexto operacional -> PENDENTE (nunca DIVERGENTE)."""
    prod = ProductInput(
        cod_produto="5C21-T2",
        descricao_produto="Arroz em grão para ração de aves",
        ncm="10063021",
        finalidade_produto="ALIMENTACAO_ANIMAL",
        destinacao_animal="PRODUCAO_AGROPECUARIA",
        tipo_dfe_codigo=55,
    )
    res = engine.analyze_product(prod, date(2026, 6, 1))
    el = {e.cltr_id: e for e in res.avaliacoes_condicoes_por_classificacao}
    e98 = el[98]
    assert e98.resultado_classificacao == ResultadoEnquadramento.PENDENTE
    assert e98.condicoes_nao_satisfeitas == 0
    assert len(e98.ramos_alternativos) == 4
    assert all(b.resultado_ramo == ResultadoEnquadramento.PENDENTE for b in e98.ramos_alternativos)


def test_3_515001_with_incomplete_operational_context_remains_pendente(engine) -> None:
    """3. 515001 com contexto operacional incompleto -> PENDENTE."""
    prod = ProductInput(
        cod_produto="5C21-T3",
        descricao_produto="Arroz em grão para ração de aves (cenário simulado incompleto)",
        ncm="10063021",
        finalidade_produto="ALIMENTACAO_ANIMAL",
        destinacao_animal="PRODUCAO_AGROPECUARIA",
        tipo_destinacao_animal="FABRICACAO_RACAO_ANIMAL",
        tipo_dfe_codigo=55,
        contexto_operacional=OperationalContext(
            registro_mapa_exigido=False,
            operacao_importacao=False,
            fornecedor_regime_regular=True,
            adquirente_produtor_rural_nao_contribuinte=True,
            adquirente_direito_credito_presumido_art_168=None,  # faltando art. 168
            cenario_simulado_para_teste=True,
        ),
    )
    res = engine.analyze_product(prod, date(2026, 6, 1))
    el = {e.cltr_id: e for e in res.avaliacoes_condicoes_por_classificacao}
    e98 = el[98]
    assert e98.resultado_classificacao == ResultadoEnquadramento.PENDENTE
    ramo_b = {b.branch_id: b for b in e98.ramos_alternativos}["RAMO_B_I_B"]
    assert ramo_b.resultado_ramo == ResultadoEnquadramento.PENDENTE


def test_4_515001_with_simulated_complete_operational_conditions_is_validado(engine) -> None:
    """4. 515001 com condições operacionais demonstradas (cenário simulado explicitamente identificado)."""
    prod = ProductInput(
        cod_produto="5C21-T4-SIM",
        descricao_produto="Arroz em grão para ração agropecuária (cenário simulado completo)",
        ncm="10063021",
        finalidade_produto="ALIMENTACAO_ANIMAL",
        destinacao_animal="PRODUCAO_AGROPECUARIA",
        tipo_destinacao_animal="FABRICACAO_RACAO_ANIMAL",
        tipo_dfe_codigo=55,
        contexto_operacional=OperationalContext(
            registro_mapa_exigido=True,
            registro_mapa_confirmado=True,
            operacao_importacao=False,
            fornecedor_regime_regular=True,
            adquirente_regime_regular=True,
            encerramento_diferimento_par_5_ocorrido=False,
            cenario_simulado_para_teste=True,
        ),
    )
    res = engine.analyze_product(prod, date(2026, 6, 1))
    el = {e.cltr_id: e for e in res.avaliacoes_condicoes_por_classificacao}
    e98 = el[98]
    assert e98.resultado_classificacao == ResultadoEnquadramento.VALIDADO
    ramo_a = {b.branch_id: b for b in e98.ramos_alternativos}["RAMO_A_I_A"]
    assert ramo_a.resultado_ramo == ResultadoEnquadramento.VALIDADO


def test_5_arroz_animais_domesticos_all_benefits_divergente_but_product_pendente(engine) -> None:
    """5 e 8. Arroz pet: todos os benefícios específicos DIVERGENTE, mas produto consolidado PENDENTE sem 000001."""
    prod = ProductInput(
        cod_produto="5C21-T5",
        descricao_produto="Arroz quebrado para cães e gatos",
        ncm="10063021",
        finalidade_produto="ALIMENTACAO_ANIMAL",
        destinacao_animal="ANIMAIS_DOMESTICOS",
        tipo_dfe_codigo=55,
    )
    res = engine.analyze_product(prod, date(2026, 6, 1))
    d = res.to_dict()
    assert all(
        ev["RESULTADO_CLASSIFICACAO"] == "DIVERGENTE"
        for ev in d["avaliacoes_condicoes_por_classificacao"]
    )
    assert d["RESULTADO_CONSOLIDADO_PRODUTO"] == "PENDENTE"
    assert any("sem atribuição automática de 000001" in p for p in res.pendencias)


def test_6_arroz_alimentacao_animais_producao_separates_200038_and_515001(engine) -> None:
    """6. Arroz para animais de produção: 200038 avalia caput/§1º; 515001 avalia §§2º+."""
    prod = ProductInput(
        cod_produto="5C21-T6",
        descricao_produto="Arroz beneficiado para ração de suínos",
        ncm="10063021",
        finalidade_produto="ALIMENTACAO_ANIMAL",
        destinacao_animal="PRODUCAO_AGROPECUARIA",
        tipo_dfe_codigo=55,
    )
    res = engine.analyze_product(prod, date(2026, 6, 1))
    el = {e.cltr_id: e for e in res.avaliacoes_condicoes_por_classificacao}
    # Sem MAPA nem contexto operacional, ambos ficam PENDENTE mas por motivos/escopos distintos
    assert el[49].resultado_classificacao == ResultadoEnquadramento.PENDENTE
    assert el[98].resultado_classificacao == ResultadoEnquadramento.PENDENTE
    insuf_49 = {c.escopo_condicao for c in el[49].condicoes_avaliadas if c.estado == ConditionEvaluationState.INFORMACAO_INSUFICIENTE}
    assert {ConditionScope.PRODUTO, ConditionScope.REGULATORIO}.issubset(insuf_49)
    assert len(el[98].ramos_alternativos) == 4
    assert all(b.resultado_ramo == ResultadoEnquadramento.PENDENTE for b in el[98].ramos_alternativos)


def test_7_missing_mapa_registration_when_required_keeps_pendente_or_divergente(engine) -> None:
    """7. Ausência de comprovação de registro no MAPA quando exigido."""
    # Exigido mas não comprovado -> PENDENTE
    prod_missing = ProductInput(
        cod_produto="5C21-T7A",
        descricao_produto="Insumo agropecuário com exigência de MAPA sem comprovação",
        ncm="10063021",
        finalidade_produto="ALIMENTACAO_ANIMAL",
        destinacao_animal="PRODUCAO_AGROPECUARIA",
        tipo_dfe_codigo=55,
        contexto_operacional=OperationalContext(
            registro_mapa_exigido=True,
            registro_mapa_confirmado=None,
            cenario_simulado_para_teste=True,
        ),
    )
    res_m = engine.analyze_product(prod_missing, date(2026, 6, 1))
    el_m = {e.cltr_id: e for e in res_m.avaliacoes_condicoes_por_classificacao}
    assert el_m[49].resultado_classificacao == ResultadoEnquadramento.PENDENTE
    assert any(
        c.condition_id == "CONDICAO_REGISTRO_MAPA_REDUCAO_60"
        and c.escopo_condicao == ConditionScope.REGULATORIO
        and c.estado == ConditionEvaluationState.INFORMACAO_INSUFICIENTE
        for c in el_m[49].condicoes_avaliadas
    )

    # Exigido e confirmado como inexistente -> DIVERGENTE
    prod_absent = ProductInput(
        cod_produto="5C21-T7B",
        descricao_produto="Insumo agropecuário sem registro no MAPA",
        ncm="10063021",
        finalidade_produto="ALIMENTACAO_ANIMAL",
        destinacao_animal="PRODUCAO_AGROPECUARIA",
        tipo_dfe_codigo=55,
        contexto_operacional=OperationalContext(
            registro_mapa_exigido=True,
            registro_mapa_confirmado=False,
            cenario_simulado_para_teste=True,
        ),
    )
    res_a = engine.analyze_product(prod_absent, date(2026, 6, 1))
    el_a = {e.cltr_id: e for e in res_a.avaliacoes_condicoes_por_classificacao}
    assert el_a[49].resultado_classificacao == ResultadoEnquadramento.DIVERGENTE
