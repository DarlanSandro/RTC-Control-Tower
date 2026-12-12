"""Testes unitários dos componentes puros do núcleo determinístico (Etapa 5C.1)."""

from __future__ import annotations

from datetime import date

import pytest

from rtc_control_tower.engine.engine_result import (
    AnnexEvidence,
    DestinacaoAnimal,
    ExceptionEvidence,
    FinalidadeProduto,
    NcmLinkEvidence,
    OrigemInformacaoFinalidade,
    ProductInput,
    StatusVerificacaoFinalidade,
    ValidacaoTecnicaReceita,
)
from rtc_control_tower.engine.ncm_exception_evaluator import (
    compute_aes_predicates,
    evaluate_classification_exceptions,
    matches_prefix,
)
from rtc_control_tower.engine.official_critique import evaluate_official_critique
from rtc_control_tower.engine.product_validator import validate_product_input
from rtc_control_tower.engine.reference_resolver import (
    RemoteDatabaseBlockedError,
    assert_local_readonly_dsn,
)


def test_assert_local_readonly_dsn_blocks_remote_hosts() -> None:
    assert_local_readonly_dsn("postgresql://postgres:postgres@127.0.0.1:54322/postgres")
    assert_local_readonly_dsn("postgresql://postgres:postgres@localhost:54322/postgres")
    with pytest.raises(RemoteDatabaseBlockedError):
        assert_local_readonly_dsn("postgresql://user:pass@db.project.supabase.co:5432/postgres")


def test_product_validator_preserves_leading_zeros_and_conditional_destinacao() -> None:
    # Produto humano: DESTINACAO_ANIMAL não deve ser exigida
    p_hum = ProductInput(
        cod_produto="000123",
        descricao_produto="Brócolis congelado",
        ncm="07108000",
        finalidade_produto="ALIMENTACAO_HUMANA",
        caracteristicas_complementares="Não é cogumelo",
        tipo_dfe_codigo=55,
    )
    rep = validate_product_input(p_hum)
    assert rep.valido is True
    assert rep.ncm_normalizado == "07108000"
    assert rep.finalidade_normalizada == FinalidadeProduto.ALIMENTACAO_HUMANA
    assert rep.origem_informacao_finalidade == OrigemInformacaoFinalidade.DECLARACAO_USUARIO
    assert rep.status_verificacao_finalidade == StatusVerificacaoFinalidade.NAO_VERIFICADA
    assert "DESTINACAO_ANIMAL" not in rep.dados_ausentes
    assert rep.possui_texto_livre_complementar is True
    assert any("texto livre" in p.lower() for p in rep.pendencias_cadastrais)

    # Produto animal sem DESTINACAO_ANIMAL: deve acusar ausência condicional
    p_ani = ProductInput(
        cod_produto="000124",
        descricao_produto="Arroz animal",
        ncm="10063021",
        finalidade_produto="ALIMENTACAO_ANIMAL",
    )
    rep_ani = validate_product_input(p_ani)
    assert "DESTINACAO_ANIMAL" in rep_ani.dados_ausentes
    assert "TIPO_DFE" in rep_ani.dados_ausentes

    # Produto animal com DESTINACAO_ANIMAL=ANIMAIS_DOMESTICOS
    p_pet = ProductInput(
        cod_produto="000125",
        descricao_produto="Arroz para cães",
        ncm="10063021",
        finalidade_produto="ALIMENTACAO_ANIMAL",
        destinacao_animal="ANIMAIS_DOMESTICOS",
        tipo_dfe_codigo=55,
    )
    rep_pet = validate_product_input(p_pet)
    assert rep_pet.destinacao_animal_normalizada == DestinacaoAnimal.ANIMAIS_DOMESTICOS
    assert "DESTINACAO_ANIMAL" not in rep_pet.dados_ausentes


