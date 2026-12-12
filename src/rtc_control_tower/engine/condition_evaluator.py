"""Avaliador determinístico das condições legais por escopo e ramos alternativos (Etapas 5C.2, 5C.2.1 e 5C.2.2).

- Separa rigorosamente ESCOPO_CONDICAO (PRODUTO, OPERACAO, FORNECEDOR, ADQUIRENTE, DOCUMENTAL, REGULATORIO).
- Exige TIPO_DESTINACAO_ANIMAL para demonstrar destinação direta no Anexo IX, item 19 (200038 e 515001).
- Reestrutura 515001 (Art. 138, § 2º) em 4 ramos jurídicos alternativos independentes (Ramos A, B, C e D),
  separando as hipóteses de encerramento do § 5º (alíneas 'a') e do § 9º (alíneas 'b'), bem como a
  limitação do § 3º (exclusiva dos Ramos B e D).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import Enum

from rtc_control_tower.engine.engine_result import (
    CandidateClassification,
    CategoriaRelatorio,
    DestinacaoAnimal,
    FinalidadeProduto,
    OperationalContext,
    ProductInput,
    ProductValidationReport,
    ResultadoEnquadramento,
    StatusVerificacaoFinalidade,
    TipoDestinacaoAnimal,
    ValidacaoTecnicaReceita,
)


class ConditionEvaluationState(str, Enum):
    """Estados individuais de avaliação de uma condição legal."""

    SATISFEITA = "SATISFEITA"
    NAO_SATISFEITA = "NAO_SATISFEITA"
    INFORMACAO_INSUFICIENTE = "INFORMACAO_INSUFICIENTE"
    NAO_APLICAVEL = "NAO_APLICAVEL"
    NAO_IMPLEMENTADA = "NAO_IMPLEMENTADA"


class ConditionScope(str, Enum):
    """Escopo jurídico-operacional da condição avaliada (ESCOPO_CONDICAO)."""

    PRODUTO = "PRODUTO"
    OPERACAO = "OPERACAO"
    FORNECEDOR = "FORNECEDOR"
    ADQUIRENTE = "ADQUIRENTE"
    DOCUMENTAL = "DOCUMENTAL"
    REGULATORIO = "REGULATORIO"


class DeferralStatus(str, Enum):
    """Estados do ciclo de vida do diferimento (STATUS_DIFERIMENTO)."""

    NAO_AVALIADO = "NAO_AVALIADO"
    ELEGIVEL = "ELEGIVEL"
    ATIVO = "ATIVO"
    ENCERRADO = "ENCERRADO"
    NAO_APLICAVEL = "NAO_APLICAVEL"


class ConditionType(str, Enum):
    """Tipos de condição avaliáveis no motor determinístico."""

    REGISTRO_FICTICIO_SIMULACAO = "REGISTRO_FICTICIO_SIMULACAO"
    VIGENCIA_COBERTURA_BASE = "VIGENCIA_COBERTURA_BASE"
    COMPATIBILIDADE_NCM_CRITICA_OFICIAL = "COMPATIBILIDADE_NCM_CRITICA_OFICIAL"
    COMPATIBILIDADE_DFE = "COMPATIBILIDADE_DFE"
    FINALIDADE_PRODUTO = "FINALIDADE_PRODUTO"
    DESTINACAO_ANIMAL = "DESTINACAO_ANIMAL"
    DESTINACAO_DIRETA_ANIMAL = "DESTINACAO_DIRETA_ANIMAL"
    REGISTRO_REGULATORIO_MAPA = "REGISTRO_REGULATORIO_MAPA"
    CARACTERISTICA_FISICA_OU_COMPOSICAO = "CARACTERISTICA_FISICA_OU_COMPOSICAO"
    TOMADOR_ESPECIFICO = "TOMADOR_ESPECIFICO"
    CONDICAO_FORNECEDOR_REGIME_REGULAR = "CONDICAO_FORNECEDOR_REGIME_REGULAR"
    CONDICAO_ADQUIRENTE_DIFERIMENTO = "CONDICAO_ADQUIRENTE_DIFERIMENTO"
    CONDICAO_OPERACIONAL_DIFERIMENTO = "CONDICAO_OPERACIONAL_DIFERIMENTO"
    ENCERRAMENTO_DIFERIMENTO_PAR_5 = "ENCERRAMENTO_DIFERIMENTO_PAR_5"
    ENCERRAMENTO_DIFERIMENTO_PAR_9 = "ENCERRAMENTO_DIFERIMENTO_PAR_9"
    CONDICAO_OPERACIONAL_GERAL = "CONDICAO_OPERACIONAL_GERAL"
    CONDICAO_TEXTUAL_NAO_ESTRUTURADA = "CONDICAO_TEXTUAL_NAO_ESTRUTURADA"


@dataclass(frozen=True)
class ConditionEvaluation:
    """Resultado rastreável da avaliação de uma única condição legal."""

    condition_id: str
    descricao: str
    cltr_id: int
    tributos: tuple[str, ...]
    tipo_condicao: ConditionType
    escopo_condicao: ConditionScope
    informacao_necessaria: str
    informacao_fornecida: str | None
    origem_informacao: str
    estado: ConditionEvaluationState
    justificativa: str
    fundamentacao_legal: str | None
    referencia_fonte: str
    limitacao_conhecida: str | None = None


@dataclass(frozen=True)
class LegalBranchEvaluation:
    """Avaliação independente de um ramo jurídico alternativo (ex.: Ramos A, B, C e D do Art. 138, § 2º)."""

    branch_id: str
    descricao: str
    dispositivo_legal: str
    resultado_ramo: ResultadoEnquadramento
    condicoes_ramo: tuple[ConditionEvaluation, ...]
    justificativa_ramo: str


@dataclass(frozen=True)
class DeferralLifecycleEvaluation:
    """Ciclo de vida separado do diferimento (elegibilidade, manutenção, encerramento e status)."""

    elegibilidade_diferimento: ConditionEvaluationState
    manutencao_diferimento: ConditionEvaluationState
    evento_encerramento_diferimento: str | None
    status_diferimento: DeferralStatus
    ramo_aplicavel: str | None
    nota_inciso_ii_par_9_vetado: str
    justificativa: str


@dataclass(frozen=True)
class ClassificationEligibility:
    """Elegibilidade individual de uma classificação candidata após avaliar todas as suas condições."""

    cltr_id: int
    cltr_cd: str
    cst: str
    tributos: tuple[str, ...]
    validacao_tecnica_receita: ValidacaoTecnicaReceita
    resultado_classificacao: ResultadoEnquadramento
    categoria_relatorio: CategoriaRelatorio
    condicoes_avaliadas: tuple[ConditionEvaluation, ...]
    condicoes_satisfeitas: int
    condicoes_nao_satisfeitas: int
    condicoes_insuficientes: int
    condicoes_nao_implementadas: int
    justificativa_global: str
    ramos_alternativos: tuple[LegalBranchEvaluation, ...] = ()
    ciclo_vida_diferimento: DeferralLifecycleEvaluation | None = None


def _eval_mapa_condition(
    *,
    cltr_id: int,
    tributos: tuple[str, ...],
    ctx: OperationalContext | None,
) -> ConditionEvaluation:
    """Avalia o requisito regulatório MAPA: vinculado ao § 1º para 200038; sem bloqueio automático em 515001."""
    origem = (
        "CENARIO_SIMULADO_TESTE"
        if (ctx and ctx.cenario_simulado_para_teste)
        else ("DECLARACAO_USUARIO" if ctx else "NAO_INFORMADA")
    )

    # Para 515001 (CLTR_ID=98): NÃO transportar automaticamente a exigência do § 1º como restrição impeditiva
    if cltr_id == 98:
        info_forn = (
            None
            if ctx is None
            else f"registro_mapa_exigido={ctx.registro_mapa_exigido}; registro_mapa_confirmado={ctx.registro_mapa_confirmado}"
        )
        return ConditionEvaluation(
            condition_id="CONDICAO_REGULATORIA_DIFERIMENTO",
            descricao="Relação entre requisito regulatório do MAPA (Art. 138, § 1º) e o diferimento (Art. 138, § 2º).",
            cltr_id=98,
            tributos=tributos,
            tipo_condicao=ConditionType.REGISTRO_REGULATORIO_MAPA,
            escopo_condicao=ConditionScope.REGULATORIO,
            informacao_necessaria="Validação jurídica/regulamentar sobre eventual aplicabilidade do § 1º ao diferimento do § 2º",
            informacao_fornecida=info_forn,
            origem_informacao=origem,
            estado=ConditionEvaluationState.NAO_APLICAVEL,
            justificativa=(
                "O Art. 138, § 1º vincula expressamente o registro no MAPA ('quando exigido') à redução de 60% do caput. "
                "Não é transportado automaticamente como restrição impeditiva aos ramos de diferimento do § 2º; "
                "eventual extensão permanece como pendência de validação jurídica/regulamentar."
            ),
            fundamentacao_legal="LC 214/2025, Art. 138, § 1º vs. § 2º",
            referencia_fonte="LC 214/2025 (redação consolidada)",
            limitacao_conhecida="Pendência de validação jurídica; não cria bloqueio automático para 515001.",
        )

    cond_id = "CONDICAO_REGISTRO_MAPA_REDUCAO_60" if cltr_id == 49 else f"CLTR{cltr_id}-REGISTRO-MAPA"
    if ctx is None or ctx.registro_mapa_exigido is None:
        return ConditionEvaluation(
            condition_id=cond_id,
            descricao="Registro como insumo agropecuário ou aquícola no MAPA, quando exigido para redução de 60% (Art. 138, § 1º).",
            cltr_id=cltr_id,
            tributos=tributos,
            tipo_condicao=ConditionType.REGISTRO_REGULATORIO_MAPA,
            escopo_condicao=ConditionScope.REGULATORIO,
            informacao_necessaria="Confirmar se a categoria do insumo exige registro no MAPA e, em caso afirmativo, confirmar registro ativo",
            informacao_fornecida=None,
            origem_informacao="NAO_INFORMADA",
            estado=ConditionEvaluationState.INFORMACAO_INSUFICIENTE,
            justificativa=(
                "Não foi informado se a categoria do insumo exige registro no MAPA ('quando exigido', Art. 138, § 1º). "
                "Ausência de comprovante não implica inexistência de registro nem exigibilidade automática."
            ),
            fundamentacao_legal="LC 214/2025, Art. 138, § 1º",
            referencia_fonte="LC 214/2025 (redação consolidada) / MAPA",
            limitacao_conhecida="A base oficial 1.7.3 não mapeia quais itens do Anexo IX exigem registro no MAPA.",
        )

    if ctx.registro_mapa_exigido is False:
        return ConditionEvaluation(
            condition_id=cond_id,
            descricao="Registro como insumo agropecuário ou aquícola no MAPA, quando exigido para redução de 60% (Art. 138, § 1º).",
            cltr_id=cltr_id,
            tributos=tributos,
            tipo_condicao=ConditionType.REGISTRO_REGULATORIO_MAPA,
            escopo_condicao=ConditionScope.REGULATORIO,
            informacao_necessaria="Registro no MAPA quando exigido",
            informacao_fornecida="registro_mapa_exigido=False",
            origem_informacao=origem,
            estado=ConditionEvaluationState.NAO_APLICAVEL,
            justificativa="Registro no MAPA informado como não exigido para esta categoria de insumo.",
            fundamentacao_legal="LC 214/2025, Art. 138, § 1º",
            referencia_fonte="LC 214/2025 (redação consolidada) / MAPA",
        )

    if ctx.registro_mapa_confirmado is None:
        return ConditionEvaluation(
            condition_id=cond_id,
            descricao="Registro como insumo agropecuário ou aquícola no MAPA, quando exigido para redução de 60% (Art. 138, § 1º).",
            cltr_id=cltr_id,
            tributos=tributos,
            tipo_condicao=ConditionType.REGISTRO_REGULATORIO_MAPA,
            escopo_condicao=ConditionScope.REGULATORIO,
            informacao_necessaria="Comprovação de registro ativo no MAPA (exigido para esta categoria de insumo)",
            informacao_fornecida="registro_mapa_exigido=True; registro_mapa_confirmado=None",
            origem_informacao=origem,
            estado=ConditionEvaluationState.INFORMACAO_INSUFICIENTE,
            justificativa="Registro no MAPA é exigido, mas a comprovação ainda não foi fornecida (não se presume inexistência).",
            fundamentacao_legal="LC 214/2025, Art. 138, § 1º",
            referencia_fonte="LC 214/2025 (redação consolidada) / MAPA",
        )

    if ctx.registro_mapa_confirmado is False:
        return ConditionEvaluation(
            condition_id=cond_id,
            descricao="Registro como insumo agropecuário ou aquícola no MAPA, quando exigido para redução de 60% (Art. 138, § 1º).",
            cltr_id=cltr_id,
            tributos=tributos,
            tipo_condicao=ConditionType.REGISTRO_REGULATORIO_MAPA,
            escopo_condicao=ConditionScope.REGULATORIO,
            informacao_necessaria="Registro ativo no MAPA",
            informacao_fornecida="registro_mapa_exigido=True; registro_mapa_confirmado=False",
            origem_informacao=origem,
            estado=ConditionEvaluationState.NAO_SATISFEITA,
            justificativa="Registro no MAPA é exigido pelo Art. 138, § 1º e foi informado como inexistente.",
            fundamentacao_legal="LC 214/2025, Art. 138, § 1º",
            referencia_fonte="LC 214/2025 (redação consolidada) / MAPA",
        )

    return ConditionEvaluation(
        condition_id=cond_id,
        descricao="Registro como insumo agropecuário ou aquícola no MAPA, quando exigido para redução de 60% (Art. 138, § 1º).",
        cltr_id=cltr_id,
        tributos=tributos,
        tipo_condicao=ConditionType.REGISTRO_REGULATORIO_MAPA,
        escopo_condicao=ConditionScope.REGULATORIO,
        informacao_necessaria="Registro ativo no MAPA",
        informacao_fornecida="registro_mapa_exigido=True; registro_mapa_confirmado=True",
        origem_informacao=origem,
        estado=ConditionEvaluationState.SATISFEITA,
        justificativa="Registro ativo no MAPA informado como atendido.",
        fundamentacao_legal="LC 214/2025, Art. 138, § 1º",
        referencia_fonte="LC 214/2025 (redação consolidada) / MAPA",
    )


def _eval_anexo_ix_item_19_product_conditions(
    *,
    cltr_id: int,
    tributos: tuple[str, ...],
    validation: ProductValidationReport,
    fdlg_base: str,
) -> list[ConditionEvaluation]:
    """Avalia as 3 condições de PRODUTO do Anexo IX, item 19 (finalidade, exclusão pet, destinação direta)."""
    fin = validation.finalidade_normalizada
    dest = validation.destinacao_animal_normalizada
    tipo_dest = validation.tipo_destinacao_animal_normalizado
    orig_fin = validation.origem_informacao_finalidade.value
    conds: list[ConditionEvaluation] = []

    # 1. Finalidade animal
    if fin == FinalidadeProduto.NAO_INFORMADO:
        fa_state = ConditionEvaluationState.INFORMACAO_INSUFICIENTE
        fa_just = "FINALIDADE_PRODUTO não informada para avaliar destinação à alimentação animal/ração."
    elif fin == FinalidadeProduto.ALIMENTACAO_ANIMAL:
        fa_state = ConditionEvaluationState.SATISFEITA
        fa_just = "FINALIDADE_PRODUTO=ALIMENTACAO_ANIMAL compatível com o Anexo IX, item 19."
    else:
        fa_state = ConditionEvaluationState.NAO_SATISFEITA
        fa_just = f"FINALIDADE_PRODUTO={fin.value} não atende à destinação de alimentação animal/ração do Anexo IX, item 19."

    conds.append(
        ConditionEvaluation(
            condition_id=f"CLTR{cltr_id}-FINALIDADE-ANIMAL",
            descricao="Finalidade vinculada à alimentação animal ou fabricação de ração (Anexo IX, item 19).",
            cltr_id=cltr_id,
            tributos=tributos,
            tipo_condicao=ConditionType.FINALIDADE_PRODUTO,
            escopo_condicao=ConditionScope.PRODUTO,
            informacao_necessaria="FINALIDADE_PRODUTO == ALIMENTACAO_ANIMAL",
            informacao_fornecida=None if fin == FinalidadeProduto.NAO_INFORMADO else fin.value,
            origem_informacao=orig_fin,
            estado=fa_state,
            justificativa=fa_just,
            fundamentacao_legal=fdlg_base,
            referencia_fonte="rtc_reference.anexo (anxo_id=279)",
        )
    )

    # 2. Exclusão de animais domésticos (pet)
    if dest is None or dest == DestinacaoAnimal.NAO_INFORMADO:
        da_state = (
            ConditionEvaluationState.NAO_APLICAVEL
            if fa_state == ConditionEvaluationState.NAO_SATISFEITA
            else ConditionEvaluationState.INFORMACAO_INSUFICIENTE
        )
        da_just = (
            "DESTINACAO_ANIMAL não aplicável porque a finalidade já é incompatível."
            if da_state == ConditionEvaluationState.NAO_APLICAVEL
            else "DESTINACAO_ANIMAL não informada; necessário excluir animais domésticos (pet)."
        )
    elif dest == DestinacaoAnimal.ANIMAIS_DOMESTICOS:
        da_state = ConditionEvaluationState.NAO_SATISFEITA
        da_just = "Anexo IX, item 19 exclui expressamente animais domésticos ('exceto de animais domésticos')."
    elif dest == DestinacaoAnimal.PRODUCAO_AGROPECUARIA:
        da_state = ConditionEvaluationState.SATISFEITA
        da_just = "DESTINACAO_ANIMAL=PRODUCAO_AGROPECUARIA atende à exclusão de animais domésticos."
    else:
        da_state = ConditionEvaluationState.INFORMACAO_INSUFICIENTE
        da_just = f"DESTINACAO_ANIMAL={dest.value} exige revisão para confirmar enquadramento agropecuário/aquícola."

    conds.append(
        ConditionEvaluation(
            condition_id=f"CLTR{cltr_id}-EXCLUSAO-ANIMAIS-DOMESTICOS",
            descricao="Exclusão de animais domésticos (pet) prevista literalmente no Anexo IX, item 19.",
            cltr_id=cltr_id,
            tributos=tributos,
            tipo_condicao=ConditionType.DESTINACAO_ANIMAL,
            escopo_condicao=ConditionScope.PRODUTO,
            informacao_necessaria="DESTINACAO_ANIMAL == PRODUCAO_AGROPECUARIA (exceto ANIMAIS_DOMESTICOS)",
            informacao_fornecida=None if dest is None else dest.value,
            origem_informacao=orig_fin,
            estado=da_state,
            justificativa=da_just,
            fundamentacao_legal=fdlg_base,
            referencia_fonte="rtc_reference.anexo (anxo_id=279)",
        )
    )

    # 3. Destinação DIRETA à alimentação animal ou à fabricação de ração (TIPO_DESTINACAO_ANIMAL)
    if (
        fa_state == ConditionEvaluationState.NAO_SATISFEITA
        or da_state == ConditionEvaluationState.NAO_SATISFEITA
    ):
        td_state = ConditionEvaluationState.NAO_APLICAVEL
        td_just = "TIPO_DESTINACAO_ANIMAL não aplicável porque finalidade ou destinação animal já é incompatível."
    elif tipo_dest is None or tipo_dest == TipoDestinacaoAnimal.NAO_INFORMADO:
        td_state = ConditionEvaluationState.INFORMACAO_INSUFICIENTE
        td_just = (
            "TIPO_DESTINACAO_ANIMAL não informado: DESTINACAO_ANIMAL=PRODUCAO_AGROPECUARIA isolada "
            "não comprova destinação direta à alimentação animal ou à fabricação de ração (descrição comercial não é usada como prova)."
        )
    elif tipo_dest in {
        TipoDestinacaoAnimal.ALIMENTACAO_DIRETA_ANIMAL,
        TipoDestinacaoAnimal.FABRICACAO_RACAO_ANIMAL,
    }:
        td_state = ConditionEvaluationState.SATISFEITA
        td_just = f"TIPO_DESTINACAO_ANIMAL={tipo_dest.value} atende à exigência de destinação direta do Anexo IX, item 19."
    else:
        td_state = ConditionEvaluationState.NAO_SATISFEITA
        td_just = f"TIPO_DESTINACAO_ANIMAL={tipo_dest.value} não corresponde a alimentação direta animal nem fabricação de ração."

    conds.append(
        ConditionEvaluation(
            condition_id=f"CLTR{cltr_id}-DESTINACAO-DIRETA-ANIMAL",
            descricao="Destinação DIRETA à alimentação animal ou à fabricação de ração animal (Anexo IX, item 19).",
            cltr_id=cltr_id,
            tributos=tributos,
            tipo_condicao=ConditionType.DESTINACAO_DIRETA_ANIMAL,
            escopo_condicao=ConditionScope.PRODUTO,
            informacao_necessaria="TIPO_DESTINACAO_ANIMAL IN (ALIMENTACAO_DIRETA_ANIMAL, FABRICACAO_RACAO_ANIMAL)",
            informacao_fornecida=None if tipo_dest is None else tipo_dest.value,
            origem_informacao=orig_fin,
            estado=td_state,
            justificativa=td_just,
            fundamentacao_legal=fdlg_base,
            referencia_fonte="rtc_reference.anexo (anxo_id=279)",
            limitacao_conhecida="Descrição comercial não é interpretada automaticamente como comprovação de destinação direta.",
        )
    )
    return conds


def _evaluate_branch_outcome(conds: list[ConditionEvaluation]) -> tuple[ResultadoEnquadramento, str]:
    nao_sat = [c for c in conds if c.estado == ConditionEvaluationState.NAO_SATISFEITA]
    insuf = [
        c
        for c in conds
        if c.estado
        in {
            ConditionEvaluationState.INFORMACAO_INSUFICIENTE,
            ConditionEvaluationState.NAO_IMPLEMENTADA,
        }
    ]
    if nao_sat:
        return (
            ResultadoEnquadramento.DIVERGENTE,
            f"Ramo incompatível nas condições: {', '.join(c.condition_id for c in nao_sat)}.",
        )
    if insuf:
        return (
            ResultadoEnquadramento.PENDENTE,
            f"Ramo pendente de informação em: {', '.join(c.condition_id for c in insuf)}.",
        )
    return (ResultadoEnquadramento.VALIDADO, "Todas as condições deste ramo jurídico alternativo foram satisfeitas.")


def _eval_encerramento_par_5(
    *, branch_prefix: str, tributos: tuple[str, ...], ctx: OperationalContext | None, origem: str
) -> ConditionEvaluation:
    """Encerramento do Art. 138, § 5º (exclusivo dos Ramos A e C — evento de encerramento, não condição positiva)."""
    enc5 = (
        ctx.encerramento_diferimento_par_5_ocorrido
        if (ctx and ctx.encerramento_diferimento_par_5_ocorrido is not None)
        else (ctx.hipotese_encerramento_diferimento if ctx else None)
    )
    sem_dfe = ctx.operacao_sem_documento_fiscal if ctx else None
    op_post = ctx.operacao_posterior_nao_diferida if ctx else None

    if sem_dfe is True or op_post is True or enc5 is True:
        state = ConditionEvaluationState.NAO_SATISFEITA
        forn = f"encerramento_par_5={enc5}; operacao_posterior_nao_diferida={op_post}; operacao_sem_dfe={sem_dfe}"
        if sem_dfe is True:
            just = "Evento de encerramento do Art. 138, § 5º, II: operação realizada sem emissão de documento fiscal."
        elif op_post is True:
            just = "Evento de encerramento do Art. 138, § 5º, I: operação posterior não abrangida pelo diferimento (ou isenta/alíquota zero)."
        else:
            just = "Evento de encerramento do diferimento previsto no Art. 138, § 5º ocorrido na operação."
    elif enc5 is False and sem_dfe is not True and op_post is not True:
        state = ConditionEvaluationState.SATISFEITA
        forn = f"encerramento_par_5=False; operacao_posterior_nao_diferida={op_post}; operacao_sem_dfe={sem_dfe}"
        just = "Ausência de evento de encerramento do diferimento do Art. 138, § 5º confirmada."
    else:
        state = ConditionEvaluationState.INFORMACAO_INSUFICIENTE
        forn = None if ctx is None else f"encerramento_par_5={enc5}; operacao_posterior_nao_diferida={op_post}; operacao_sem_dfe={sem_dfe}"
        just = "Não informado se ocorreu evento de encerramento do Art. 138, § 5º (operação posterior não diferida/isenta/zero ou sem documento fiscal)."

    return ConditionEvaluation(
        condition_id=f"{branch_prefix}-ENCERRAMENTO-PAR-5",
        descricao="Evento de encerramento do diferimento do Art. 138, § 5º (inciso I: operação posterior; inciso II: operação sem documento fiscal).",
        cltr_id=98,
        tributos=tributos,
        tipo_condicao=ConditionType.ENCERRAMENTO_DIFERIMENTO_PAR_5,
        escopo_condicao=ConditionScope.OPERACAO,
        informacao_necessaria="Ausência de evento de encerramento do Art. 138, § 5º (I e II)",
        informacao_fornecida=forn,
        origem_informacao=origem,
        estado=state,
        justificativa=just,
        fundamentacao_legal="LC 214/2025, Art. 138, § 5º, I e II (ressalvado § 8º)",
        referencia_fonte="LC 214/2025 (redação consolidada)",
    )


def _build_deferral_lifecycle(
    *,
    branches: tuple[LegalBranchEvaluation, ...],
    ctx: OperationalContext | None,
) -> DeferralLifecycleEvaluation:
    """Separa ELEGIBILIDADE_DIFERIMENTO, MANUTENCAO_DIFERIMENTO, EVENTO_ENCERRAMENTO_DIFERIMENTO e STATUS_DIFERIMENTO."""
    nota_veto = (
        "O inciso II do § 9º do art. 138 da LC 214/2025 foi vetado; "
        "nenhum evento de encerramento fictício é criado em substituição."
    )
    if ctx is None:
        return DeferralLifecycleEvaluation(
            elegibilidade_diferimento=ConditionEvaluationState.INFORMACAO_INSUFICIENTE,
            manutencao_diferimento=ConditionEvaluationState.INFORMACAO_INSUFICIENTE,
            evento_encerramento_diferimento=None,
            status_diferimento=DeferralStatus.NAO_AVALIADO,
            ramo_aplicavel=None,
            nota_inciso_ii_par_9_vetado=nota_veto,
            justificativa=(
                "Análise exclusivamente cadastral sem dados de operação, fornecedor, adquirente ou documento fiscal: "
                "STATUS_DIFERIMENTO=NAO_AVALIADO (não afirma ativo nem encerrado)."
            ),
        )

    # Verifica em cada ramo se a ELEGIBILIDADE (condições exceto encerramento) foi satisfeita
    eligible_branches: list[tuple[LegalBranchEvaluation, ConditionEvaluation]] = []
    any_pending_eligibility = False
    for b in branches:
        elig_conds = [
            c
            for c in b.condicoes_ramo
            if c.tipo_condicao
            not in {
                ConditionType.ENCERRAMENTO_DIFERIMENTO_PAR_5,
                ConditionType.ENCERRAMENTO_DIFERIMENTO_PAR_9,
            }
        ]
        enc_cond = next(
            c
            for c in b.condicoes_ramo
            if c.tipo_condicao
            in {
                ConditionType.ENCERRAMENTO_DIFERIMENTO_PAR_5,
                ConditionType.ENCERRAMENTO_DIFERIMENTO_PAR_9,
            }
        )
        if all(c.estado == ConditionEvaluationState.SATISFEITA for c in elig_conds):
            eligible_branches.append((b, enc_cond))
        elif not any(c.estado == ConditionEvaluationState.NAO_SATISFEITA for c in elig_conds):
            any_pending_eligibility = True

    if eligible_branches:
        b, enc_cond = eligible_branches[0]
        if enc_cond.estado == ConditionEvaluationState.NAO_SATISFEITA:
            if ctx.operacao_sem_documento_fiscal is True:
                evento = "ART_138_PAR_5_INC_II_OPERACAO_SEM_DOCUMENTO_FISCAL"
            elif ctx.operacao_posterior_nao_diferida is True:
                evento = "ART_138_PAR_5_INC_I_OPERACAO_POSTERIOR_NAO_DIFERIDA"
            elif enc_cond.tipo_condicao == ConditionType.ENCERRAMENTO_DIFERIMENTO_PAR_9:
                evento = "ART_138_PAR_9_INC_I_REDUCAO_CREDITOS_PRESUMIDOS_ART_168"
            else:
                evento = "ART_138_PAR_5_EVENTO_ENCERRAMENTO"
            return DeferralLifecycleEvaluation(
                elegibilidade_diferimento=ConditionEvaluationState.SATISFEITA,
                manutencao_diferimento=ConditionEvaluationState.NAO_SATISFEITA,
                evento_encerramento_diferimento=evento,
                status_diferimento=DeferralStatus.ENCERRADO,
                ramo_aplicavel=b.branch_id,
                nota_inciso_ii_par_9_vetado=nota_veto,
                justificativa=f"Elegibilidade satisfeita no {b.branch_id}, porém diferimento encerrado por {evento}.",
            )
        if enc_cond.estado == ConditionEvaluationState.SATISFEITA:
            return DeferralLifecycleEvaluation(
                elegibilidade_diferimento=ConditionEvaluationState.SATISFEITA,
                manutencao_diferimento=ConditionEvaluationState.SATISFEITA,
                evento_encerramento_diferimento=None,
                status_diferimento=DeferralStatus.ATIVO,
                ramo_aplicavel=b.branch_id,
                nota_inciso_ii_par_9_vetado=nota_veto,
                justificativa=f"Elegibilidade e manutenção satisfeitas no {b.branch_id}; nenhum evento de encerramento reportado.",
            )
        return DeferralLifecycleEvaluation(
            elegibilidade_diferimento=ConditionEvaluationState.SATISFEITA,
            manutencao_diferimento=ConditionEvaluationState.INFORMACAO_INSUFICIENTE,
            evento_encerramento_diferimento=None,
            status_diferimento=DeferralStatus.ELEGIVEL,
            ramo_aplicavel=b.branch_id,
            nota_inciso_ii_par_9_vetado=nota_veto,
            justificativa=f"Elegibilidade satisfeita no {b.branch_id}, mas sem confirmação sobre manutenção/encerramento posterior.",
        )

    if any_pending_eligibility:
        return DeferralLifecycleEvaluation(
            elegibilidade_diferimento=ConditionEvaluationState.INFORMACAO_INSUFICIENTE,
            manutencao_diferimento=ConditionEvaluationState.INFORMACAO_INSUFICIENTE,
            evento_encerramento_diferimento=None,
            status_diferimento=DeferralStatus.NAO_AVALIADO,
            ramo_aplicavel=None,
            nota_inciso_ii_par_9_vetado=nota_veto,
            justificativa="Informações operacionais insuficientes para concluir elegibilidade de qualquer ramo do diferimento.",
        )

    return DeferralLifecycleEvaluation(
        elegibilidade_diferimento=ConditionEvaluationState.NAO_SATISFEITA,
        manutencao_diferimento=ConditionEvaluationState.NAO_APLICAVEL,
        evento_encerramento_diferimento=None,
        status_diferimento=DeferralStatus.NAO_APLICAVEL,
        ramo_aplicavel=None,
        nota_inciso_ii_par_9_vetado=nota_veto,
        justificativa="Nenhuma hipótese de elegibilidade do Art. 138, § 2º (Ramos A, B, C ou D) foi atendida.",
    )


def _eval_encerramento_par_9(
    *, branch_prefix: str, tributos: tuple[str, ...], ctx: OperationalContext | None, origem: str
) -> ConditionEvaluation:
    """Encerramento do Art. 138, § 9º (exclusivo dos Ramos B e D — alíneas 'b', ajuste no crédito presumido art. 168)."""
    enc9 = (
        ctx.encerramento_diferimento_par_9_ocorrido
        if (ctx and ctx.encerramento_diferimento_par_9_ocorrido is not None)
        else (ctx.hipotese_encerramento_diferimento if ctx else None)
    )
    if enc9 is True:
        state = ConditionEvaluationState.NAO_SATISFEITA
        forn = "encerramento_par_9=True"
        just = "Encerramento do diferimento conforme Art. 138, § 9º, I (ajuste nos créditos presumidos do art. 168)."
    elif enc9 is False:
        state = ConditionEvaluationState.SATISFEITA
        forn = "encerramento_par_9=False"
        just = "Operação regular sob o regime de encerramento do Art. 138, § 9º, I (sem evento impeditivo)."
    else:
        state = ConditionEvaluationState.INFORMACAO_INSUFICIENTE
        forn = None
        just = "Situação frente ao encerramento do Art. 138, § 9º, I (redução de créditos presumidos do art. 168) não informada."

    return ConditionEvaluation(
        condition_id=f"{branch_prefix}-ENCERRAMENTO-PAR-9",
        descricao="Regime de encerramento do diferimento do Art. 138, § 9º, I (ajuste de créditos presumidos do art. 168; inciso II vetado).",
        cltr_id=98,
        tributos=tributos,
        tipo_condicao=ConditionType.ENCERRAMENTO_DIFERIMENTO_PAR_9,
        escopo_condicao=ConditionScope.OPERACAO,
        informacao_necessaria="encerramento_diferimento_par_9_ocorrido == False",
        informacao_fornecida=forn,
        origem_informacao=origem,
        estado=state,
        justificativa=just,
        fundamentacao_legal="LC 214/2025, Art. 138, § 9º, I e Art. 168, § 3º",
        referencia_fonte="LC 214/2025 (redação consolidada)",
    )


def _eval_deferral_branches_515001(
    *, tributos: tuple[str, ...], ctx: OperationalContext | None
) -> tuple[LegalBranchEvaluation, ...]:
    """Avalia separadamente os 4 ramos jurídicos alternativos (A, B, C e D) do Art. 138, § 2º."""
    origem = (
        "CENARIO_SIMULADO_TESTE"
        if (ctx and ctx.cenario_simulado_para_teste)
        else ("DECLARACAO_USUARIO" if ctx else "NAO_INFORMADA")
    )

    # Helper para tipo de operação (fornecimento nacional vs importação)
    def _op_is_import() -> bool | None:
        return None if ctx is None else ctx.operacao_importacao

    def _forn_regular() -> bool | None:
        return None if ctx is None else ctx.fornecedor_regime_regular

    def _adq_regular() -> bool | None:
        return None if ctx is None else ctx.adquirente_regime_regular

    def _adq_prnc() -> bool | None:
        return None if ctx is None else ctx.adquirente_produtor_rural_nao_contribuinte

    # ---------------- RAMO A: Art. 138, § 2º, I, 'a' + § 5º ----------------
    conds_a: list[ConditionEvaluation] = []
    imp = _op_is_import()
    conds_a.append(
        ConditionEvaluation(
            condition_id="RAMO_A-FORNECEDOR-REGULAR",
            descricao="Fornecimento interno por contribuinte sujeito ao regime regular (Art. 138, § 2º, I).",
            cltr_id=98,
            tributos=tributos,
            tipo_condicao=ConditionType.CONDICAO_FORNECEDOR_REGIME_REGULAR,
            escopo_condicao=ConditionScope.FORNECEDOR,
            informacao_necessaria="operacao_importacao != True e fornecedor_regime_regular == True",
            informacao_fornecida=None if ctx is None else f"importacao={imp}; fornecedor_regular={_forn_regular()}",
            origem_informacao=origem,
            estado=(
                ConditionEvaluationState.NAO_SATISFEITA
                if imp is True or _forn_regular() is False
                else (
                    ConditionEvaluationState.SATISFEITA
                    if _forn_regular() is True
                    else ConditionEvaluationState.INFORMACAO_INSUFICIENTE
                )
            ),
            justificativa=(
                "Operação de importação (não se enquadra no inciso I) ou fornecedor fora do regime regular."
                if imp is True or _forn_regular() is False
                else (
                    "Fornecedor sujeito ao regime regular."
                    if _forn_regular() is True
                    else "Regime tributário do fornecedor não informado."
                )
            ),
            fundamentacao_legal="LC 214/2025, Art. 138, § 2º, I, 'a'",
            referencia_fonte="LC 214/2025",
        )
    )
    conds_a.append(
        ConditionEvaluation(
            condition_id="RAMO_A-ADQUIRENTE-REGULAR",
            descricao="Adquirente sujeito ao regime regular do IBS e da CBS (Art. 138, § 2º, I, 'a').",
            cltr_id=98,
            tributos=tributos,
            tipo_condicao=ConditionType.CONDICAO_ADQUIRENTE_DIFERIMENTO,
            escopo_condicao=ConditionScope.ADQUIRENTE,
            informacao_necessaria="adquirente_regime_regular == True",
            informacao_fornecida=None if ctx is None else f"adquirente_regular={_adq_regular()}",
            origem_informacao=origem,
            estado=(
                ConditionEvaluationState.SATISFEITA
                if _adq_regular() is True
                else (
                    ConditionEvaluationState.NAO_SATISFEITA
                    if _adq_regular() is False or _adq_prnc() is True
                    else ConditionEvaluationState.INFORMACAO_INSUFICIENTE
                )
            ),
            justificativa=(
                "Adquirente sujeito ao regime regular."
                if _adq_regular() is True
                else (
                    "Adquirente não é contribuinte do regime regular (caminho da alínea 'a' afastado)."
                    if _adq_regular() is False or _adq_prnc() is True
                    else "Regime tributário do adquirente não informado."
                )
            ),
            fundamentacao_legal="LC 214/2025, Art. 138, § 2º, I, 'a'",
            referencia_fonte="LC 214/2025",
        )
    )
    conds_a.append(_eval_encerramento_par_5(branch_prefix="RAMO_A", tributos=tributos, ctx=ctx, origem=origem))
    res_a, just_a = _evaluate_branch_outcome(conds_a)
    ramo_a = LegalBranchEvaluation(
        branch_id="RAMO_A_I_A",
        descricao="Fornecimento interno: fornecedor regime regular -> adquirente regime regular",
        dispositivo_legal="LC 214/2025, Art. 138, § 2º, I, 'a' e § 5º",
        resultado_ramo=res_a,
        condicoes_ramo=tuple(conds_a),
        justificativa_ramo=just_a,
    )

    # ---------------- RAMO B: Art. 138, § 2º, I, 'b' + §§ 3º e 9º ----------------
    conds_b: list[ConditionEvaluation] = []
    conds_b.append(
        ConditionEvaluation(
            condition_id="RAMO_B-FORNECEDOR-REGULAR",
            descricao="Fornecimento interno por contribuinte sujeito ao regime regular (Art. 138, § 2º, I).",
            cltr_id=98,
            tributos=tributos,
            tipo_condicao=ConditionType.CONDICAO_FORNECEDOR_REGIME_REGULAR,
            escopo_condicao=ConditionScope.FORNECEDOR,
            informacao_necessaria="operacao_importacao != True e fornecedor_regime_regular == True",
            informacao_fornecida=None if ctx is None else f"importacao={imp}; fornecedor_regular={_forn_regular()}",
            origem_informacao=origem,
            estado=(
                ConditionEvaluationState.NAO_SATISFEITA
                if imp is True or _forn_regular() is False
                else (
                    ConditionEvaluationState.SATISFEITA
                    if _forn_regular() is True
                    else ConditionEvaluationState.INFORMACAO_INSUFICIENTE
                )
            ),
            justificativa=(
                "Operação de importação ou fornecedor fora do regime regular."
                if imp is True or _forn_regular() is False
                else (
                    "Fornecedor sujeito ao regime regular."
                    if _forn_regular() is True
                    else "Regime tributário do fornecedor não informado."
                )
            ),
            fundamentacao_legal="LC 214/2025, Art. 138, § 2º, I, 'b'",
            referencia_fonte="LC 214/2025",
        )
    )
    conds_b.append(
        ConditionEvaluation(
            condition_id="RAMO_B-PRODUTOR-RURAL-ART-168",
            descricao="Adquirente produtor rural não contribuinte que vende a adquirentes com direito a crédito presumido do art. 168.",
            cltr_id=98,
            tributos=tributos,
            tipo_condicao=ConditionType.CONDICAO_ADQUIRENTE_DIFERIMENTO,
            escopo_condicao=ConditionScope.ADQUIRENTE,
            informacao_necessaria="adquirente_produtor_rural_nao_contribuinte == True e adquirente_direito_credito_presumido_art_168 == True",
            informacao_fornecida=(
                None
                if ctx is None
                else f"prnc={_adq_prnc()}; art_168={ctx.adquirente_direito_credito_presumido_art_168}"
            ),
            origem_informacao=origem,
            estado=(
                ConditionEvaluationState.NAO_SATISFEITA
                if _adq_prnc() is False
                or _adq_regular() is True
                or (ctx and ctx.adquirente_direito_credito_presumido_art_168 is False)
                else (
                    ConditionEvaluationState.SATISFEITA
                    if _adq_prnc() is True
                    and ctx is not None
                    and ctx.adquirente_direito_credito_presumido_art_168 is True
                    else ConditionEvaluationState.INFORMACAO_INSUFICIENTE
                )
            ),
            justificativa=(
                "Adquirente não é produtor rural não contribuinte elegível ao art. 168."
                if _adq_prnc() is False
                or _adq_regular() is True
                or (ctx and ctx.adquirente_direito_credito_presumido_art_168 is False)
                else (
                    "Produtor rural não contribuinte com destino a adquirentes do art. 168."
                    if _adq_prnc() is True
                    and ctx is not None
                    and ctx.adquirente_direito_credito_presumido_art_168 is True
                    else "Falta informar qualificação de produtor rural não contribuinte e requisito do art. 168."
                )
            ),
            fundamentacao_legal="LC 214/2025, Art. 138, § 2º, I, 'b' e Art. 168",
            referencia_fonte="LC 214/2025",
        )
    )
    conds_b.append(
        ConditionEvaluation(
            condition_id="RAMO_B-USO-PRODUCAO-E-PARCELA-PAR-3",
            descricao="Insumo utilizado na produção de bem limitado à parcela efetivamente utilizada (Art. 138, § 3º).",
            cltr_id=98,
            tributos=tributos,
            tipo_condicao=ConditionType.CONDICAO_OPERACIONAL_DIFERIMENTO,
            escopo_condicao=ConditionScope.OPERACAO,
            informacao_necessaria="uso_insumo_na_producao_de_bens == True e parcela_insumo_efetivamente_utilizada_confirmada == True",
            informacao_fornecida=(
                None
                if ctx is None
                else f"uso_producao={ctx.uso_insumo_na_producao_de_bens}; parcela_par_3={ctx.parcela_insumo_efetivamente_utilizada_confirmada}"
            ),
            origem_informacao=origem,
            estado=(
                ConditionEvaluationState.NAO_SATISFEITA
                if ctx
                and (
                    ctx.uso_insumo_na_producao_de_bens is False
                    or ctx.parcela_insumo_efetivamente_utilizada_confirmada is False
                )
                else (
                    ConditionEvaluationState.SATISFEITA
                    if ctx
                    and ctx.uso_insumo_na_producao_de_bens is True
                    and ctx.parcela_insumo_efetivamente_utilizada_confirmada is True
                    else ConditionEvaluationState.INFORMACAO_INSUFICIENTE
                )
            ),
            justificativa=(
                "Insumo não utilizado na produção de bens ou fora da parcela efetivamente utilizada (§ 3º)."
                if ctx
                and (
                    ctx.uso_insumo_na_producao_de_bens is False
                    or ctx.parcela_insumo_efetivamente_utilizada_confirmada is False
                )
                else (
                    "Uso na produção de bens e limitação à parcela efetivamente utilizada (§ 3º) confirmados."
                    if ctx
                    and ctx.uso_insumo_na_producao_de_bens is True
                    and ctx.parcela_insumo_efetivamente_utilizada_confirmada is True
                    else "Falta confirmar uso na produção de bens e parcela efetivamente utilizada (§ 3º)."
                )
            ),
            fundamentacao_legal="LC 214/2025, Art. 138, § 2º, I, 'b' e § 3º",
            referencia_fonte="LC 214/2025",
        )
    )
    conds_b.append(_eval_encerramento_par_9(branch_prefix="RAMO_B", tributos=tributos, ctx=ctx, origem=origem))
    res_b, just_b = _evaluate_branch_outcome(conds_b)
    ramo_b = LegalBranchEvaluation(
        branch_id="RAMO_B_I_B",
        descricao="Fornecimento interno: fornecedor regime regular -> produtor rural não contribuinte (art. 168 e § 3º)",
        dispositivo_legal="LC 214/2025, Art. 138, § 2º, I, 'b', § 3º e § 9º",
        resultado_ramo=res_b,
        condicoes_ramo=tuple(conds_b),
        justificativa_ramo=just_b,
    )

    # ---------------- RAMO C: Art. 138, § 2º, II, 'a' + § 5º ----------------
    conds_c: list[ConditionEvaluation] = []
    conds_c.append(
        ConditionEvaluation(
            condition_id="RAMO_C-IMPORTACAO",
            descricao="Operação de importação de insumo agropecuário/aquícola (Art. 138, § 2º, II).",
            cltr_id=98,
            tributos=tributos,
            tipo_condicao=ConditionType.CONDICAO_OPERACIONAL_DIFERIMENTO,
            escopo_condicao=ConditionScope.OPERACAO,
            informacao_necessaria="operacao_importacao == True",
            informacao_fornecida=None if ctx is None else f"importacao={imp}",
            origem_informacao=origem,
            estado=(
                ConditionEvaluationState.SATISFEITA
                if imp is True
                else (
                    ConditionEvaluationState.NAO_SATISFEITA
                    if imp is False
                    else ConditionEvaluationState.INFORMACAO_INSUFICIENTE
                )
            ),
            justificativa=(
                "Operação de importação confirmada."
                if imp is True
                else (
                    "Operação não é importação (inciso II afastado)."
                    if imp is False
                    else "Não informado se a operação é importação."
                )
            ),
            fundamentacao_legal="LC 214/2025, Art. 138, § 2º, II, 'a'",
            referencia_fonte="LC 214/2025",
        )
    )
    conds_c.append(
        ConditionEvaluation(
            condition_id="RAMO_C-IMPORTADOR-REGULAR",
            descricao="Importador/adquirente sujeito ao regime regular do IBS e da CBS (Art. 138, § 2º, II, 'a').",
            cltr_id=98,
            tributos=tributos,
            tipo_condicao=ConditionType.CONDICAO_ADQUIRENTE_DIFERIMENTO,
            escopo_condicao=ConditionScope.ADQUIRENTE,
            informacao_necessaria="adquirente_regime_regular == True",
            informacao_fornecida=None if ctx is None else f"adquirente_regular={_adq_regular()}",
            origem_informacao=origem,
            estado=(
                ConditionEvaluationState.SATISFEITA
                if _adq_regular() is True
                else (
                    ConditionEvaluationState.NAO_SATISFEITA
                    if _adq_regular() is False or _adq_prnc() is True
                    else ConditionEvaluationState.INFORMACAO_INSUFICIENTE
                )
            ),
            justificativa=(
                "Importador sujeito ao regime regular."
                if _adq_regular() is True
                else (
                    "Importador não é contribuinte do regime regular."
                    if _adq_regular() is False or _adq_prnc() is True
                    else "Regime tributário do importador não informado."
                )
            ),
            fundamentacao_legal="LC 214/2025, Art. 138, § 2º, II, 'a'",
            referencia_fonte="LC 214/2025",
        )
    )
    conds_c.append(_eval_encerramento_par_5(branch_prefix="RAMO_C", tributos=tributos, ctx=ctx, origem=origem))
    res_c, just_c = _evaluate_branch_outcome(conds_c)
    ramo_c = LegalBranchEvaluation(
        branch_id="RAMO_C_II_A",
        descricao="Importação realizada por contribuinte sujeito ao regime regular",
        dispositivo_legal="LC 214/2025, Art. 138, § 2º, II, 'a' e § 5º",
        resultado_ramo=res_c,
        condicoes_ramo=tuple(conds_c),
        justificativa_ramo=just_c,
    )

    # ---------------- RAMO D: Art. 138, § 2º, II, 'b' + §§ 3º e 9º ----------------
    conds_d: list[ConditionEvaluation] = []
    conds_d.append(
        ConditionEvaluation(
            condition_id="RAMO_D-IMPORTACAO",
            descricao="Operação de importação de insumo agropecuário/aquícola (Art. 138, § 2º, II).",
            cltr_id=98,
            tributos=tributos,
            tipo_condicao=ConditionType.CONDICAO_OPERACIONAL_DIFERIMENTO,
            escopo_condicao=ConditionScope.OPERACAO,
            informacao_necessaria="operacao_importacao == True",
            informacao_fornecida=None if ctx is None else f"importacao={imp}",
            origem_informacao=origem,
            estado=(
                ConditionEvaluationState.SATISFEITA
                if imp is True
                else (
                    ConditionEvaluationState.NAO_SATISFEITA
                    if imp is False
                    else ConditionEvaluationState.INFORMACAO_INSUFICIENTE
                )
            ),
            justificativa=(
                "Operação de importação confirmada."
                if imp is True
                else (
                    "Operação não é importação."
                    if imp is False
                    else "Não informado se a operação é importação."
                )
            ),
            fundamentacao_legal="LC 214/2025, Art. 138, § 2º, II, 'b'",
            referencia_fonte="LC 214/2025",
        )
    )
    conds_d.append(
        ConditionEvaluation(
            condition_id="RAMO_D-PRODUTOR-RURAL-ART-168",
            descricao="Importação por produtor rural não contribuinte que vende a adquirentes com direito a crédito presumido do art. 168.",
            cltr_id=98,
            tributos=tributos,
            tipo_condicao=ConditionType.CONDICAO_ADQUIRENTE_DIFERIMENTO,
            escopo_condicao=ConditionScope.ADQUIRENTE,
            informacao_necessaria="adquirente_produtor_rural_nao_contribuinte == True e adquirente_direito_credito_presumido_art_168 == True",
            informacao_fornecida=(
                None
                if ctx is None
                else f"prnc={_adq_prnc()}; art_168={ctx.adquirente_direito_credito_presumido_art_168}"
            ),
            origem_informacao=origem,
            estado=(
                ConditionEvaluationState.NAO_SATISFEITA
                if _adq_prnc() is False
                or _adq_regular() is True
                or (ctx and ctx.adquirente_direito_credito_presumido_art_168 is False)
                else (
                    ConditionEvaluationState.SATISFEITA
                    if _adq_prnc() is True
                    and ctx is not None
                    and ctx.adquirente_direito_credito_presumido_art_168 is True
                    else ConditionEvaluationState.INFORMACAO_INSUFICIENTE
                )
            ),
            justificativa=(
                "Importador não é produtor rural não contribuinte elegível ao art. 168."
                if _adq_prnc() is False
                or _adq_regular() is True
                or (ctx and ctx.adquirente_direito_credito_presumido_art_168 is False)
                else (
                    "Importação por produtor rural não contribuinte elegível ao art. 168."
                    if _adq_prnc() is True
                    and ctx is not None
                    and ctx.adquirente_direito_credito_presumido_art_168 is True
                    else "Falta informar qualificação de produtor rural não contribuinte e requisito do art. 168."
                )
            ),
            fundamentacao_legal="LC 214/2025, Art. 138, § 2º, II, 'b' e Art. 168",
            referencia_fonte="LC 214/2025",
        )
    )
    conds_d.append(
        ConditionEvaluation(
            condition_id="RAMO_D-USO-PRODUCAO-E-PARCELA-PAR-3",
            descricao="Insumo utilizado na produção de bem limitado à parcela efetivamente utilizada (Art. 138, § 3º).",
            cltr_id=98,
            tributos=tributos,
            tipo_condicao=ConditionType.CONDICAO_OPERACIONAL_DIFERIMENTO,
            escopo_condicao=ConditionScope.OPERACAO,
            informacao_necessaria="uso_insumo_na_producao_de_bens == True e parcela_insumo_efetivamente_utilizada_confirmada == True",
            informacao_fornecida=(
                None
                if ctx is None
                else f"uso_producao={ctx.uso_insumo_na_producao_de_bens}; parcela_par_3={ctx.parcela_insumo_efetivamente_utilizada_confirmada}"
            ),
            origem_informacao=origem,
            estado=(
                ConditionEvaluationState.NAO_SATISFEITA
                if ctx
                and (
                    ctx.uso_insumo_na_producao_de_bens is False
                    or ctx.parcela_insumo_efetivamente_utilizada_confirmada is False
                )
                else (
                    ConditionEvaluationState.SATISFEITA
                    if ctx
                    and ctx.uso_insumo_na_producao_de_bens is True
                    and ctx.parcela_insumo_efetivamente_utilizada_confirmada is True
                    else ConditionEvaluationState.INFORMACAO_INSUFICIENTE
                )
            ),
            justificativa=(
                "Insumo não utilizado na produção de bens ou fora da parcela efetivamente utilizada (§ 3º)."
                if ctx
                and (
                    ctx.uso_insumo_na_producao_de_bens is False
                    or ctx.parcela_insumo_efetivamente_utilizada_confirmada is False
                )
                else (
                    "Uso na produção de bens e limitação à parcela efetivamente utilizada (§ 3º) confirmados."
                    if ctx
                    and ctx.uso_insumo_na_producao_de_bens is True
                    and ctx.parcela_insumo_efetivamente_utilizada_confirmada is True
                    else "Falta confirmar uso na produção de bens e parcela efetivamente utilizada (§ 3º)."
                )
            ),
            fundamentacao_legal="LC 214/2025, Art. 138, § 2º, II, 'b' e § 3º",
            referencia_fonte="LC 214/2025",
        )
    )
    conds_d.append(_eval_encerramento_par_9(branch_prefix="RAMO_D", tributos=tributos, ctx=ctx, origem=origem))
    res_d, just_d = _evaluate_branch_outcome(conds_d)
    ramo_d = LegalBranchEvaluation(
        branch_id="RAMO_D_II_B",
        descricao="Importação realizada por produtor rural não contribuinte (art. 168 e § 3º)",
        dispositivo_legal="LC 214/2025, Art. 138, § 2º, II, 'b', § 3º e § 9º",
        resultado_ramo=res_d,
        condicoes_ramo=tuple(conds_d),
        justificativa_ramo=just_d,
    )

    return (ramo_a, ramo_b, ramo_c, ramo_d)


def _aggregate_result(
    *,
    candidate: CandidateClassification,
    ref_date: date,
    conditions: list[ConditionEvaluation],
    branches: tuple[LegalBranchEvaluation, ...],
    status_verif_finalidade: StatusVerificacaoFinalidade,
) -> tuple[ResultadoEnquadramento, CategoriaRelatorio, str]:
    """Determina o estado global da classificação suportando ramos jurídicos alternativos (OR)."""
    if candidate.eh_simulacao_trtr_43:
        return (
            ResultadoEnquadramento.SIMULACAO,
            CategoriaRelatorio.SIMULACAO_EXCLUIDA_DE_RESULTADO_REAL,
            "Classificação vinculada a TRTR_ID=43 ('Alíquota fixa fictícia'): excluída de resultado real.",
        )

    if ref_date.year < 2026 or ref_date.year >= 2027:
        return (
            ResultadoEnquadramento.NAO_COBERTO_PELA_BASE,
            CategoriaRelatorio.NAO_COBERTO_PELA_BASE_REQUER_ATUALIZACAO,
            f"A release 1.7.3 não oferece cobertura tarifária completa para {ref_date.isoformat()}.",
        )

    nao_satisfeitas = [
        c for c in conditions if c.estado == ConditionEvaluationState.NAO_SATISFEITA
    ]
    insuficientes = [
        c for c in conditions if c.estado == ConditionEvaluationState.INFORMACAO_INSUFICIENTE
    ]
    nao_impl = [
        c for c in conditions if c.estado == ConditionEvaluationState.NAO_IMPLEMENTADA
    ]

    if nao_satisfeitas:
        ids = ", ".join(c.condition_id for c in nao_satisfeitas)
        return (
            ResultadoEnquadramento.DIVERGENTE,
            CategoriaRelatorio.DIVERGENTE_INCOMPATIBILIDADE_OBJETIVA,
            f"Incompatibilidade objetiva nas condições comuns: {ids}.",
        )

    # Avaliação disjuntiva (OR) dos ramos alternativos quando presentes
    if branches:
        valid_branches = [
            b for b in branches if b.resultado_ramo == ResultadoEnquadramento.VALIDADO
        ]
        all_divergent = all(
            b.resultado_ramo == ResultadoEnquadramento.DIVERGENTE for b in branches
        )
        if all_divergent:
            return (
                ResultadoEnquadramento.DIVERGENTE,
                CategoriaRelatorio.DIVERGENTE_INCOMPATIBILIDADE_OBJETIVA,
                "Todas as hipóteses alternativas de diferimento (Ramos A, B, C e D) foram objetivamente incompatíveis.",
            )
        if insuficientes or nao_impl:
            motivos = ", ".join(c.condition_id for c in (insuficientes + nao_impl))
            return (
                ResultadoEnquadramento.PENDENTE,
                CategoriaRelatorio.PENDENTE_DE_INFORMACAO
                if not nao_impl
                else CategoriaRelatorio.PENDENTE_DE_REVISAO_HUMANA,
                f"Permanece PENDENTE nas condições comuns ({motivos}).",
            )
        if valid_branches:
            b_ids = ", ".join(b.branch_id for b in valid_branches)
            cat = (
                CategoriaRelatorio.VALIDADO_COM_EVIDENCIA_DOCUMENTAL
                if status_verif_finalidade == StatusVerificacaoFinalidade.VERIFICADA_DOCUMENTALMENTE
                else CategoriaRelatorio.VALIDADO_COM_BASE_DECLARACAO
            )
            return (
                ResultadoEnquadramento.VALIDADO,
                cat,
                f"Hipótese alternativa integralmente satisfeita ({b_ids}) sem condições comuns impeditivas.",
            )
        return (
            ResultadoEnquadramento.PENDENTE,
            CategoriaRelatorio.PENDENTE_DE_INFORMACAO,
            "Nenhuma hipótese alternativa de diferimento (Ramos A, B, C e D) pôde ser concluída por falta de informação operacional.",
        )

    if insuficientes or nao_impl:
        cat = (
            CategoriaRelatorio.PENDENTE_DE_INFORMACAO
            if insuficientes and not nao_impl
            else CategoriaRelatorio.PENDENTE_DE_REVISAO_HUMANA
        )
        motivos = ", ".join(c.condition_id for c in (insuficientes + nao_impl))
        return (
            ResultadoEnquadramento.PENDENTE,
            cat,
            f"Permanece PENDENTE: condições sem comprovação ou não implementadas ({motivos}).",
        )

    if status_verif_finalidade == StatusVerificacaoFinalidade.VERIFICADA_DOCUMENTALMENTE:
        return (
            ResultadoEnquadramento.VALIDADO,
            CategoriaRelatorio.VALIDADO_COM_EVIDENCIA_DOCUMENTAL,
            "Todas as condições legais necessárias foram atendidas com evidência documental.",
        )

    return (
        ResultadoEnquadramento.VALIDADO,
        CategoriaRelatorio.VALIDADO_COM_BASE_DECLARACAO,
        "Todas as condições legais necessárias foram atendidas com base nas informações declaradas pelo usuário (sem evidência documental).",
    )


def evaluate_candidate_conditions(
    candidate: CandidateClassification,
    product: ProductInput,
    validation: ProductValidationReport,
    ref_date: date,
) -> ClassificationEligibility:
    """Avalia individualmente todas as condições legais de uma classificação candidata por escopo."""
    cid = candidate.cltr_id
    tributos = candidate.tributos
    fdlg = candidate.fdlg_texto_curto or "LC 214/2025"
    anexo_ids = {a.anxo_id for a in candidate.anexos}
    ctx = product.contexto_operacional
    conditions: list[ConditionEvaluation] = []
    branches: tuple[LegalBranchEvaluation, ...] = ()

    # 1. Registro fictício (TRTR_ID = 43)
    if candidate.eh_simulacao_trtr_43:
        conditions.append(
            ConditionEvaluation(
                condition_id=f"CLTR{cid}-SIMULACAO",
                descricao="Verificar se o tratamento tributário é real e não registro fictício de simulação.",
                cltr_id=cid,
                tributos=tributos,
                tipo_condicao=ConditionType.REGISTRO_FICTICIO_SIMULACAO,
                escopo_condicao=ConditionScope.REGULATORIO,
                informacao_necessaria="tratamento_tributario.trtr_id != 43",
                informacao_fornecida=f"trtr_id={candidate.trtr_id} ({candidate.tratamento_descricao})",
                origem_informacao="BASE_OFICIAL_1_7_3",
                estado=ConditionEvaluationState.NAO_SATISFEITA,
                justificativa="TRTR_ID=43 ('Alíquota fixa fictícia') é exclusivo para simulação.",
                fundamentacao_legal="V0056__novas_aliquotas.sql (release 1.7.3)",
                referencia_fonte="rtc_reference.tratamento_tributario",
            )
        )

    # 2. Vigência / cobertura da release 1.7.3
    vig_state = (
        ConditionEvaluationState.SATISFEITA
        if ref_date.year == 2026
        else ConditionEvaluationState.INFORMACAO_INSUFICIENTE
    )
    conditions.append(
        ConditionEvaluation(
            condition_id=f"CLTR{cid}-VIGENCIA",
            descricao="Verificar cobertura temporal da release 1.7.3 para a data de referência.",
            cltr_id=cid,
            tributos=tributos,
            tipo_condicao=ConditionType.VIGENCIA_COBERTURA_BASE,
            escopo_condicao=ConditionScope.REGULATORIO,
            informacao_necessaria="data_referencia coberta pela release 1.7.3 (2026)",
            informacao_fornecida=ref_date.isoformat(),
            origem_informacao="PARAMETRO_ANALISE",
            estado=vig_state,
            justificativa=(
                "Data de referência em 2026 (ano de teste LC 214/2025) coberta pela release 1.7.3."
                if vig_state == ConditionEvaluationState.SATISFEITA
                else f"Release 1.7.3 não oferece cobertura tarifária completa para {ref_date.isoformat()}."
            ),
            fundamentacao_legal="LC 214/2025",
            referencia_fonte="rtc_reference.aliquota_referencia / reference_releases",
        )
    )

    # 3. Crítica técnica oficial A/E/S (escopo PRODUTO)
    crit = candidate.critica_tecnica
    crit_state = (
        ConditionEvaluationState.SATISFEITA
        if crit.status == ValidacaoTecnicaReceita.ACEITA
        else (
            ConditionEvaluationState.NAO_SATISFEITA
            if crit.status == ValidacaoTecnicaReceita.REJEITADA
            else ConditionEvaluationState.INFORMACAO_INSUFICIENTE
        )
    )
    conditions.append(
        ConditionEvaluation(
            condition_id=f"CLTR{cid}-CRITICA-AES",
            descricao="Compatibilidade técnica de NCM segundo tabela-verdade A/E/S de NcmAplicavelService.criticar().",
            cltr_id=cid,
            tributos=tributos,
            tipo_condicao=ConditionType.COMPATIBILIDADE_NCM_CRITICA_OFICIAL,
            escopo_condicao=ConditionScope.PRODUTO,
            informacao_necessaria="NCM completo de 8 dígitos compatível com NCM_APLICAVEL / EXCECAO_NCM_APLICAVEL",
            informacao_fornecida=validation.ncm_normalizado,
            origem_informacao="BASE_OFICIAL_1_7_3",
            estado=crit_state,
            justificativa=crit.justificativa,
            fundamentacao_legal=fdlg,
            referencia_fonte="rtc_reference.ncm_aplicavel / excecao_ncm_aplicavel",
        )
    )

    # 4. Compatibilidade de Documento Fiscal (escopo DOCUMENTAL)
    if ctx and ctx.operacao_sem_documento_fiscal is True:
        dfe_state = ConditionEvaluationState.NAO_SATISFEITA
        dfe_just = "Operação informada sem emissão de documento fiscal (incompatível com exigência documental e Art. 138, § 5º, II)."
        dfe_orig = "CENARIO_SIMULADO_TESTE" if ctx.cenario_simulado_para_teste else "DECLARACAO_USUARIO"
        dfe_forn = "operacao_sem_documento_fiscal=True"
    elif product.tipo_dfe_codigo is None:
        dfe_state = ConditionEvaluationState.INFORMACAO_INSUFICIENTE
        dfe_just = "TIPO_DFE não informado: NF-e (55) e NFC-e (65) não são presumidos."
        dfe_orig = "NAO_INFORMADA"
        dfe_forn = None
    else:
        dfe_tag = f"({product.tipo_dfe_codigo})"
        dfe_forn = str(product.tipo_dfe_codigo)
        dfe_orig = "DECLARACAO_USUARIO"
        if candidate.dfes_compativeis and not any(
            dfe_tag in d for d in candidate.dfes_compativeis
        ):
            dfe_state = ConditionEvaluationState.NAO_SATISFEITA
            dfe_just = (
                f"DF-e modelo {product.tipo_dfe_codigo} incompatível com cltr_id={cid} "
                f"(aceitos: {', '.join(candidate.dfes_compativeis)})."
            )
        elif not candidate.dfes_compativeis:
            dfe_state = ConditionEvaluationState.INFORMACAO_INSUFICIENTE
            dfe_just = f"Classificação cltr_id={cid} sem matriz tipo_dfe_classificacao na release 1.7.3."
        else:
            dfe_state = ConditionEvaluationState.SATISFEITA
            dfe_just = f"DF-e modelo {product.tipo_dfe_codigo} compatível em tipo_dfe_classificacao."

    conditions.append(
        ConditionEvaluation(
            condition_id=f"CLTR{cid}-DFE",
            descricao="Compatibilidade da classificação com o tipo de documento fiscal eletrônico (DF-e).",
            cltr_id=cid,
            tributos=tributos,
            tipo_condicao=ConditionType.COMPATIBILIDADE_DFE,
            escopo_condicao=ConditionScope.DOCUMENTAL,
            informacao_necessaria="TIPO_DFE compatível com rtc_reference.tipo_dfe_classificacao",
            informacao_fornecida=dfe_forn,
            origem_informacao=dfe_orig,
            estado=dfe_state,
            justificativa=dfe_just,
            fundamentacao_legal=fdlg,
            referencia_fonte="rtc_reference.tipo_dfe_classificacao",
        )
    )

    # 5. Condições específicas por classificação / anexo / escopo
    fin = validation.finalidade_normalizada
    orig_fin = validation.origem_informacao_finalidade.value
    texto_livre_ref = (
        f"Texto livre auxiliar informado para revisão humana: '{product.caracteristicas_complementares}'"
        if validation.possui_texto_livre_complementar
        else f"Descrição comercial: '{product.descricao_produto}'"
    )

    if cid == 14:  # 200003 — Anexo I (Art. 125)
        if fin == FinalidadeProduto.NAO_INFORMADO:
            f_state = ConditionEvaluationState.INFORMACAO_INSUFICIENTE
            f_just = "FINALIDADE_PRODUTO não informada."
        elif fin == FinalidadeProduto.ALIMENTACAO_HUMANA:
            f_state = ConditionEvaluationState.SATISFEITA
            f_just = (
                "FINALIDADE_PRODUTO=ALIMENTACAO_HUMANA atende ao requisito de alimentação humana do Anexo I "
                f"(procedência: {orig_fin}, status: {validation.status_verificacao_finalidade.value})."
            )
        else:
            f_state = ConditionEvaluationState.NAO_SATISFEITA
            f_just = f"FINALIDADE_PRODUTO={fin.value} é incompatível com o Anexo I."
        conditions.append(
            ConditionEvaluation(
                condition_id="CLTR14-FINALIDADE-HUMANA",
                descricao="Produto destinado à alimentação humana (Anexo I — Cesta Básica Nacional de Alimentos).",
                cltr_id=cid,
                tributos=tributos,
                tipo_condicao=ConditionType.FINALIDADE_PRODUTO,
                escopo_condicao=ConditionScope.PRODUTO,
                informacao_necessaria="FINALIDADE_PRODUTO == ALIMENTACAO_HUMANA",
                informacao_fornecida=None if fin == FinalidadeProduto.NAO_INFORMADO else fin.value,
                origem_informacao=orig_fin,
                estado=f_state,
                justificativa=f_just,
                fundamentacao_legal="LC 214/2025, Art. 125, Anexo I",
                referencia_fonte="rtc_reference.anexo / classificacao_tributaria",
            )
        )
        if anexo_ids and 1 not in anexo_ids:
            conditions.append(
                ConditionEvaluation(
                    condition_id="CLTR14-ITEM-ANEXO-I-TEXTUAL",
                    descricao="Verificação de requisitos específicos do item do Anexo I além da finalidade humana.",
                    cltr_id=cid,
                    tributos=tributos,
                    tipo_condicao=ConditionType.CONDICAO_TEXTUAL_NAO_ESTRUTURADA,
                    escopo_condicao=ConditionScope.PRODUTO,
                    informacao_necessaria="Requisitos literais do item do Anexo I aplicável",
                    informacao_fornecida=texto_livre_ref,
                    origem_informacao="TEXTO_LIVRE_NAO_PROBATORIO",
                    estado=ConditionEvaluationState.NAO_IMPLEMENTADA,
                    justificativa="Regra específica para este item do Anexo I ainda não estruturada no avaliador.",
                    fundamentacao_legal="LC 214/2025, Art. 125, Anexo I",
                    referencia_fonte="rtc_reference.anexo.anxo_texto_item",
                )
            )

    elif cid == 49:  # 200038 — Art. 138, caput e § 1º (Redução 60%)
        if 279 in anexo_ids:
            conditions.extend(
                _eval_anexo_ix_item_19_product_conditions(
                    cltr_id=cid,
                    tributos=tributos,
                    validation=validation,
                    fdlg_base="LC 214/2025, Art. 138, caput, Anexo IX, item 19",
                )
            )
            conditions.append(_eval_mapa_condition(cltr_id=cid, tributos=tributos, ctx=ctx))
        else:
            conditions.append(
                ConditionEvaluation(
                    condition_id="CLTR49-ANEXO-IX-TEXTUAL",
                    descricao="Verificação de requisitos específicos do Anexo IX (ex.: semente certificada).",
                    cltr_id=cid,
                    tributos=tributos,
                    tipo_condicao=ConditionType.CONDICAO_TEXTUAL_NAO_ESTRUTURADA,
                    escopo_condicao=ConditionScope.PRODUTO,
                    informacao_necessaria="Comprovação de conformidade com legislação específica do item do Anexo IX",
                    informacao_fornecida=texto_livre_ref,
                    origem_informacao="TEXTO_LIVRE_NAO_PROBATORIO",
                    estado=ConditionEvaluationState.NAO_IMPLEMENTADA,
                    justificativa="Condição legal específica do item do Anexo IX não estruturada no avaliador.",
                    fundamentacao_legal=fdlg,
                    referencia_fonte="rtc_reference.anexo.anxo_texto_item",
                )
            )

    elif cid == 98:  # 515001 — Art. 138, §§ 2º e seguintes (4 ramos alternativos independentes)
        if 279 in anexo_ids:
            conditions.extend(
                _eval_anexo_ix_item_19_product_conditions(
                    cltr_id=cid,
                    tributos=tributos,
                    validation=validation,
                    fdlg_base="LC 214/2025, Art. 138, caput e § 2º, Anexo IX, item 19",
                )
            )
            conditions.append(_eval_mapa_condition(cltr_id=cid, tributos=tributos, ctx=ctx))
        else:
            conditions.append(
                ConditionEvaluation(
                    condition_id="CLTR98-ANEXO-IX-TEXTUAL",
                    descricao="Verificação de requisitos específicos do Anexo IX para diferimento.",
                    cltr_id=cid,
                    tributos=tributos,
                    tipo_condicao=ConditionType.CONDICAO_TEXTUAL_NAO_ESTRUTURADA,
                    escopo_condicao=ConditionScope.PRODUTO,
                    informacao_necessaria="Comprovação de conformidade com legislação específica do item do Anexo IX",
                    informacao_fornecida=texto_livre_ref,
                    origem_informacao="TEXTO_LIVRE_NAO_PROBATORIO",
                    estado=ConditionEvaluationState.NAO_IMPLEMENTADA,
                    justificativa="Condição legal específica do item do Anexo IX não estruturada no avaliador.",
                    fundamentacao_legal=fdlg,
                    referencia_fonte="rtc_reference.anexo.anxo_texto_item",
                )
            )
        branches = _eval_deferral_branches_515001(tributos=tributos, ctx=ctx)

    elif cid == 25:  # 200014 — Anexo XV (Art. 148)
        f_state = (
            ConditionEvaluationState.INFORMACAO_INSUFICIENTE
            if fin == FinalidadeProduto.NAO_INFORMADO
            else (
                ConditionEvaluationState.SATISFEITA
                if fin == FinalidadeProduto.ALIMENTACAO_HUMANA
                else ConditionEvaluationState.NAO_SATISFEITA
            )
        )
        conditions.append(
            ConditionEvaluation(
                condition_id="CLTR25-FINALIDADE-HUMANA",
                descricao="Hortícola destinado à alimentação humana (Anexo XV, Art. 148).",
                cltr_id=cid,
                tributos=tributos,
                tipo_condicao=ConditionType.FINALIDADE_PRODUTO,
                escopo_condicao=ConditionScope.PRODUTO,
                informacao_necessaria="FINALIDADE_PRODUTO == ALIMENTACAO_HUMANA",
                informacao_fornecida=None if fin == FinalidadeProduto.NAO_INFORMADO else fin.value,
                origem_informacao=orig_fin,
                estado=f_state,
                justificativa=f"Avaliação de finalidade humana para Anexo XV: {f_state.value}.",
                fundamentacao_legal="LC 214/2025, Art. 148, Anexo XV, item 2",
                referencia_fonte="rtc_reference.anexo (anxo_id=725)",
            )
        )
        if validation.ncm_normalizado == "07108000":
            conditions.append(
                ConditionEvaluation(
                    condition_id="CLTR25-EXCLUSAO-COGUMELOS-TRUFAS",
                    descricao="Exclusão expressa de cogumelos e trufas no código 0710.80.00 (Anexo XV, item 2; V0073).",
                    cltr_id=cid,
                    tributos=tributos,
                    tipo_condicao=ConditionType.CARACTERISTICA_FISICA_OU_COMPOSICAO,
                    escopo_condicao=ConditionScope.PRODUTO,
                    informacao_necessaria="Confirmação estruturada/documental de que o produto NÃO é cogumelo nem trufa",
                    informacao_fornecida=texto_livre_ref,
                    origem_informacao="TEXTO_LIVRE_NAO_PROBATORIO",
                    estado=ConditionEvaluationState.INFORMACAO_INSUFICIENTE,
                    justificativa="Texto livre não constitui comprovação jurídica automática; registrado apenas para revisão humana.",
                    fundamentacao_legal="LC 214/2025, Art. 148, Anexo XV, item 2; Flyway V0073",
                    referencia_fonte="rtc_reference.anexo (anxo_id=725)",
                )
            )

    elif cid == 45:  # 200034 — Anexo VII (Art. 135)
        f_state = (
            ConditionEvaluationState.INFORMACAO_INSUFICIENTE
            if fin == FinalidadeProduto.NAO_INFORMADO
            else (
                ConditionEvaluationState.SATISFEITA
                if fin == FinalidadeProduto.ALIMENTACAO_HUMANA
                else ConditionEvaluationState.NAO_SATISFEITA
            )
        )
        conditions.append(
            ConditionEvaluation(
                condition_id="CLTR45-FINALIDADE-HUMANA",
                descricao="Alimento destinado ao consumo humano (Anexo VII, Art. 135).",
                cltr_id=cid,
                tributos=tributos,
                tipo_condicao=ConditionType.FINALIDADE_PRODUTO,
                escopo_condicao=ConditionScope.PRODUTO,
                informacao_necessaria="FINALIDADE_PRODUTO == ALIMENTACAO_HUMANA",
                informacao_fornecida=None if fin == FinalidadeProduto.NAO_INFORMADO else fin.value,
                origem_informacao=orig_fin,
                estado=f_state,
                justificativa=f"Avaliação de finalidade humana para Anexo VII: {f_state.value}.",
                fundamentacao_legal="LC 214/2025, Art. 135, Anexo VII",
                referencia_fonte="rtc_reference.anexo",
            )
        )
        if 250 in anexo_ids:
            conditions.append(
                ConditionEvaluation(
                    condition_id="CLTR45-SEM-ACUCAR-EDULCORANTES",
                    descricao="Ausência de adição de açúcar ou outros edulcorantes e ressalva dos Anexos I e XV (Anexo VII, item 14).",
                    cltr_id=cid,
                    tributos=tributos,
                    tipo_condicao=ConditionType.CARACTERISTICA_FISICA_OU_COMPOSICAO,
                    escopo_condicao=ConditionScope.PRODUTO,
                    informacao_necessaria="Confirmação estruturada/documental de ausência de açúcar/edulcorantes",
                    informacao_fornecida=texto_livre_ref,
                    origem_informacao="TEXTO_LIVRE_NAO_PROBATORIO",
                    estado=ConditionEvaluationState.INFORMACAO_INSUFICIENTE,
                    justificativa="Texto livre não é aceito como comprovação jurídica automática.",
                    fundamentacao_legal="LC 214/2025, Art. 135, Anexo VII, item 14",
                    referencia_fonte="rtc_reference.anexo (anxo_id=250)",
                )
            )
        else:
            conditions.append(
                ConditionEvaluation(
                    condition_id="CLTR45-ITEM-ANEXO-VII-TEXTUAL",
                    descricao="Verificação de requisitos específicos do item do Anexo VII.",
                    cltr_id=cid,
                    tributos=tributos,
                    tipo_condicao=ConditionType.CONDICAO_TEXTUAL_NAO_ESTRUTURADA,
                    escopo_condicao=ConditionScope.PRODUTO,
                    informacao_necessaria="Requisitos literais do item do Anexo VII",
                    informacao_fornecida=texto_livre_ref,
                    origem_informacao="TEXTO_LIVRE_NAO_PROBATORIO",
                    estado=ConditionEvaluationState.NAO_IMPLEMENTADA,
                    justificativa="Regra específica do item do Anexo VII ainda não estruturada.",
                    fundamentacao_legal="LC 214/2025, Art. 135, Anexo VII",
                    referencia_fonte="rtc_reference.anexo.anxo_texto_item",
                )
            )

    elif cid in {22, 44}:
        conditions.append(
            ConditionEvaluation(
                condition_id=f"CLTR{cid}-COMPOSICAO-ENTERAL-PARENTERAL",
                descricao="Composição destinada à nutrição enteral ou parenteral (Anexo VI).",
                cltr_id=cid,
                tributos=tributos,
                tipo_condicao=ConditionType.CARACTERISTICA_FISICA_OU_COMPOSICAO,
                escopo_condicao=ConditionScope.PRODUTO,
                informacao_necessaria="Confirmação estruturada/documental de formulação enteral/parenteral",
                informacao_fornecida=texto_livre_ref,
                origem_informacao="TEXTO_LIVRE_NAO_PROBATORIO",
                estado=ConditionEvaluationState.INFORMACAO_INSUFICIENTE,
                justificativa="Característica clínica/composição não estruturada no cadastro.",
                fundamentacao_legal=fdlg,
                referencia_fonte="rtc_reference.anexo (Anexo VI)",
            )
        )
        if cid == 22:
            conditions.append(
                ConditionEvaluation(
                    condition_id="CLTR22-TOMADOR-ORGAO-PUBLICO",
                    descricao="Aquisição por órgãos da administração pública (Art. 146, § 2º).",
                    cltr_id=cid,
                    tributos=tributos,
                    tipo_condicao=ConditionType.TOMADOR_ESPECIFICO,
                    escopo_condicao=ConditionScope.ADQUIRENTE,
                    informacao_necessaria="Confirmação de adquirente órgão da administração pública",
                    informacao_fornecida=None,
                    origem_informacao="NAO_INFORMADA",
                    estado=ConditionEvaluationState.INFORMACAO_INSUFICIENTE,
                    justificativa="Perfil do adquirente não informado no cadastro de produto.",
                    fundamentacao_legal="LC 214/2025, Art. 146, § 2º",
                    referencia_fonte="rtc_reference.classificacao_tributaria",
                )
            )

    elif cid == 1:
        conditions.append(
            ConditionEvaluation(
                condition_id="CLTR1-EXCLUSAO-REGIMES-BENEFICIOS",
                descricao="Confirmação de inexistência de benefício específico, exportação, imunidade ou regime específico.",
                cltr_id=cid,
                tributos=tributos,
                tipo_condicao=ConditionType.CONDICAO_OPERACIONAL_GERAL,
                escopo_condicao=ConditionScope.OPERACAO,
                informacao_necessaria="Validação completa do cenário operacional",
                informacao_fornecida=None,
                origem_informacao="NAO_INFORMADA",
                estado=ConditionEvaluationState.INFORMACAO_INSUFICIENTE,
                justificativa="000001 não pode ser atribuído automaticamente.",
                fundamentacao_legal="LC 214/2025, Livro I, Título I, Capítulo I",
                referencia_fonte="rtc_reference.classificacao_tributaria",
            )
        )

    elif cid == 13:
        conditions.append(
            ConditionEvaluation(
                condition_id="CLTR13-BEM-CAPITAL-TOMADOR-RURAL-TAC",
                descricao="Fornecimento ou importação de bem de capital para produtor rural não contribuinte ou TAC (Art. 110).",
                cltr_id=cid,
                tributos=tributos,
                tipo_condicao=ConditionType.TOMADOR_ESPECIFICO,
                escopo_condicao=ConditionScope.ADQUIRENTE,
                informacao_necessaria="Natureza de bem de capital e qualificação do adquirente (produtor rural não contribuinte ou TAC)",
                informacao_fornecida=None,
                origem_informacao="NAO_INFORMADA",
                estado=ConditionEvaluationState.INFORMACAO_INSUFICIENTE,
                justificativa="Condições subjetivas do Art. 110 não informadas.",
                fundamentacao_legal="LC 214/2025, Art. 110",
                referencia_fonte="rtc_reference.classificacao_tributaria / fundamentacao_legal",
            )
        )

    else:
        conditions.append(
            ConditionEvaluation(
                condition_id=f"CLTR{cid}-CONDICAO-NAO-IMPLEMENTADA",
                descricao=f"Condições legais específicas de {candidate.cltr_cd} ({candidate.cltr_descricao}).",
                cltr_id=cid,
                tributos=tributos,
                tipo_condicao=ConditionType.CONDICAO_TEXTUAL_NAO_ESTRUTURADA,
                escopo_condicao=ConditionScope.PRODUTO,
                informacao_necessaria="Verificação dos requisitos legais descritos na fundamentação e anexos aplicáveis",
                informacao_fornecida=texto_livre_ref,
                origem_informacao="TEXTO_LIVRE_NAO_PROBATORIO",
                estado=ConditionEvaluationState.NAO_IMPLEMENTADA,
                justificativa="Regra específica para esta classificação ainda não implementada no avaliador determinístico.",
                fundamentacao_legal=fdlg,
                referencia_fonte="rtc_reference.fundamentacao_legal / anexo",
            )
        )

    res_global, cat_rel, just_global = _aggregate_result(
        candidate=candidate,
        ref_date=ref_date,
        conditions=conditions,
        branches=branches,
        status_verif_finalidade=validation.status_verificacao_finalidade,
    )

    ciclo_vida: DeferralLifecycleEvaluation | None = (
        _build_deferral_lifecycle(branches=branches, ctx=ctx) if cid == 98 and branches else None
    )

    all_conds_count = list(conditions)
    return ClassificationEligibility(
        cltr_id=cid,
        cltr_cd=candidate.cltr_cd,
        cst=candidate.cst,
        tributos=tributos,
        validacao_tecnica_receita=candidate.critica_tecnica.status,
        resultado_classificacao=res_global,
        categoria_relatorio=cat_rel,
        condicoes_avaliadas=tuple(conditions),
        condicoes_satisfeitas=sum(
            1 for c in all_conds_count if c.estado == ConditionEvaluationState.SATISFEITA
        ),
        condicoes_nao_satisfeitas=sum(
            1 for c in all_conds_count if c.estado == ConditionEvaluationState.NAO_SATISFEITA
        ),
        condicoes_insuficientes=sum(
            1
            for c in all_conds_count
            if c.estado == ConditionEvaluationState.INFORMACAO_INSUFICIENTE
        ),
        condicoes_nao_implementadas=sum(
            1 for c in all_conds_count if c.estado == ConditionEvaluationState.NAO_IMPLEMENTADA
        ),
        justificativa_global=just_global,
        ramos_alternativos=branches,
        ciclo_vida_diferimento=ciclo_vida,
    )
