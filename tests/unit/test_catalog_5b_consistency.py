"""Testes de consistência estrutural do catálogo de casos de teste da Etapa 5B / Revisões 5B.1 e 5B.2."""

from __future__ import annotations

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CATALOG_PATH = REPO_ROOT / "docs" / "test_evidence" / "test_cases_5b.json"

REQUIRED_CASE_FIELDS = {
    "id",
    "nome_cenario",
    "grupo",
    "descricao_produto",
    "ncm",
    "dados_cadastrais_informados",
    "dados_ausentes",
    "data_referencia",
    "versao_base",
    "candidatos_encontrados",
    "classificacoes_e_tributos",
    "excecoes_identificadas",
    "condicoes_legais",
    "resultado_esperado",
    "justificativa",
    "fundamentacao_legal",
    "evidencia_consulta",
    "limitacoes_conhecidas",
    "cobertura_base_por_informacao",
    "ORIGEM_INFORMACAO_FINALIDADE",
    "STATUS_VERIFICACAO_FINALIDADE",
}

ALLOWED_VALIDACAO_TECNICA = {"ACEITA", "REJEITADA", "NAO_EXECUTADA"}
ALLOWED_STATES = {
    "VALIDADO",
    "PENDENTE",
    "DIVERGENTE",
    "NAO_COBERTO_PELA_BASE",
    "SIMULACAO",
}
ALLOWED_ORIGEM_FINALIDADE = {
    "DECLARACAO_USUARIO",
    "DOCUMENTO",
    "REVISAO_HUMANA",
    "NAO_APLICAVEL",
}
ALLOWED_STATUS_VERIFICACAO = {
    "NAO_VERIFICADA",
    "VERIFICADA_DOCUMENTALMENTE",
    "CONFIRMADA_REVISAO_HUMANA",
    "NAO_APLICAVEL",
}
ALLOWED_COBERTURA_RELEASE = {"COBERTO", "PARCIAL", "NAO_COBERTO"}
ALLOWED_COBERTURA_NORMATIVA = {
    "FUNDAMENTO_IDENTIFICADO",
    "FUNDAMENTO_PARCIAL",
    "PENDENTE_DE_DEFINICAO",
    "NAO_IDENTIFICADO",
}


def _load_catalog() -> dict:
    assert CATALOG_PATH.exists(), f"Catálogo não encontrado em {CATALOG_PATH}"
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def test_catalog_5b_structure_and_unique_ids() -> None:
    catalog = _load_catalog()
    cases = catalog["cases"]
    assert len(cases) == catalog["total_cases"] == 39

    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids)), "IDs de casos de teste duplicados no catálogo 5B"

    for case in cases:
        missing = REQUIRED_CASE_FIELDS - set(case.keys())
        assert not missing, f"Caso {case.get('id')} sem campos obrigatórios: {missing}"
        assert case["versao_base"] == "1.7.3"
        assert case["ORIGEM_INFORMACAO_FINALIDADE"] in ALLOWED_ORIGEM_FINALIDADE
        assert case["STATUS_VERIFICACAO_FINALIDADE"] in ALLOWED_STATUS_VERIFICACAO

        res = case["resultado_esperado"]
        assert res["VALIDACAO_TECNICA_RECEITA"] in ALLOWED_VALIDACAO_TECNICA
        assert res["RESULTADO_ENQUADRAMENTO"] in ALLOWED_STATES
        assert res["estado"] == res["RESULTADO_ENQUADRAMENTO"]
        assert "CATEGORIA_RELATORIO" in res

        # Quando há apenas declaração não verificada, não afirmar comprovação documental
        if case["STATUS_VERIFICACAO_FINALIDADE"] == "NAO_VERIFICADA":
            if res["RESULTADO_ENQUADRAMENTO"] == "VALIDADO":
                assert res["CATEGORIA_RELATORIO"] == "VALIDADO_COM_BASE_DECLARACAO"
            texto_fund = str(res.get("fundamento_validacao_enquadramento", "")).lower()
            assert "comprovadas pelo campo" not in texto_fund
            assert "verificado documentalmente" not in texto_fund

        cov = case["cobertura_base_por_informacao"]
        for key in (
            "COBERTURA_RELEASE_OFICIAL",
            "COBERTURA_NORMATIVA",
            "classificacao",
            "aliquota",
            "vigencia",
            "atualizacao_normativa",
            "tributos",
            "lacunas_cobertura_base",
        ):
            assert key in cov, f"Cobertura granular incompleta em {case['id']}: falta {key}"
        assert cov["COBERTURA_RELEASE_OFICIAL"] in ALLOWED_COBERTURA_RELEASE
        assert cov["COBERTURA_NORMATIVA"] in ALLOWED_COBERTURA_NORMATIVA

        if case["data_referencia"].startswith("2026-"):
            ctx26 = case.get("contexto_transicao_2026")
            assert ctx26 is not None, f"Caso de 2026 sem contexto_transicao_2026: {case['id']}"
            assert ctx26["ano_de_teste"] is True
            assert ctx26["aliquota_teste_diferente_de_valor_devido"] is True
            assert ctx26["condicionado_cumprimento_obrigacoes_acessorias"] is True
            assert ctx26["presume_recolhimento_ou_dispensa_automatica"] is False


