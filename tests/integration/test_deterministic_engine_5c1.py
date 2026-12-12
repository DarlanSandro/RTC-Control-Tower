"""Testes de integração do núcleo determinístico 5C.1 contra o PostgreSQL local (1.7.3)."""

from __future__ import annotations

from datetime import date

import pytest

from rtc_control_tower.engine import (
    CoberturaNormativa,
    CoberturaReleaseOficial,
    DeterministicTaxEngine,
    OFFICIAL_COMMIT_SHA,
    OFFICIAL_SOURCE_TAG,
    OFFICIAL_SQLITE_SHA256,
    ProductInput,
    ReferenceReleaseError,
    ResultadoEnquadramento,
    ValidacaoTecnicaReceita,
    open_readonly_connection,
    resolve_reference_release,
)


@pytest.fixture(scope="module")
def readonly_conn():
    conn = open_readonly_connection()
    try:
        yield conn
    finally:
        conn.close()


@pytest.fixture(scope="module")
def engine(readonly_conn):
    return DeterministicTaxEngine(readonly_conn)


def test_release_resolution_unambiguous_and_blocks_wrong_metadata(readonly_conn) -> None:
    rel = resolve_reference_release(readonly_conn)
    assert rel.source_tag == OFFICIAL_SOURCE_TAG
    assert rel.source_commit_sha == OFFICIAL_COMMIT_SHA
    assert rel.sqlite_sha256 == OFFICIAL_SQLITE_SHA256
    assert rel.flyway_max_version == "V0074"

    with pytest.raises(ReferenceReleaseError):
        resolve_reference_release(readonly_conn, source_tag="9.9.9")

    with pytest.raises(ReferenceReleaseError):
        resolve_reference_release(readonly_conn, source_commit_sha="0" * 40)

    with pytest.raises(ReferenceReleaseError):
        resolve_reference_release(readonly_conn, sqlite_sha256="F" * 64)


def test_group_a_arroz_10063021_candidates_critique_and_no_auto_validation(engine) -> None:
    # TC-A01 a TC-A04: NCM 10063021 retorna 4 candidatos em ncm_aplicavel; 200034 rejeitado (1,1,0)
    scenarios = [
        ProductInput("ARR-001", "Arroz polido humano", "10063021", finalidade_produto="ALIMENTACAO_HUMANA", tipo_dfe_codigo=55),
        ProductInput("ARR-002", "Arroz para cães e gatos", "10063021", finalidade_produto="ALIMENTACAO_ANIMAL", destinacao_animal="ANIMAIS_DOMESTICOS", tipo_dfe_codigo=55),
        ProductInput("ARR-003", "Arroz para ração agropecuária", "10063021", finalidade_produto="ALIMENTACAO_ANIMAL", destinacao_animal="PRODUCAO_AGROPECUARIA", tipo_dfe_codigo=55),
        ProductInput("ARR-004", "Arroz polido 5kg", "10063021"),
    ]
    for prod in scenarios:
        res = engine.analyze_product(prod, date(2026, 6, 1))
        assert res.ncm_vigente_na_data is True
        assert res.release.source_tag == "1.7.3"
        assert res.release.sqlite_sha256 == OFFICIAL_SQLITE_SHA256
        assert res.validacao_tecnica_receita == ValidacaoTecnicaReceita.ACEITA
        # Critério 6 da Etapa 5C.1: nenhum candidato é promovido automaticamente a VALIDADO definitivo
        assert res.resultado_enquadramento == ResultadoEnquadramento.PENDENTE

        by_id = {c.cltr_id: c for c in res.classificacoes_candidatas}
        assert set(by_id.keys()) == {14, 45, 49, 98}
        assert by_id[14].cltr_cd == "200003"
        assert by_id[14].critica_tecnica.status == ValidacaoTecnicaReceita.ACEITA
        assert by_id[45].cltr_cd == "200034"
        assert by_id[45].critica_tecnica.status == ValidacaoTecnicaReceita.REJEITADA
        assert by_id[45].critica_tecnica.predicado_A_tem_ncm_aplicavel is True
        assert by_id[45].critica_tecnica.predicado_E_tem_excecao_ncm_aplicavel is True
        assert by_id[45].critica_tecnica.predicado_S_tem_ncm_aplicavel_sem_excecao is False
        assert by_id[49].critica_tecnica.status == ValidacaoTecnicaReceita.ACEITA
        assert by_id[98].critica_tecnica.status == ValidacaoTecnicaReceita.ACEITA
        assert any("exceto de animais domésticos" in a.anxo_texto_item for a in by_id[49].anexos)
        assert res.rastreabilidade_consultas


