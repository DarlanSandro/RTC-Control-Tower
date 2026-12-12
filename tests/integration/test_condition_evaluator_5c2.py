"""Testes de integração do avaliador determinístico de condições legais (Etapa 5C.2)."""

from __future__ import annotations

from datetime import date

import pytest

from rtc_control_tower.engine import (
    CategoriaRelatorio,
    ConditionEvaluationState,
    DeterministicTaxEngine,
    ProductInput,
    ResultadoEnquadramento,
    ValidacaoTecnicaReceita,
    open_readonly_connection,
)


@pytest.fixture(scope="module")
def engine():
    conn = open_readonly_connection()
    try:
        yield DeterministicTaxEngine(conn)
    finally:
        conn.close()


def test_5c2_arroz_four_scenarios_individual_eligibility(engine) -> None:
    # TC-A01: Arroz alimentação humana + NF-e 55 -> cltr_id=14 VALIDADO_COM_BASE_DECLARACAO; 45, 49, 98 DIVERGENTE
    r_a01 = engine.analyze_product(
        ProductInput("ARR-001", "Arroz polido humano", "10063021", finalidade_produto="ALIMENTACAO_HUMANA", tipo_dfe_codigo=55),
        date(2026, 6, 1),
    )
    el_a01 = {e.cltr_id: e for e in r_a01.avaliacoes_condicoes_por_classificacao}
    assert set(el_a01.keys()) == {14, 45, 49, 98}
    assert el_a01[14].resultado_classificacao == ResultadoEnquadramento.VALIDADO
    assert el_a01[14].categoria_relatorio == CategoriaRelatorio.VALIDADO_COM_BASE_DECLARACAO
    assert el_a01[45].resultado_classificacao == ResultadoEnquadramento.DIVERGENTE
    assert el_a01[49].resultado_classificacao == ResultadoEnquadramento.DIVERGENTE
    assert el_a01[98].resultado_classificacao == ResultadoEnquadramento.DIVERGENTE

    # TC-A02: Arroz pet -> TODOS os 4 benefícios em NCM_APLICAVEL DIVERGENTE; 000001 não atribuído automaticamente
    r_a02 = engine.analyze_product(
        ProductInput(
            "ARR-002",
            "Arroz para cães e gatos",
            "10063021",
            finalidade_produto="ALIMENTACAO_ANIMAL",
            destinacao_animal="ANIMAIS_DOMESTICOS",
            tipo_dfe_codigo=55,
        ),
        date(2026, 6, 1),
    )
    el_a02 = {e.cltr_id: e for e in r_a02.avaliacoes_condicoes_por_classificacao}
    assert all(el_a02[cid].resultado_classificacao == ResultadoEnquadramento.DIVERGENTE for cid in (14, 45, 49, 98))
    assert any(
        c.condition_id == "CLTR49-EXCLUSAO-ANIMAIS-DOMESTICOS"
        and c.estado == ConditionEvaluationState.NAO_SATISFEITA
        for c in el_a02[49].condicoes_avaliadas
    )
    # 000001 não está em avaliacoes_condicoes_por_classificacao (permanece na coleção informativa)
    assert 1 not in el_a02

    # TC-A03: Arroz produção agropecuária -> 14 e 45 DIVERGENTE; 49 e 98 PENDENTE (diferimento operacional)
    r_a03 = engine.analyze_product(
        ProductInput(
            "ARR-003",
            "Arroz para ração agropecuária",
            "10063021",
            finalidade_produto="ALIMENTACAO_ANIMAL",
            destinacao_animal="PRODUCAO_AGROPECUARIA",
            tipo_dfe_codigo=55,
        ),
        date(2026, 6, 1),
    )
    el_a03 = {e.cltr_id: e for e in r_a03.avaliacoes_condicoes_por_classificacao}
    assert el_a03[14].resultado_classificacao == ResultadoEnquadramento.DIVERGENTE
    assert el_a03[45].resultado_classificacao == ResultadoEnquadramento.DIVERGENTE
    assert el_a03[49].resultado_classificacao == ResultadoEnquadramento.PENDENTE
    assert el_a03[98].resultado_classificacao == ResultadoEnquadramento.PENDENTE

    # TC-A04: Finalidade desconhecida -> 45 DIVERGENTE (A/E/S); 14, 49, 98 PENDENTE (INFORMACAO_INSUFICIENTE)
    r_a04 = engine.analyze_product(
        ProductInput("ARR-004", "Arroz polido 5kg", "10063021"),
        date(2026, 6, 1),
    )
    el_a04 = {e.cltr_id: e for e in r_a04.avaliacoes_condicoes_por_classificacao}
    assert el_a04[45].resultado_classificacao == ResultadoEnquadramento.DIVERGENTE
    assert el_a04[14].resultado_classificacao == ResultadoEnquadramento.PENDENTE
    assert el_a04[49].resultado_classificacao == ResultadoEnquadramento.PENDENTE
    assert el_a04[98].resultado_classificacao == ResultadoEnquadramento.PENDENTE


