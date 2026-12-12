"""Testes da Etapa 5C.2.3 — Refinamento das Condições Regulatórias e Ciclo de Vida do Diferimento.

Cobre integralmente os 9 cenários obrigatórios da Seção 4 da Etapa 5C.2.3:
1. 200038 com registro MAPA exigido e confirmado.
2. 200038 com registro MAPA não exigido.
3. 200038 com exigibilidade de registro MAPA não informada.
4. 515001 sem informação de MAPA (não bloqueia o diferimento automaticamente).
5. 515001 com elegibilidade operacional atendida (ELEGIVEL / ATIVO).
6. Ramo A encerrado por ausência de documento fiscal (Art. 138, § 5º, II -> ENCERRADO).
7. Ramo A encerrado por operação posterior não alcançada pelo diferimento (Art. 138, § 5º, I -> ENCERRADO).
8. Ramo B encerrado por redução de créditos presumidos (Art. 138, § 9º, I -> ENCERRADO, com nota de veto do § 9º, II).
9. Análise cadastral sem informações operacionais -> STATUS_DIFERIMENTO = NAO_AVALIADO.

Todos os cenários operacionais são sintéticos (cenario_simulado_para_teste=True)
e executam exclusivamente consultas read-only contra o PostgreSQL local (release 1.7.3).
"""

from __future__ import annotations

from datetime import date

import pytest

from rtc_control_tower.engine import (
    ConditionEvaluationState,
    ConditionScope,
    DeferralStatus,
    DeterministicTaxEngine,
    OperationalContext,
    OrigemInformacaoFinalidade,
    ProductInput,
    ResultadoEnquadramento,
    StatusVerificacaoFinalidade,
    open_readonly_connection,
)


@pytest.fixture(scope="module")
def engine():
    conn = open_readonly_connection()
    try:
        yield DeterministicTaxEngine(conn)
    finally:
        conn.close()


def test_1_200038_mapa_required_and_confirmed(engine) -> None:
    """1. 200038 (CLTR_ID=49) com registro MAPA exigido e confirmado -> VALIDADO."""
    prod = ProductInput(
        cod_produto="5C23-T1",
        descricao_produto="Arroz em grão para ração animal agropecuária com MAPA confirmado",
        ncm="10063021",
        finalidade_produto="ALIMENTACAO_ANIMAL",
        destinacao_animal="PRODUCAO_AGROPECUARIA",
        tipo_destinacao_animal="FABRICACAO_RACAO_ANIMAL",
        origem_informacao_finalidade=OrigemInformacaoFinalidade.DOCUMENTO,
        status_verificacao_finalidade=StatusVerificacaoFinalidade.VERIFICADA_DOCUMENTALMENTE,
        tipo_dfe_codigo=55,
        contexto_operacional=OperationalContext(
            registro_mapa_exigido=True,
            registro_mapa_confirmado=True,
            cenario_simulado_para_teste=True,
        ),
    )
    res = engine.analyze_product(prod, date(2026, 6, 1))
    el_by_id = {e.cltr_id: e for e in res.avaliacoes_condicoes_por_classificacao}
    e49 = el_by_id[49]

    assert e49.resultado_classificacao == ResultadoEnquadramento.VALIDADO
    assert e49.ciclo_vida_diferimento is None
    assert any(
        c.condition_id == "CONDICAO_REGISTRO_MAPA_REDUCAO_60"
        and c.escopo_condicao == ConditionScope.REGULATORIO
        and c.estado == ConditionEvaluationState.SATISFEITA
        for c in e49.condicoes_avaliadas
    )


def test_2_200038_mapa_not_required(engine) -> None:
    """2. 200038 (CLTR_ID=49) quando o registro MAPA não é exigido -> NAO_APLICAVEL / VALIDADO."""
    prod = ProductInput(
        cod_produto="5C23-T2",
        descricao_produto="Semente/cereal para alimentação direta animal sem exigência de MAPA",
        ncm="10063021",
        finalidade_produto="ALIMENTACAO_ANIMAL",
        destinacao_animal="PRODUCAO_AGROPECUARIA",
        tipo_destinacao_animal="ALIMENTACAO_DIRETA_ANIMAL",
        origem_informacao_finalidade=OrigemInformacaoFinalidade.DOCUMENTO,
        status_verificacao_finalidade=StatusVerificacaoFinalidade.VERIFICADA_DOCUMENTALMENTE,
        tipo_dfe_codigo=55,
        contexto_operacional=OperationalContext(
            registro_mapa_exigido=False,
            cenario_simulado_para_teste=True,
        ),
    )
    res = engine.analyze_product(prod, date(2026, 6, 1))
    el_by_id = {e.cltr_id: e for e in res.avaliacoes_condicoes_por_classificacao}
    e49 = el_by_id[49]

    assert e49.resultado_classificacao == ResultadoEnquadramento.VALIDADO
    assert any(
        c.condition_id == "CONDICAO_REGISTRO_MAPA_REDUCAO_60"
        and c.escopo_condicao == ConditionScope.REGULATORIO
        and c.estado == ConditionEvaluationState.NAO_APLICAVEL
        for c in e49.condicoes_avaliadas
    )


