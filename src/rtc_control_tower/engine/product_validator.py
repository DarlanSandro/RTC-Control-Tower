"""Validação cadastral básica do produto sem inferências jurídicas."""

from __future__ import annotations

import re

from rtc_control_tower.engine.engine_result import (
    DestinacaoAnimal,
    FinalidadeProduto,
    OrigemInformacaoFinalidade,
    ProductInput,
    ProductValidationReport,
    StatusVerificacaoFinalidade,
    TipoDestinacaoAnimal,
)

_NCM_8_DIGITS_RE = re.compile(r"^\d{8}$")


def _clean_ncm(raw_ncm: str | None) -> str | None:
    if raw_ncm is None:
        return None
    stripped = raw_ncm.strip().replace(".", "").replace(" ", "")
    return stripped or None


def _parse_finalidade(raw: str | None) -> tuple[FinalidadeProduto, str | None]:
    if raw is None or not raw.strip():
        return (FinalidadeProduto.NAO_INFORMADO, None)
    key = raw.strip().upper()
    try:
        return (FinalidadeProduto(key), None)
    except ValueError:
        return (
            FinalidadeProduto.NAO_INFORMADO,
            f"FINALIDADE_PRODUTO inválida '{raw}'. Valores permitidos: {[e.value for e in FinalidadeProduto]}.",
        )


def _parse_destinacao_animal(raw: str | None) -> tuple[DestinacaoAnimal | None, str | None]:
    if raw is None or not raw.strip():
        return (None, None)
    key = raw.strip().upper()
    try:
        return (DestinacaoAnimal(key), None)
    except ValueError:
        return (
            DestinacaoAnimal.NAO_INFORMADO,
            f"DESTINACAO_ANIMAL inválida '{raw}'. Valores permitidos: {[e.value for e in DestinacaoAnimal]}.",
        )


def _parse_tipo_destinacao_animal(
    raw: str | None,
) -> tuple[TipoDestinacaoAnimal | None, str | None]:
    if raw is None or not raw.strip():
        return (None, None)
    key = raw.strip().upper()
    try:
        return (TipoDestinacaoAnimal(key), None)
    except ValueError:
        return (
            TipoDestinacaoAnimal.NAO_INFORMADO,
            f"TIPO_DESTINACAO_ANIMAL inválido '{raw}'. Valores permitidos: {[e.value for e in TipoDestinacaoAnimal]}.",
        )


def validate_product_input(product: ProductInput) -> ProductValidationReport:
    """Valida dados cadastrais básicos preservando zeros à esquerda e procedência."""
    erros: list[str] = []
    ausentes: list[str] = []
    pendencias: list[str] = []

    if not product.cod_produto or not product.cod_produto.strip():
        erros.append("COD_PRODUTO é obrigatório.")
    if not product.descricao_produto or not product.descricao_produto.strip():
        erros.append("DESCRICAO_PRODUTO é obrigatório.")

    ncm_clean = _clean_ncm(product.ncm)
    ncm_ok = False
    if ncm_clean is None:
        ausentes.append("NCM")
        pendencias.append("NCM não informado: impossível localizar candidatos por NCM.")
    elif not _NCM_8_DIGITS_RE.match(ncm_clean):
        erros.append(
            f"NCM '{product.ncm}' inválido: a consulta determinística exige NCM completo de 8 dígitos numéricos."
        )
    else:
        ncm_ok = True

    finalidade, fin_err = _parse_finalidade(product.finalidade_produto)
    if fin_err:
        erros.append(fin_err)

    destinacao, dest_err = _parse_destinacao_animal(product.destinacao_animal)
    if dest_err:
        erros.append(dest_err)

    tipo_dest, tipo_dest_err = _parse_tipo_destinacao_animal(product.tipo_destinacao_animal)
    if tipo_dest_err:
        erros.append(tipo_dest_err)

    if finalidade == FinalidadeProduto.NAO_INFORMADO:
        ausentes.append("FINALIDADE_PRODUTO")
        origem_fin = OrigemInformacaoFinalidade.NAO_APLICAVEL
        status_verif = StatusVerificacaoFinalidade.NAO_APLICAVEL
    else:
        origem_fin = (
            product.origem_informacao_finalidade
            or OrigemInformacaoFinalidade.DECLARACAO_USUARIO
        )
        status_verif = (
            product.status_verificacao_finalidade
            or StatusVerificacaoFinalidade.NAO_VERIFICADA
        )

    # DESTINACAO_ANIMAL e TIPO_DESTINACAO_ANIMAL são condicionais exclusivamente a ALIMENTACAO_ANIMAL
    if finalidade == FinalidadeProduto.ALIMENTACAO_ANIMAL:
        if destinacao is None or destinacao == DestinacaoAnimal.NAO_INFORMADO:
            ausentes.append("DESTINACAO_ANIMAL")
            pendencias.append(
                "FINALIDADE_PRODUTO=ALIMENTACAO_ANIMAL exige DESTINACAO_ANIMAL para distinguir animais domésticos (pet) de produção agropecuária."
            )
        if destinacao == DestinacaoAnimal.PRODUCAO_AGROPECUARIA and (
            tipo_dest is None or tipo_dest == TipoDestinacaoAnimal.NAO_INFORMADO
        ):
            ausentes.append("TIPO_DESTINACAO_ANIMAL")
            pendencias.append(
                "DESTINACAO_ANIMAL=PRODUCAO_AGROPECUARIA requer TIPO_DESTINACAO_ANIMAL para confirmar destinação direta à alimentação animal ou fabricação de ração (Anexo IX, item 19)."
            )

    if product.tipo_dfe_codigo is None:
        ausentes.append("TIPO_DFE")
        pendencias.append(
            "Tipo de documento fiscal (TIPO_DFE) não informado: NF-e (55) e NFC-e (65) não são presumidos; compatibilidade de DF-e não validada."
        )

    possui_texto_livre = bool(
        product.caracteristicas_complementares
        and product.caracteristicas_complementares.strip()
    )
    if possui_texto_livre:
        pendencias.append(
            "CARACTERISTICAS_COMPLEMENTARES contém texto livre auxiliar: não é interpretado automaticamente como comprovação jurídica."
        )

    return ProductValidationReport(
        valido=len(erros) == 0,
        ncm_normalizado=ncm_clean,
        ncm_possui_8_digitos=ncm_ok,
        finalidade_normalizada=finalidade,
        destinacao_animal_normalizada=destinacao,
        tipo_destinacao_animal_normalizado=tipo_dest,
        origem_informacao_finalidade=origem_fin,
        status_verificacao_finalidade=status_verif,
        possui_texto_livre_complementar=possui_texto_livre,
        erros_validacao=tuple(erros),
        dados_ausentes=tuple(ausentes),
        pendencias_cadastrais=tuple(pendencias),
    )