def test_5c2_horticolas_07108000_free_text_never_validates(engine) -> None:
    scenarios = [
        ("HORT-001", "Brócolis congelado sem açúcar", "Não é cogumelo nem trufa", 55),
        ("HORT-002", "Cogumelos Paris congelados sem açúcar", "Cogumelo sem adição de açúcar", 55),
        ("HORT-003", "Trufas negras congeladas", "Trufa congelada", 55),
        ("HORT-004", "Outros produtos hortícolas congelados", None, None),
    ]
    for code, desc, texto, dfe in scenarios:
        res = engine.analyze_product(
            ProductInput(
                code,
                desc,
                "07108000",
                finalidade_produto="ALIMENTACAO_HUMANA",
                caracteristicas_complementares=texto,
                tipo_dfe_codigo=dfe,
            ),
            date(2026, 6, 1),
        )
        el = {e.cltr_id: e for e in res.avaliacoes_condicoes_por_classificacao}
        assert set(el.keys()) == {25, 45, 49, 98}
        # 200014 (25) e 200034 (45) NUNCA podem ficar VALIDADO apenas por texto livre
        assert el[25].validacao_tecnica_receita == ValidacaoTecnicaReceita.ACEITA
        assert el[25].resultado_classificacao == ResultadoEnquadramento.PENDENTE
        assert el[45].validacao_tecnica_receita == ValidacaoTecnicaReceita.ACEITA
        assert el[45].resultado_classificacao == ResultadoEnquadramento.PENDENTE


def test_5c2_multiple_classifications_and_unlinked_not_auto_evaluated(engine) -> None:
    # TC-C01 (15131900) e TC-C02 (25010090): 5 candidatos avaliados individualmente, todos PENDENTE
    for ncm in ("15131900", "25010090"):
        res = engine.analyze_product(ProductInput(f"C-{ncm}", f"Produto {ncm}", ncm), date(2026, 6, 1))
        assert len(res.avaliacoes_condicoes_por_classificacao) == 5
        assert all(
            e.resultado_classificacao == ResultadoEnquadramento.PENDENTE
            for e in res.avaliacoes_condicoes_por_classificacao
        )

    # NCM 01012100 (sem vínculo em NCM_APLICAVEL): 0 avaliações automáticas, 129 informativas separadas
    res_0101 = engine.analyze_product(
        ProductInput("5C11-01", "Reprodutor de raça pura", "01012100"),
        date(2026, 6, 1),
    )
    assert res_0101.avaliacoes_condicoes_por_classificacao == ()
    assert len(res_0101.classificacoes_sem_vinculo_ncm_aplicavel) == 129

    # TC-E02 (200002 consultada explicitamente) -> PENDENTE (Art. 110 subjetivo)
    res_e02 = engine.analyze_product(
        ProductInput("SNCM-002", "Arroz 5kg", "10063021", cclasstrib_informado="200002", tributo_alvo="CBS", tipo_dfe_codigo=55),
        date(2026, 6, 1),
    )
    assert len(res_e02.avaliacoes_por_codigo_informado) == 1
    assert res_e02.avaliacoes_por_codigo_informado[0].resultado_classificacao == ResultadoEnquadramento.PENDENTE

    # TC-E03 (200034 em 10063021) -> DIVERGENTE
    res_e03 = engine.analyze_product(
        ProductInput("SNCM-003", "Arroz 5kg", "10063021", cclasstrib_informado="200034", tipo_dfe_codigo=55),
        date(2026, 6, 1),
    )
    assert res_e03.avaliacoes_por_codigo_informado[0].resultado_classificacao == ResultadoEnquadramento.DIVERGENTE
