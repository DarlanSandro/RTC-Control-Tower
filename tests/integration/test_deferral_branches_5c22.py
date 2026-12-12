"""Testes dos 10 cenários obrigatórios da Etapa 5C.2.2 — Destinação direta e Ramos A/B/C/D."""

from __future__ import annotations

from datetime import date

import pytest

from rtc_control_tower.engine import (
    ConditionEvaluationState,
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


def test_1_and_2_arroz_destinacao_direta_alimentacao_e_fabricacao_racao(engine) -> None:
    """Casos 1 e 2: alimentação direta animal e fabricação de ração (200038 com MAPA não exigido simulado)."""
    for tipo_dest in ("ALIMENTACAO_DIRETA_ANIMAL", "FABRICACAO_RACAO_ANIMAL"):
        prod = ProductInput(
            cod_produto=f"5C22-{tipo_dest}",
            descricao_produto=f"Arroz para {tipo_dest}",
            ncm="10063021",
            finalidade_produto="ALIMENTACAO_ANIMAL",
            destinacao_animal="PRODUCAO_AGROPECUARIA",
            tipo_destinacao_animal=tipo_dest,
            tipo_dfe_codigo=55,
            contexto_operacional=OperationalContext(
                registro_mapa_exigido=False,
                cenario_simulado_para_teste=True,
            ),
        )
        res = engine.analyze_product(prod, date(2026, 6, 1))
        el = {e.cltr_id: e for e in res.avaliacoes_condicoes_por_classificacao}
        assert el[49].resultado_classificacao == ResultadoEnquadramento.VALIDADO
        assert any(
            c.condition_id == "CLTR49-DESTINACAO-DIRETA-ANIMAL"
            and c.estado == ConditionEvaluationState.SATISFEITA
            for c in el[49].condicoes_avaliadas
        )


def test_3_and_4_arroz_pet_e_arroz_sem_destinacao_direta_esclarecida(engine) -> None:
    """Casos 3 e 4: arroz pet (DIVERGENTE nos benefícios, produto PENDENTE) e sem TIPO_DESTINACAO_ANIMAL (PENDENTE)."""
    # Caso 3: pet
    res_pet = engine.analyze_product(
        ProductInput(
            "5C22-PET",
            "Arroz para cães e gatos",
            "10063021",
            finalidade_produto="ALIMENTACAO_ANIMAL",
            destinacao_animal="ANIMAIS_DOMESTICOS",
            tipo_dfe_codigo=55,
        ),
        date(2026, 6, 1),
    )
    el_pet = {e.cltr_id: e for e in res_pet.avaliacoes_condicoes_por_classificacao}
    assert el_pet[49].resultado_classificacao == ResultadoEnquadramento.DIVERGENTE
    assert el_pet[98].resultado_classificacao == ResultadoEnquadramento.DIVERGENTE
    assert res_pet.resultado_enquadramento == ResultadoEnquadramento.PENDENTE

    # Caso 4: PRODUCAO_AGROPECUARIA sem TIPO_DESTINACAO_ANIMAL -> PENDENTE (descrição comercial não comprova!)
    res_sem_direta = engine.analyze_product(
        ProductInput(
            "5C22-SEM-DIRETA",
            "Arroz para fabricação de ração de aves",  # descrição comercial NÃO deve ser usada como prova
            "10063021",
            finalidade_produto="ALIMENTACAO_ANIMAL",
            destinacao_animal="PRODUCAO_AGROPECUARIA",
            tipo_destinacao_animal=None,
            tipo_dfe_codigo=55,
            contexto_operacional=OperationalContext(
                registro_mapa_exigido=False,
                cenario_simulado_para_teste=True,
            ),
        ),
        date(2026, 6, 1),
    )
    el_sd = {e.cltr_id: e for e in res_sem_direta.avaliacoes_condicoes_por_classificacao}
    assert el_sd[49].resultado_classificacao == ResultadoEnquadramento.PENDENTE
    assert any(
        c.condition_id == "CLTR49-DESTINACAO-DIRETA-ANIMAL"
        and c.estado == ConditionEvaluationState.INFORMACAO_INSUFICIENTE
        for c in el_sd[49].condicoes_avaliadas
    )


def test_5_ramo_a_fornecedor_regular_para_adquirente_regular(engine) -> None:
    """Caso 5 (simulado): Ramo A (Art. 138, § 2º, I, 'a' + § 5º) VALIDADO sem exigir art. 168 nem § 3º."""
    prod = ProductInput(
        "5C22-RAMO-A",
        "Arroz para ração agropecuária (simulado Ramo A)",
        "10063021",
        finalidade_produto="ALIMENTACAO_ANIMAL",
        destinacao_animal="PRODUCAO_AGROPECUARIA",
        tipo_destinacao_animal="FABRICACAO_RACAO_ANIMAL",
        tipo_dfe_codigo=55,
        contexto_operacional=OperationalContext(
            registro_mapa_exigido=False,
            operacao_importacao=False,
            fornecedor_regime_regular=True,
            adquirente_regime_regular=True,
            encerramento_diferimento_par_5_ocorrido=False,
            cenario_simulado_para_teste=True,
        ),
    )
    res = engine.analyze_product(prod, date(2026, 6, 1))
    e98 = {e.cltr_id: e for e in res.avaliacoes_condicoes_por_classificacao}[98]
    ramos = {b.branch_id: b for b in e98.ramos_alternativos}
    assert ramos["RAMO_A_I_A"].resultado_ramo == ResultadoEnquadramento.VALIDADO
    assert ramos["RAMO_B_I_B"].resultado_ramo == ResultadoEnquadramento.DIVERGENTE
    assert ramos["RAMO_C_II_A"].resultado_ramo == ResultadoEnquadramento.DIVERGENTE
    assert ramos["RAMO_D_II_B"].resultado_ramo == ResultadoEnquadramento.DIVERGENTE
    # 1 ramo satisfeito + sem impedimento comum -> 515001 VALIDADO
    assert e98.resultado_classificacao == ResultadoEnquadramento.VALIDADO


def test_6_ramo_b_fornecedor_regular_para_produtor_rural_art_168(engine) -> None:
    """Caso 6 (simulado): Ramo B (Art. 138, § 2º, I, 'b' + §§ 3º e 9º) VALIDADO."""
    prod = ProductInput(
        "5C22-RAMO-B",
        "Arroz para alimentação direta animal (simulado Ramo B)",
        "10063021",
        finalidade_produto="ALIMENTACAO_ANIMAL",
        destinacao_animal="PRODUCAO_AGROPECUARIA",
        tipo_destinacao_animal="ALIMENTACAO_DIRETA_ANIMAL",
        tipo_dfe_codigo=55,
        contexto_operacional=OperationalContext(
            registro_mapa_exigido=False,
            operacao_importacao=False,
            fornecedor_regime_regular=True,
            adquirente_produtor_rural_nao_contribuinte=True,
            adquirente_direito_credito_presumido_art_168=True,
            uso_insumo_na_producao_de_bens=True,
            parcela_insumo_efetivamente_utilizada_confirmada=True,
            encerramento_diferimento_par_9_ocorrido=False,
            cenario_simulado_para_teste=True,
        ),
    )
    res = engine.analyze_product(prod, date(2026, 6, 1))
    e98 = {e.cltr_id: e for e in res.avaliacoes_condicoes_por_classificacao}[98]
    ramos = {b.branch_id: b for b in e98.ramos_alternativos}
    assert ramos["RAMO_B_I_B"].resultado_ramo == ResultadoEnquadramento.VALIDADO
    assert ramos["RAMO_A_I_A"].resultado_ramo == ResultadoEnquadramento.DIVERGENTE
    assert e98.resultado_classificacao == ResultadoEnquadramento.VALIDADO


def test_7_and_8_ramos_c_e_d_importacao_regular_e_produtor_rural(engine) -> None:
    """Casos 7 e 8 (simulados): Ramo C (II, 'a' + § 5º) e Ramo D (II, 'b' + §§ 3º e 9º) com Duimp (96)."""
    # Ramo C: importação por contribuinte regular
    prod_c = ProductInput(
        "5C22-RAMO-C",
        "Arroz importado para ração (simulado Ramo C)",
        "10063021",
        finalidade_produto="ALIMENTACAO_ANIMAL",
        destinacao_animal="PRODUCAO_AGROPECUARIA",
        tipo_destinacao_animal="FABRICACAO_RACAO_ANIMAL",
        tipo_dfe_codigo=96,  # Duimp compatível com 515001
        contexto_operacional=OperationalContext(
            registro_mapa_exigido=False,
            operacao_importacao=True,
            adquirente_regime_regular=True,
            encerramento_diferimento_par_5_ocorrido=False,
            cenario_simulado_para_teste=True,
        ),
    )
    e98_c = {e.cltr_id: e for e in engine.analyze_product(prod_c, date(2026, 6, 1)).avaliacoes_condicoes_por_classificacao}[98]
    ramos_c = {b.branch_id: b for b in e98_c.ramos_alternativos}
    assert ramos_c["RAMO_C_II_A"].resultado_ramo == ResultadoEnquadramento.VALIDADO
    assert e98_c.resultado_classificacao == ResultadoEnquadramento.VALIDADO

    # Ramo D: importação por produtor rural não contribuinte
    prod_d = ProductInput(
        "5C22-RAMO-D",
        "Arroz importado para alimentação animal (simulado Ramo D)",
        "10063021",
        finalidade_produto="ALIMENTACAO_ANIMAL",
        destinacao_animal="PRODUCAO_AGROPECUARIA",
        tipo_destinacao_animal="ALIMENTACAO_DIRETA_ANIMAL",
        tipo_dfe_codigo=96,
        contexto_operacional=OperationalContext(
            registro_mapa_exigido=False,
            operacao_importacao=True,
            adquirente_produtor_rural_nao_contribuinte=True,
            adquirente_direito_credito_presumido_art_168=True,
            uso_insumo_na_producao_de_bens=True,
            parcela_insumo_efetivamente_utilizada_confirmada=True,
            encerramento_diferimento_par_9_ocorrido=False,
            cenario_simulado_para_teste=True,
        ),
    )
    e98_d = {e.cltr_id: e for e in engine.analyze_product(prod_d, date(2026, 6, 1)).avaliacoes_condicoes_por_classificacao}[98]
    ramos_d = {b.branch_id: b for b in e98_d.ramos_alternativos}
    assert ramos_d["RAMO_D_II_B"].resultado_ramo == ResultadoEnquadramento.VALIDADO
    assert e98_d.resultado_classificacao == ResultadoEnquadramento.VALIDADO


def test_9_and_10_operacao_sem_dfe_e_encerramentos_par_5_e_par_9(engine) -> None:
    """Casos 9 e 10 (simulados): operação sem DF-e (§ 5º, II) e encerramentos específicos §§ 5º e 9º."""
    # Caso 9: Operação sem documento fiscal -> encerramento § 5º, II -> DIVERGENTE
    prod_sem_dfe = ProductInput(
        "5C22-SEM-DFE",
        "Arroz para ração em operação sem documento fiscal (simulado)",
        "10063021",
        finalidade_produto="ALIMENTACAO_ANIMAL",
        destinacao_animal="PRODUCAO_AGROPECUARIA",
        tipo_destinacao_animal="FABRICACAO_RACAO_ANIMAL",
        contexto_operacional=OperationalContext(
            registro_mapa_exigido=False,
            operacao_importacao=False,
            fornecedor_regime_regular=True,
            adquirente_regime_regular=True,
            operacao_sem_documento_fiscal=True,
            cenario_simulado_para_teste=True,
        ),
    )
    e98_s = {e.cltr_id: e for e in engine.analyze_product(prod_sem_dfe, date(2026, 6, 1)).avaliacoes_condicoes_por_classificacao}[98]
    ramos_s = {b.branch_id: b for b in e98_s.ramos_alternativos}
    assert ramos_s["RAMO_A_I_A"].resultado_ramo == ResultadoEnquadramento.DIVERGENTE
    assert e98_s.resultado_classificacao == ResultadoEnquadramento.DIVERGENTE

    # Caso 10A: Encerramento § 5º no Ramo A -> DIVERGENTE
    prod_enc5 = ProductInput(
        "5C22-ENC-5",
        "Arroz Ramo A com encerramento § 5º (simulado)",
        "10063021",
        finalidade_produto="ALIMENTACAO_ANIMAL",
        destinacao_animal="PRODUCAO_AGROPECUARIA",
        tipo_destinacao_animal="FABRICACAO_RACAO_ANIMAL",
        tipo_dfe_codigo=55,
        contexto_operacional=OperationalContext(
            registro_mapa_exigido=False,
            operacao_importacao=False,
            fornecedor_regime_regular=True,
            adquirente_regime_regular=True,
            encerramento_diferimento_par_5_ocorrido=True,
            cenario_simulado_para_teste=True,
        ),
    )
    e98_5 = {e.cltr_id: e for e in engine.analyze_product(prod_enc5, date(2026, 6, 1)).avaliacoes_condicoes_por_classificacao}[98]
    assert e98_5.resultado_classificacao == ResultadoEnquadramento.DIVERGENTE

    # Caso 10B: Encerramento § 9º no Ramo B -> DIVERGENTE
    prod_enc9 = ProductInput(
        "5C22-ENC-9",
        "Arroz Ramo B com encerramento § 9º (simulado)",
        "10063021",
        finalidade_produto="ALIMENTACAO_ANIMAL",
        destinacao_animal="PRODUCAO_AGROPECUARIA",
        tipo_destinacao_animal="ALIMENTACAO_DIRETA_ANIMAL",
        tipo_dfe_codigo=55,
        contexto_operacional=OperationalContext(
            registro_mapa_exigido=False,
            operacao_importacao=False,
            fornecedor_regime_regular=True,
            adquirente_produtor_rural_nao_contribuinte=True,
            adquirente_direito_credito_presumido_art_168=True,
            uso_insumo_na_producao_de_bens=True,
            parcela_insumo_efetivamente_utilizada_confirmada=True,
            encerramento_diferimento_par_9_ocorrido=True,
            cenario_simulado_para_teste=True,
        ),
    )
    e98_9 = {e.cltr_id: e for e in engine.analyze_product(prod_enc9, date(2026, 6, 1)).avaliacoes_condicoes_por_classificacao}[98]
    assert e98_9.resultado_classificacao == ResultadoEnquadramento.DIVERGENTE