def test_group_b_horticola_07108000_v0073_and_truth_table_111(engine) -> None:
    # TC-B01 a TC-B04: todos os 4 candidatos aceitos, incluindo 200034 pela linha (1,1,1)
    prod = ProductInput(
        cod_produto="HORT-002",
        descricao_produto="Cogumelos Paris congelados sem açúcar",
        ncm="07108000",
        finalidade_produto="ALIMENTACAO_HUMANA",
        caracteristicas_complementares="Cogumelo congelado sem açúcar",
        tipo_dfe_codigo=55,
    )
    res = engine.analyze_product(prod, date(2026, 6, 1))
    assert res.validacao_tecnica_receita == ValidacaoTecnicaReceita.ACEITA
    assert res.resultado_enquadramento == ResultadoEnquadramento.PENDENTE

    by_id = {c.cltr_id: c for c in res.classificacoes_candidatas}
    assert set(by_id.keys()) == {25, 45, 49, 98}
    assert by_id[25].cltr_cd == "200014"
    assert by_id[25].critica_tecnica.status == ValidacaoTecnicaReceita.ACEITA
    # Prova real da linha (1, 1, 1) em 200034
    c45 = by_id[45]
    assert c45.cltr_cd == "200034"
    assert c45.critica_tecnica.status == ValidacaoTecnicaReceita.ACEITA
    assert c45.critica_tecnica.predicado_A_tem_ncm_aplicavel is True
    assert c45.critica_tecnica.predicado_E_tem_excecao_ncm_aplicavel is True
    assert c45.critica_tecnica.predicado_S_tem_ncm_aplicavel_sem_excecao is True


def test_group_c_multiple_classifications_preserved(engine) -> None:
    # TC-C01 a TC-C04
    expected = {
        "15131900": ({22, 44, 45, 49, 98}, set()),
        "25010090": ({14, 22, 44, 49, 98}, set()),
        "07011000": ({25, 45, 49, 98}, {45}),
        "07020000": ({25, 45, 49, 98}, {45}),
    }
    for ncm, (expected_ids, expected_rejected) in expected.items():
        res = engine.analyze_product(
            ProductInput(f"MULT-{ncm}", f"Produto {ncm}", ncm),
            date(2026, 6, 1),
        )
        assert res.resultado_enquadramento == ResultadoEnquadramento.PENDENTE
        by_id = {c.cltr_id: c for c in res.classificacoes_candidatas}
        assert set(by_id.keys()) == expected_ids
        rejected = {
            cid
            for cid, cand in by_id.items()
            if cand.critica_tecnica.status == ValidacaoTecnicaReceita.REJEITADA
        }
        assert rejected == expected_rejected


def test_group_d_cltr_cd_collisions_preserved_by_cltr_id_and_tributo(engine) -> None:
    # TC-D01 (000001: 1 x 139), TC-D02 (200003: 14 x 153), TC-D03 (400001: 69 x 161)
    # Em 2026-06-01 apenas IBS/CBS esta vigente em classificacao_tributaria (IS inicia em 2027-01-01).
    # Em 2027-06-01 ambos os cltr_id estao vigentes simultaneamente e sao diferenciados por cltr_id + tributos.
    collisions = [
        ("000001", "000", {1}, {1, 139}),
        ("200003", "200", {14}, {14, 153}),
        ("400001", "400", {69}, {69, 161}),
    ]
    for cltr_cd, cst, expected_2026, expected_2027 in collisions:
        res_2026 = engine.analyze_product(
            ProductInput(
                f"COL-26-{cltr_cd}",
                f"Teste colisão {cltr_cd} em 2026",
                "10063021",
                cclasstrib_informado=cltr_cd,
                cst_informado=cst,
            ),
            date(2026, 6, 1),
        )
        assert {c.cltr_id for c in res_2026.classificacoes_por_codigo_informado} == expected_2026

        res_2027 = engine.analyze_product(
            ProductInput(
                f"COL-27-{cltr_cd}",
                f"Teste colisão {cltr_cd} em 2027",
                "10063021",
                cclasstrib_informado=cltr_cd,
                cst_informado=cst,
            ),
            date(2027, 6, 1),
        )
        assert {c.cltr_id for c in res_2027.classificacoes_por_codigo_informado} == expected_2027
        tributos_sets = [set(c.tributos) for c in res_2027.classificacoes_por_codigo_informado]
        assert any("IS" in t for t in tributos_sets)
        assert any("CBS" in t for t in tributos_sets)