def test_official_critique_truth_table_all_rows() -> None:
    # Sem NCM válido -> NAO_EXECUTADA
    r_none = evaluate_official_critique(
        ncm_8d="1006",
        tem_regras_ncm_na_classificacao=True,
        predicado_A=False,
        predicado_E=False,
        predicado_S=False,
    )
    assert r_none.status == ValidacaoTecnicaReceita.NAO_EXECUTADA

    # Classificação sem NCM_APLICAVEL (156/202) -> ACEITA sem crítica de NCM
    r_no_rules = evaluate_official_critique(
        ncm_8d="10063021",
        tem_regras_ncm_na_classificacao=False,
        predicado_A=False,
        predicado_E=False,
        predicado_S=False,
    )
    assert r_no_rules.status == ValidacaoTecnicaReceita.ACEITA
    assert r_no_rules.tem_regras_ncm_na_classificacao is False

    # (0, 0, 0) -> REJEITADA
    r_000 = evaluate_official_critique(
        ncm_8d="10063021",
        tem_regras_ncm_na_classificacao=True,
        predicado_A=False,
        predicado_E=False,
        predicado_S=False,
    )
    assert r_000.status == ValidacaoTecnicaReceita.REJEITADA

    # (1, 0, 1) -> ACEITA
    r_101 = evaluate_official_critique(
        ncm_8d="10063021",
        tem_regras_ncm_na_classificacao=True,
        predicado_A=True,
        predicado_E=False,
        predicado_S=True,
    )
    assert r_101.status == ValidacaoTecnicaReceita.ACEITA

    # (1, 1, 0) -> REJEITADA (ex.: 10063021 em 200034)
    r_110 = evaluate_official_critique(
        ncm_8d="10063021",
        tem_regras_ncm_na_classificacao=True,
        predicado_A=True,
        predicado_E=True,
        predicado_S=False,
    )
    assert r_110.status == ValidacaoTecnicaReceita.REJEITADA

    # (1, 1, 1) -> ACEITA (ex.: 07108000 em 200034)
    r_111 = evaluate_official_critique(
        ncm_8d="07108000",
        tem_regras_ncm_na_classificacao=True,
        predicado_A=True,
        predicado_E=True,
        predicado_S=True,
    )
    assert r_111.status == ValidacaoTecnicaReceita.ACEITA


def test_exception_evaluator_computes_aes_predicates_accurately() -> None:
    assert matches_prefix("07108000", "07") is True
    assert matches_prefix("07108000", "0710") is True
    assert matches_prefix("07108000", "0711") is False

    anexo_vii = AnnexEvidence(250, "VII", "14", "Frutas e produtos hortícolas...")
    link_generico_com_excecao = NcmLinkEvidence(
        ncma_id=376,
        ncma_ncm_cd="07",
        inicio_vigencia=date(2026, 1, 1),
        fim_vigencia=None,
        anexo=anexo_vii,
        excecoes_vigentes=(
            ExceptionEvidence(
                encm_id=47,
                encm_ncma_id=376,
                encm_ncm_cd="0710",
                inicio_vigencia=date(2026, 1, 1),
                fim_vigencia=None,
                cobre_ncm_consultado=True,
            ),
        ),
    )
    link_especifico_sem_excecao = NcmLinkEvidence(
        ncma_id=378,
        ncma_ncm_cd="07108000",
        inicio_vigencia=date(2026, 1, 1),
        fim_vigencia=None,
        anexo=anexo_vii,
        excecoes_vigentes=(),
    )

    # Apenas vínculo genérico com exceção -> (1, 1, 0) REJEITADA
    assert compute_aes_predicates("07108000", [link_generico_com_excecao]) == (True, True, False)
    res_rej = evaluate_classification_exceptions(
        ncm_8d="07108000",
        tem_regras_ncm_na_classificacao=True,
        links_covering_ncm=[link_generico_com_excecao],
    )
    assert res_rej.status == ValidacaoTecnicaReceita.REJEITADA

    # Com vínculo específico sem exceção -> (1, 1, 1) ACEITA
    assert compute_aes_predicates(
        "07108000", [link_generico_com_excecao, link_especifico_sem_excecao]
    ) == (True, True, True)
    res_acc = evaluate_classification_exceptions(
        ncm_8d="07108000",
        tem_regras_ncm_na_classificacao=True,
        links_covering_ncm=[link_generico_com_excecao, link_especifico_sem_excecao],
    )
    assert res_acc.status == ValidacaoTecnicaReceita.ACEITA