def test_3_200038_mapa_requirement_undetermined(engine) -> None:
    """3. 200038 (CLTR_ID=49) com exigibilidade de MAPA não informada -> INFORMACAO_INSUFICIENTE / PENDENTE."""
    prod = ProductInput(
        cod_produto="5C23-T3",
        descricao_produto="Cereal para ração animal sem definição de exigência MAPA",
        ncm="10063021",
        finalidade_produto="ALIMENTACAO_ANIMAL",
        destinacao_animal="PRODUCAO_AGROPECUARIA",
        tipo_destinacao_animal="FABRICACAO_RACAO_ANIMAL",
        origem_informacao_finalidade=OrigemInformacaoFinalidade.DOCUMENTO,
        status_verificacao_finalidade=StatusVerificacaoFinalidade.VERIFICADA_DOCUMENTALMENTE,
        tipo_dfe_codigo=55,
        contexto_operacional=OperationalContext(
            registro_mapa_exigido=None,
            cenario_simulado_para_teste=True,
        ),
    )
    res = engine.analyze_product(prod, date(2026, 6, 1))
    el_by_id = {e.cltr_id: e for e in res.avaliacoes_condicoes_por_classificacao}
    e49 = el_by_id[49]

    assert e49.resultado_classificacao == ResultadoEnquadramento.PENDENTE
    assert any(
        c.condition_id == "CONDICAO_REGISTRO_MAPA_REDUCAO_60"
        and c.escopo_condicao == ConditionScope.REGULATORIO
        and c.estado == ConditionEvaluationState.INFORMACAO_INSUFICIENTE
        for c in e49.condicoes_avaliadas
    )


def test_4_515001_without_mapa_info_does_not_block_deferral(engine) -> None:
    """4. 515001 (CLTR_ID=98) sem informação de MAPA não deve bloquear elegibilidade do diferimento."""
    prod = ProductInput(
        cod_produto="5C23-T4",
        descricao_produto="Insumo agropecuário (Ramo A) sem informação de registro MAPA",
        ncm="10063021",
        finalidade_produto="ALIMENTACAO_ANIMAL",
        destinacao_animal="PRODUCAO_AGROPECUARIA",
        tipo_destinacao_animal="ALIMENTACAO_DIRETA_ANIMAL",
        origem_informacao_finalidade=OrigemInformacaoFinalidade.DOCUMENTO,
        status_verificacao_finalidade=StatusVerificacaoFinalidade.VERIFICADA_DOCUMENTALMENTE,
        tipo_dfe_codigo=55,
        contexto_operacional=OperationalContext(
            operacao_importacao=False,
            fornecedor_regime_regular=True,
            adquirente_regime_regular=True,
            operacao_sem_documento_fiscal=False,
            operacao_posterior_nao_diferida=False,
            encerramento_diferimento_par_5_ocorrido=False,
            # MAPA propositalmente não informado
            registro_mapa_exigido=None,
            registro_mapa_confirmado=None,
            cenario_simulado_para_teste=True,
        ),
    )
    res = engine.analyze_product(prod, date(2026, 6, 1))
    el_by_id = {e.cltr_id: e for e in res.avaliacoes_condicoes_por_classificacao}
    e98 = el_by_id[98]

    assert e98.resultado_classificacao == ResultadoEnquadramento.VALIDADO
    assert any(
        c.condition_id == "CONDICAO_REGULATORIA_DIFERIMENTO"
        and c.escopo_condicao == ConditionScope.REGULATORIO
        and c.estado == ConditionEvaluationState.NAO_APLICAVEL
        for c in e98.condicoes_avaliadas
    )
    assert e98.ciclo_vida_diferimento is not None
    assert e98.ciclo_vida_diferimento.elegibilidade_diferimento == ConditionEvaluationState.SATISFEITA
    assert e98.ciclo_vida_diferimento.status_diferimento == DeferralStatus.ATIVO