def test_group_e_no_ncm_restriction_and_official_rejection(engine) -> None:
    # NCM comprovadamente sem linha em ncm_aplicavel (01012100) -> 000001 não atribuído automaticamente
    res_sem_beneficio = engine.analyze_product(
        ProductInput("SNCM-001-REAL", "Reprodutor de raça pura", "01012100"),
        date(2026, 6, 1),
    )
    assert res_sem_beneficio.classificacoes_candidatas == ()
    assert res_sem_beneficio.resultado_enquadramento == ResultadoEnquadramento.PENDENTE
    assert any("000001" in p for p in res_sem_beneficio.pendencias)

    # Achado empírico sobre TC-E01 (85171300): na base 1.7.3 existem 2 candidatos em ncm_aplicavel (19 e 42)
    res_8517 = engine.analyze_product(
        ProductInput("SNCM-001", "Smartphone 128GB", "85171300"),
        date(2026, 6, 1),
    )
    assert {c.cltr_id for c in res_8517.classificacoes_candidatas} == {19, 42}
    assert res_8517.resultado_enquadramento == ResultadoEnquadramento.PENDENTE

    # TC-E02: 200002 (cltr_id=13) sem ncm_aplicavel -> ACEITA tecnicamente, mas PENDENTE
    res_e02 = engine.analyze_product(
        ProductInput(
            "SNCM-002",
            "Arroz 5kg",
            "10063021",
            cclasstrib_informado="200002",
            tributo_alvo="CBS",
            tipo_dfe_codigo=55,
        ),
        date(2026, 6, 1),
    )
    assert len(res_e02.classificacoes_por_codigo_informado) == 1
    assert res_e02.classificacoes_por_codigo_informado[0].possui_restricao_ncm_aplicavel is False
    assert res_e02.validacao_tecnica_receita == ValidacaoTecnicaReceita.ACEITA
    assert res_e02.resultado_enquadramento == ResultadoEnquadramento.PENDENTE

    # TC-E03: 10063021 + 200034 rejeitado pela crítica A/E/S -> DIVERGENTE
    res_e03 = engine.analyze_product(
        ProductInput(
            "SNCM-003",
            "Arroz 5kg",
            "10063021",
            cclasstrib_informado="200034",
            tipo_dfe_codigo=55,
        ),
        date(2026, 6, 1),
    )
    assert res_e03.validacao_tecnica_receita == ValidacaoTecnicaReceita.REJEITADA
    assert res_e03.resultado_enquadramento == ResultadoEnquadramento.DIVERGENTE


def test_simulation_trtr_43_expired_ncm_dfe_mismatch_and_2027_coverage(engine) -> None:
    # TRTR_ID = 43 (221001) -> SIMULACAO
    res_sim = engine.analyze_product(
        ProductInput("SIM-001", "Locação imóvel", "10063021", cclasstrib_informado="221001"),
        date(2026, 6, 1),
    )
    assert res_sim.resultado_enquadramento == ResultadoEnquadramento.SIMULACAO

    # NCM 65061000 expirado em 2026-02-01 -> DIVERGENTE
    res_exp = engine.analyze_product(
        ProductInput("VIG-004", "Capacete", "65061000", tipo_dfe_codigo=55),
        date(2026, 2, 1),
    )
    assert res_exp.ncm_vigente_na_data is False
    assert res_exp.resultado_enquadramento == ResultadoEnquadramento.DIVERGENTE

    # NFC-e 65 incompatível com 515001 -> DIVERGENTE
    res_dfe = engine.analyze_product(
        ProductInput("DFE-002", "Arroz agro", "10063021", cclasstrib_informado="515001", tipo_dfe_codigo=65),
        date(2026, 6, 1),
    )
    assert res_dfe.validacao_tecnica_receita == ValidacaoTecnicaReceita.REJEITADA
    assert res_dfe.resultado_enquadramento == ResultadoEnquadramento.DIVERGENTE

    # 2027-02-02 -> NAO_COBERTO_PELA_BASE com cobertura dupla PARCIAL / FUNDAMENTO_PARCIAL
    res_2027 = engine.analyze_product(
        ProductInput("TRAN-004", "Cerveja 350ml", "22030000", tipo_dfe_codigo=55),
        date(2027, 2, 2),
    )
    assert res_2027.resultado_enquadramento == ResultadoEnquadramento.NAO_COBERTO_PELA_BASE
    assert res_2027.cobertura.cobertura_release_oficial == CoberturaReleaseOficial.PARCIAL
    assert res_2027.cobertura.cobertura_normativa == CoberturaNormativa.FUNDAMENTO_PARCIAL


