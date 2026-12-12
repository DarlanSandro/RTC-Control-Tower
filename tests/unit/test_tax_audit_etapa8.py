"""Testes unitários da camada tax_audit — foco exclusivo em Reforma Tributária (IBS/CBS/IS)."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace

from rtc_control_tower.engine.engine_result import ValidacaoTecnicaReceita
from rtc_control_tower.ingestion import parse_and_validate_upload
from rtc_control_tower.tax_audit import compare_group_b


def _mock_engine_result(accepted_code: str, cst: str) -> SimpleNamespace:
    cand = SimpleNamespace(
        cltr_id=45,
        cltr_cd=accepted_code,
        cst=cst,
        critica_tecnica=SimpleNamespace(status=ValidacaoTecnicaReceita.ACEITA),
    )
    return SimpleNamespace(
        data_referencia=date(2026, 6, 1),
        release=SimpleNamespace(source_tag="1.7.3"),
        classificacoes_candidatas=(cand,),
        classificacoes_sem_vinculo_ncm_aplicavel=(),
    )


def test_group_b_comparator_flags_000001_when_official_benefit_exists() -> None:
    """Cadastro com 000001 (integral) sinaliza divergência média quando há benefício específico aceito (ex.: Azeite de Dendê -> 200034)."""
    csv_bytes = (
        "COD_PRODUTO;DESCRICAO_PRODUTO;NCM;FINALIDADE_PRODUTO;CST_IBS_CBS_ATUAL;CCLASS_TRIB_ATUAL\n"
        "0017;AZEITE DE DENDE 500ML;15111000;ALIMENTACAO_HUMANA;000;000001\n"
    ).encode("utf-8")

    preview = parse_and_validate_upload("reforma.csv", csv_bytes)
    eng = _mock_engine_result("200034", "200")
    divs = compare_group_b(preview.accepted_rows[0], eng)  # type: ignore[arg-type]

    assert len(divs) == 2  # CCLASS_TRIB_ATUAL (media) + CST_IBS_CBS_ATUAL (alta)
    by_field = {d.campo_grupo_b: d for d in divs}
    assert by_field["CCLASS_TRIB_ATUAL"].severidade == "media"
    assert "200034" in by_field["CCLASS_TRIB_ATUAL"].valor_referencia_ou_esperado
    assert all(d.tributo == "IBS_CBS" for d in divs)