def test_5_515001_operational_eligibility_satisfied_elegivel_and_ativo(engine) -> None:
    """5. 515001 com elegibilidade operacional atendida: ELEGIVEL (sem confirmação de manutenção) e ATIVO (com confirmação)."""
    # 5a: Elegibilidade do Ramo A atendida, mas sem informação sobre eventos de encerramento -> ELEGIVEL
    prod_elegivel = ProductInput(
        cod_produto="5C23-T5A",
        descricao_produto="Insumo agropecuário Ramo A elegível sem dados de encerramento",
        ncm="10063021",
        finalidade_produto="ALIMENTACAO_ANIMAL",
        destinacao_animal="PRODUCAO_AGROPECUARIA",
        tipo_destinacao_animal="FABRICACAO_RACAO_ANIMAL",
        origem_informacao_finalidade=OrigemInformacaoFinalidade.DOCUMENTO,
        status_verificacao_finalidade=StatusVerificacaoFinalidade.VERIFICADA_DOCUMENTALMENTE,
        tipo_dfe_codigo=55,
        contexto_operacional=OperationalContext(
            operacao_importacao=False,
            fornecedor_regime_regular=True,
            adquirente_regime_regular=True,
            operacao_sem_documento_fiscal=None,
            operacao_posterior_nao_diferida=None,
            cenario_simulado_para_teste=True,
        ),
    )
    res_el = engine.analyze_product(prod_elegivel, date(2026, 6, 1))
    e98_el = {e.cltr_id: e for e in res_el.avaliacoes_condicoes_por_classificacao}[98]
    assert e98_el.ciclo_vida_diferimento is not None
    assert e98_el.ciclo_vida_diferimento.elegibilidade_diferimento == ConditionEvaluationState.SATISFEITA
    assert e98_el.ciclo_vida_diferimento.manutencao_diferimento == ConditionEvaluationState.INFORMACAO_INSUFICIENTE
    assert e98_el.ciclo_vida_diferimento.evento_encerramento_diferimento is None
    assert e98_el.ciclo_vida_diferimento.status_diferimento == DeferralStatus.ELEGIVEL
    assert e98_el.ciclo_vida_diferimento.ramo_aplicavel == "RAMO_A_I_A"

    # 5b: Elegibilidade + manutenção confirmadas -> ATIVO
    prod_ativo = ProductInput(
        cod_produto="5C23-T5B",
        descricao_produto="Insumo agropecuário Ramo C (importação por regular) ativo",
        ncm="10063021",
        finalidade_produto="ALIMENTACAO_ANIMAL",
        destinacao_animal="PRODUCAO_AGROPECUARIA",
        tipo_destinacao_animal="ALIMENTACAO_DIRETA_ANIMAL",
        origem_informacao_finalidade=OrigemInformacaoFinalidade.DOCUMENTO,
        status_verificacao_finalidade=StatusVerificacaoFinalidade.VERIFICADA_DOCUMENTALMENTE,
        tipo_dfe_codigo=55,
        contexto_operacional=OperationalContext(
            operacao_importacao=True,
            adquirente_regime_regular=True,
            operacao_sem_documento_fiscal=False,
            operacao_posterior_nao_diferida=False,
            encerramento_diferimento_par_5_ocorrido=False,
            cenario_simulado_para_teste=True,
        ),
    )
    res_at = engine.analyze_product(prod_ativo, date(2026, 6, 1))
    e98_at = {e.cltr_id: e for e in res_at.avaliacoes_condicoes_por_classificacao}[98]
    assert e98_at.ciclo_vida_diferimento is not None
    assert e98_at.ciclo_vida_diferimento.elegibilidade_diferimento == ConditionEvaluationState.SATISFEITA
    assert e98_at.ciclo_vida_diferimento.manutencao_diferimento == ConditionEvaluationState.SATISFEITA
    assert e98_at.ciclo_vida_diferimento.evento_encerramento_diferimento is None
    assert e98_at.ciclo_vida_diferimento.status_diferimento == DeferralStatus.ATIVO
    assert e98_at.resultado_classificacao == ResultadoEnquadramento.VALIDADO


