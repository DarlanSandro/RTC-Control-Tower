"""Testes unitários do dataset sintético da demonstração pública (Etapa 12)."""

from __future__ import annotations

from rtc_control_tower.ingestion import (
    PUBLIC_DEMO_MAX_PRODUCTS,
    load_public_demo_preview,
)


def test_public_demo_dataset_is_valid_synthetic_and_contains_arroz_humano_vs_pet() -> None:
    """Dataset demo curado tem 24 itens conferidos (<= 30), zeros à esquerda e par arroz humano x arroz pet."""
    preview = load_public_demo_preview()
    assert preview.total_rows == 24
    assert preview.total_rows <= PUBLIC_DEMO_MAX_PRODUCTS
    assert len(preview.accepted_rows) == 24
    assert len(preview.rejected_rows) == 0

    by_code = {r.cod_produto_original: r for r in preview.rows}
    assert "0001" in by_code and "0002" in by_code
    assert by_code["0001"].ncm_normalizado == "10063021"
    assert by_code["0002"].ncm_normalizado == "10063021"
    assert by_code["0001"].finalidade_normalizada == "ALIMENTACAO_HUMANA"
    assert by_code["0002"].finalidade_normalizada == "ALIMENTACAO_ANIMAL"

    # Contém divergências reais conferidas (ex.: 0017 Azeite de Dendê, 0018 Batata pré-frita, 0024 NCM inválido)
    assert by_code["0017"].group_b_payload.get("CCLASS_TRIB_ATUAL") == "000001"
    assert by_code["0018"].group_b_payload.get("CCLASS_TRIB_ATUAL") == "200034"
    assert by_code["0024"].ncm_original == "00000000"

    # Todos os registros marcados como demonstração anonimizada
    assert all("(DEMO)" in r.descricao_original for r in preview.rows)