def test_catalog_5b_mandatory_invariants() -> None:
    catalog = _load_catalog()
    by_id = {c["id"]: c for c in catalog["cases"]}

    # Separação técnica x enquadramento + procedência em TC-A01, TC-B01, TC-B02, TC-G02
    assert by_id["TC-A01"]["resultado_esperado"]["VALIDACAO_TECNICA_RECEITA"] == "ACEITA"
    assert by_id["TC-A01"]["resultado_esperado"]["RESULTADO_ENQUADRAMENTO"] == "VALIDADO"
    assert by_id["TC-A01"]["ORIGEM_INFORMACAO_FINALIDADE"] == "DECLARACAO_USUARIO"
    assert by_id["TC-A01"]["STATUS_VERIFICACAO_FINALIDADE"] == "NAO_VERIFICADA"
    assert by_id["TC-A01"]["resultado_esperado"]["CATEGORIA_RELATORIO"] == "VALIDADO_COM_BASE_DECLARACAO"

    for cid in ("TC-B01", "TC-B02", "TC-G02"):
        res = by_id[cid]["resultado_esperado"]
        assert res["VALIDACAO_TECNICA_RECEITA"] == "ACEITA"
        assert res["RESULTADO_ENQUADRAMENTO"] == "PENDENTE"
        assert res["texto_livre_nao_comprova_caracteristica"] is True

    # Arroz pet não pode ser VALIDADO automaticamente com 000001 nem com Anexo I/IX
    arroz_pet = by_id["TC-A02"]
    assert arroz_pet["resultado_esperado"]["RESULTADO_ENQUADRAMENTO"] == "PENDENTE"
    assert arroz_pet["resultado_esperado"]["cltr_id_selecionado"] is None

    # TRTR_ID=43 (221001) deve ser SIMULACAO e nunca VALIDADO
    trtr_43 = by_id["TC-G06"]
    assert trtr_43["resultado_esperado"]["RESULTADO_ENQUADRAMENTO"] == "SIMULACAO"
    assert trtr_43["resultado_esperado"]["excluir_de_resultado_real_validado"] is True

    # IS com 37/37 NULL nunca pode ser interpretado como zero ou isenção
    is_null = by_id["TC-G05"]
    assert is_null["resultado_esperado"]["RESULTADO_ENQUADRAMENTO"] == "NAO_COBERTO_PELA_BASE"
    assert is_null["resultado_esperado"]["interpretar_como_zero_ou_isencao"] is False
    assert is_null["cobertura_base_por_informacao"]["COBERTURA_RELEASE_OFICIAL"] == "PARCIAL"
    assert is_null["cobertura_base_por_informacao"]["COBERTURA_NORMATIVA"] == "FUNDAMENTO_PARCIAL"

    # DF-e não informado nunca pode presumir NF-e 55 ou NFC-e 65
    sem_dfe = by_id["TC-H04"]
    assert sem_dfe["resultado_esperado"]["RESULTADO_ENQUADRAMENTO"] == "PENDENTE"
    assert sem_dfe["resultado_esperado"]["compatibilidade_dfe_validada"] is False
    assert sem_dfe["resultado_esperado"]["presumiu_nfe_ou_nfce"] is False

    # Casos 2027+ separam cobertura da release 1.7.3 da cobertura normativa (LC 214, TCU 2.933/2026, Senado, MP 1.399/2026)
    for cid in ("TC-D02", "TC-F05", "TC-G04", "TC-G05", "TC-I02", "TC-I03", "TC-I04"):
        cov = by_id[cid]["cobertura_base_por_informacao"]
        assert cov["COBERTURA_RELEASE_OFICIAL"] == "PARCIAL"
        assert cov["COBERTURA_NORMATIVA"] == "FUNDAMENTO_PARCIAL"
        assert "cobertura_normativa_2027_detalhada" in cov

    for cid in ("TC-I02", "TC-I03", "TC-I04", "TC-I05"):
        res = by_id[cid]["resultado_esperado"]
        assert res["RESULTADO_ENQUADRAMENTO"] == "NAO_COBERTO_PELA_BASE"
        assert res["release_1_7_3_insuficiente_para_is_2027"] is True
        assert res["presume_ausencia_incidencia_ou_aliquota_zero_antes_mp"] is False

    # Fontes oficiais com URL e distinção Lei x TCU x Senado x MP
    naturezas = {n["natureza_juridica"] for n in catalog["normas_transicao_oficiais"]}
    assert {
        "PREVISTO_EM_LEI_COMPLEMENTAR",
        "CALCULADO_PELO_TCU",
        "PENDENTE_FIXACAO_SENADO",
        "MEDIDA_PROVISORIA_EM_TRAMITACAO",
    }.issubset(naturezas)
    for norma in catalog["normas_transicao_oficiais"]:
        assert norma["url_oficial"].startswith("https://")
        assert norma["data_consulta"] == "2026-12-03"


def test_catalog_5b_coverage_matrix_references_valid_cases() -> None:
    catalog = _load_catalog()
    valid_ids = {c["id"] for c in catalog["cases"]}
    matrix = catalog["coverage_matrix"]
    assert len(matrix) >= 15
    for entry in matrix:
        assert entry["casos"], f"Entrada sem casos na matriz: {entry}"
        for cid in entry["casos"]:
            assert cid in valid_ids, f"Caso inexistente referenciado na matriz: {cid}"