def test_6_branch_a_terminated_by_missing_fiscal_document(engine) -> None:
    """6. Ramo A encerrado por ausência de documento fiscal (Art. 138, § 5º, II) -> ENCERRADO."""
    prod = ProductInput(
        cod_produto="5C23-T6",
        descricao_produto="Insumo agropecuário Ramo A sem documento fiscal (§ 5º, II)",
        ncm="10063021",
        finalidade_produto="ALIMENTACAO_ANIMAL",
        destinacao_animal="PRODUCAO_AGROPECUARIA",
        tipo_destinacao_animal="FABRICACAO_RACAO_ANIMAL",
        origem_informacao_finalidade=OrigemInformacaoFinalidade.DOCUMENTO,
        status_verificacao_finalidade=StatusVerificacaoFinalidade.VERIFICADA_DOCUMENTALMENTE,
        tipo_dfe_codigo=55,
        contexto_operacional=OperationalContext(
            operacao_importacao=False,
            fornecedor_regime_regular=True,
            adquirente_regime_regular=True,
            operacao_sem_documento_fiscal=True,
            operacao_posterior_nao_diferida=False,
            cenario_simulado_para_teste=True,
        ),
    )
    res = engine.analyze_product(prod, date(2026, 6, 1))
    e98 = {e.cltr_id: e for e in res.avaliacoes_condicoes_por_classificacao}[98]

    assert e98.ciclo_vida_diferimento is not None
    assert e98.ciclo_vida_diferimento.elegibilidade_diferimento == ConditionEvaluationState.SATISFEITA
    assert e98.ciclo_vida_diferimento.manutencao_diferimento == ConditionEvaluationState.NAO_SATISFEITA
    assert (
        e98.ciclo_vida_diferimento.evento_encerramento_diferimento
        == "ART_138_PAR_5_INC_II_OPERACAO_SEM_DOCUMENTO_FISCAL"
    )
    assert e98.ciclo_vida_diferimento.status_diferimento == DeferralStatus.ENCERRADO
    assert e98.resultado_classificacao == ResultadoEnquadramento.DIVERGENTE

    # Verifica serialização explícita dos 4 campos de ciclo de vida no to_dict()
    serialized = res.to_dict()
    item98 = next(
        x for x in serialized["avaliacoes_condicoes_por_classificacao"] if x["cltr_id"] == 98
    )
    assert item98["ELEGIBILIDADE_DIFERIMENTO"] == "SATISFEITA"
    assert item98["MANUTENCAO_DIFERIMENTO"] == "NAO_SATISFEITA"
    assert (
        item98["EVENTO_ENCERRAMENTO_DIFERIMENTO"]
        == "ART_138_PAR_5_INC_II_OPERACAO_SEM_DOCUMENTO_FISCAL"
    )
    assert item98["STATUS_DIFERIMENTO"] == "ENCERRADO"


def test_7_branch_a_terminated_by_subsequent_non_deferred_operation(engine) -> None:
    """7. Ramo A encerrado por operação posterior não alcançada pelo diferimento (Art. 138, § 5º, I) -> ENCERRADO."""
    prod = ProductInput(
        cod_produto="5C23-T7",
        descricao_produto="Insumo agropecuário Ramo A com operação posterior tributada/isenta (§ 5º, I)",
        ncm="10063021",
        finalidade_produto="ALIMENTACAO_ANIMAL",
        destinacao_animal="PRODUCAO_AGROPECUARIA",
        tipo_destinacao_animal="ALIMENTACAO_DIRETA_ANIMAL",
        origem_informacao_finalidade=OrigemInformacaoFinalidade.DOCUMENTO,
        status_verificacao_finalidade=StatusVerificacaoFinalidade.VERIFICADA_DOCUMENTALMENTE,
        tipo_dfe_codigo=55,
        contexto_operacional=OperationalContext(
            operacao_importacao=False,
            fornecedor_regime_regular=True,
            adquirente_regime_regular=True,
            operacao_sem_documento_fiscal=False,
            operacao_posterior_nao_diferida=True,
            cenario_simulado_para_teste=True,
        ),
    )
    res = engine.analyze_product(prod, date(2026, 6, 1))
    e98 = {e.cltr_id: e for e in res.avaliacoes_condicoes_por_classificacao}[98]

    assert e98.ciclo_vida_diferimento is not None
    assert e98.ciclo_vida_diferimento.elegibilidade_diferimento == ConditionEvaluationState.SATISFEITA
    assert e98.ciclo_vida_diferimento.manutencao_diferimento == ConditionEvaluationState.NAO_SATISFEITA
    assert (
        e98.ciclo_vida_diferimento.evento_encerramento_diferimento
        == "ART_138_PAR_5_INC_I_OPERACAO_POSTERIOR_NAO_DIFERIDA"
    )
    assert e98.ciclo_vida_diferimento.status_diferimento == DeferralStatus.ENCERRADO
    assert e98.resultado_classificacao == ResultadoEnquadramento.DIVERGENTE