def test_5c11_unlinked_classifications_separated_informative_and_no_false_absence(engine) -> None:
    """Valida todos os requisitos da Etapa 5C.1.1 para classificações sem vínculo NCM_APLICAVEL."""
    # Caso complementar 5C11-01: NCM 01012100 (sem correspondência em NCM_APLICAVEL)
    res_0101 = engine.analyze_product(
        ProductInput("5C11-01", "Reprodutor de raça pura", "01012100"),
        date(2026, 6, 1),
    )
    d_0101 = res_0101.to_dict()
    assert d_0101["CANDIDATOS_COM_RESTRICAO_NCM"] == []
    unlinked = d_0101["CLASSIFICACOES_SEM_VINCULO_NCM_APLICAVEL"]
    # 129 classificações vigentes IBS/CBS não exclusivas de NBS em 2026-06-01
    assert len(unlinked) == 129
    assert res_0101.resultado_enquadramento == ResultadoEnquadramento.PENDENTE
    assert "nenhuma classificação aplicável" not in res_0101.justificativa_tecnica.lower()
    assert all("nenhuma classificação aplicável" not in p.lower() for p in res_0101.pendencias)

    by_id_unlinked = {item["cltr_id"]: item for item in unlinked}
    # 000001 (cltr_id=1) aparece na coleção informativa, nunca atribuído automaticamente
    assert 1 in by_id_unlinked
    assert by_id_unlinked[1]["cltr_cd"] == "000001"
    assert set(by_id_unlinked[1]["tributos"]) == {"CBS", "IBSUF", "IBSMun"}
    assert by_id_unlinked[1]["limitacoes_aplicacao"]

    # 200002 (cltr_id=13) preserva condições adicionais e fundamentação legal (Art. 110)
    assert 13 in by_id_unlinked
    assert by_id_unlinked[13]["cltr_cd"] == "200002"
    assert by_id_unlinked[13]["fundamentacao_legal"] == "Art. 110"
    assert by_id_unlinked[13]["outras_condicoes_identificadas"]

    # 221001 (cltr_id=67, TRTR_ID=43) traz alerta explícito de registro fictício em limitacoes_aplicacao
    assert 67 in by_id_unlinked
    assert any("TRTR_ID=43" in lim for lim in by_id_unlinked[67]["limitacoes_aplicacao"])

    # Caso complementar 5C11-02: NCM 85171300 (2 correspondências específicas + coleção informativa separada)
    res_8517 = engine.analyze_product(
        ProductInput("5C11-02", "Smartphone 128GB", "85171300"),
        date(2026, 6, 1),
    )
    d_8517 = res_8517.to_dict()
    assert {c["cltr_id"] for c in d_8517["CANDIDATOS_COM_RESTRICAO_NCM"]} == {19, 42}
    assert len(d_8517["CLASSIFICACOES_SEM_VINCULO_NCM_APLICAVEL"]) == 129
    # Nenhuma sobreposição de cltr_id entre as duas coleções
    ids_com_ncm = {c["cltr_id"] for c in d_8517["CANDIDATOS_COM_RESTRICAO_NCM"]}
    ids_sem_ncm = {c["cltr_id"] for c in d_8517["CLASSIFICACOES_SEM_VINCULO_NCM_APLICAVEL"]}
    assert ids_com_ncm.isdisjoint(ids_sem_ncm)