def test_8_branch_b_terminated_by_presumed_credit_reduction(engine) -> None:
    """8. Ramo B encerrado por redução de créditos presumidos (Art. 138, § 9º, I) -> ENCERRADO; veto § 9º, II documentado."""
    prod = ProductInput(
        cod_produto="5C23-T8",
        descricao_produto="Insumo agropecuário Ramo B (produtor integrado) com redução de créditos presumidos (§ 9º, I)",
        ncm="10063021",
        finalidade_produto="ALIMENTACAO_ANIMAL",
        destinacao_animal="PRODUCAO_AGROPECUARIA",
        tipo_destinacao_animal="FABRICACAO_RACAO_ANIMAL",
        origem_informacao_finalidade=OrigemInformacaoFinalidade.DOCUMENTO,
        status_verificacao_finalidade=StatusVerificacaoFinalidade.VERIFICADA_DOCUMENTALMENTE,
        tipo_dfe_codigo=55,
        contexto_operacional=OperationalContext(
            operacao_importacao=False,
            fornecedor_regime_regular=True,
            adquirente_regime_regular=False,
            adquirente_produtor_rural_nao_contribuinte=True,
            uso_insumo_na_producao_de_bens=True,
            adquirente_direito_credito_presumido_art_168=True,
            parcela_insumo_efetivamente_utilizada_confirmada=True,
            encerramento_diferimento_par_9_ocorrido=True,
            cenario_simulado_para_teste=True,
        ),
    )
    res = engine.analyze_product(prod, date(2026, 6, 1))
    e98 = {e.cltr_id: e for e in res.avaliacoes_condicoes_por_classificacao}[98]

    assert e98.ciclo_vida_diferimento is not None
    assert e98.ciclo_vida_diferimento.elegibilidade_diferimento == ConditionEvaluationState.SATISFEITA
    assert e98.ciclo_vida_diferimento.manutencao_diferimento == ConditionEvaluationState.NAO_SATISFEITA
    assert (
        e98.ciclo_vida_diferimento.evento_encerramento_diferimento
        == "ART_138_PAR_9_INC_I_REDUCAO_CREDITOS_PRESUMIDOS_ART_168"
    )
    assert e98.ciclo_vida_diferimento.status_diferimento == DeferralStatus.ENCERRADO
    assert "vetado" in e98.ciclo_vida_diferimento.nota_inciso_ii_par_9_vetado.lower()
    assert e98.resultado_classificacao == ResultadoEnquadramento.DIVERGENTE


def test_9_cadastral_only_analysis_sets_status_diferimento_nao_avaliado(engine) -> None:
    """9. Análise puramente cadastral sem contexto operacional -> STATUS_DIFERIMENTO = NAO_AVALIADO."""
    prod = ProductInput(
        cod_produto="5C23-T9",
        descricao_produto="Arroz em grão para ração animal (análise cadastral sem dados operacionais)",
        ncm="10063021",
        finalidade_produto="ALIMENTACAO_ANIMAL",
        destinacao_animal="PRODUCAO_AGROPECUARIA",
        tipo_destinacao_animal="ALIMENTACAO_DIRETA_ANIMAL",
        origem_informacao_finalidade=OrigemInformacaoFinalidade.DECLARACAO_USUARIO,
        status_verificacao_finalidade=StatusVerificacaoFinalidade.NAO_VERIFICADA,
        # Sem contexto_operacional e sem tipo_dfe_codigo
    )
    res = engine.analyze_product(prod, date(2026, 6, 1))
    e98 = {e.cltr_id: e for e in res.avaliacoes_condicoes_por_classificacao}[98]

    assert e98.ciclo_vida_diferimento is not None
    assert e98.ciclo_vida_diferimento.status_diferimento == DeferralStatus.NAO_AVALIADO
    assert e98.ciclo_vida_diferimento.status_diferimento not in (
        DeferralStatus.ATIVO,
        DeferralStatus.ENCERRADO,
    )
    assert e98.resultado_classificacao == ResultadoEnquadramento.PENDENTE
