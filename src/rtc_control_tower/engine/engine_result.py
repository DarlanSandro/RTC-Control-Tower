"""Estruturas tipadas de entrada, evidência e resultado do núcleo determinístico (Etapa 5C.1)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Any


class ValidacaoTecnicaReceita(str, Enum):
    """Resultado exclusivo da crítica técnica da Calculadora oficial da Receita Federal."""

    ACEITA = "ACEITA"
    REJEITADA = "REJEITADA"
    NAO_EXECUTADA = "NAO_EXECUTADA"


class ResultadoEnquadramento(str, Enum):
    """Estados de enquadramento definidos na Etapa 5B / 5B.1 / 5B.2."""

    VALIDADO = "VALIDADO"
    PENDENTE = "PENDENTE"
    DIVERGENTE = "DIVERGENTE"
    NAO_COBERTO_PELA_BASE = "NAO_COBERTO_PELA_BASE"
    SIMULACAO = "SIMULACAO"


class OrigemInformacaoFinalidade(str, Enum):
    """Procedência da informação de finalidade do produto."""

    DECLARACAO_USUARIO = "DECLARACAO_USUARIO"
    DOCUMENTO = "DOCUMENTO"
    REVISAO_HUMANA = "REVISAO_HUMANA"
    NAO_APLICAVEL = "NAO_APLICAVEL"


class StatusVerificacaoFinalidade(str, Enum):
    """Status de verificação da finalidade informada."""

    NAO_VERIFICADA = "NAO_VERIFICADA"
    VERIFICADA_DOCUMENTALMENTE = "VERIFICADA_DOCUMENTALMENTE"
    CONFIRMADA_REVISAO_HUMANA = "CONFIRMADA_REVISAO_HUMANA"
    NAO_APLICAVEL = "NAO_APLICAVEL"


class CategoriaRelatorio(str, Enum):
    """Categoria de apresentação no relatório para distinguir declaração de evidência documental."""

    VALIDADO_COM_BASE_DECLARACAO = "VALIDADO_COM_BASE_DECLARACAO"
    VALIDADO_COM_EVIDENCIA_DOCUMENTAL = "VALIDADO_COM_EVIDENCIA_DOCUMENTAL"
    PENDENTE_DE_INFORMACAO = "PENDENTE_DE_INFORMACAO"
    PENDENTE_DE_REVISAO_HUMANA = "PENDENTE_DE_REVISAO_HUMANA"
    DIVERGENTE_INCOMPATIBILIDADE_OBJETIVA = "DIVERGENTE_INCOMPATIBILIDADE_OBJETIVA"
    NAO_COBERTO_PELA_BASE_REQUER_ATUALIZACAO = "NAO_COBERTO_PELA_BASE_REQUER_ATUALIZACAO"
    SIMULACAO_EXCLUIDA_DE_RESULTADO_REAL = "SIMULACAO_EXCLUIDA_DE_RESULTADO_REAL"


class CoberturaReleaseOficial(str, Enum):
    """Cobertura da versão carregada em rtc_reference."""

    COBERTO = "COBERTO"
    PARCIAL = "PARCIAL"
    NAO_COBERTO = "NAO_COBERTO"


class CoberturaNormativa(str, Enum):
    """Cobertura identificada na legislação oficial (independente da release SQLite)."""

    FUNDAMENTO_IDENTIFICADO = "FUNDAMENTO_IDENTIFICADO"
    FUNDAMENTO_PARCIAL = "FUNDAMENTO_PARCIAL"
    PENDENTE_DE_DEFINICAO = "PENDENTE_DE_DEFINICAO"
    NAO_IDENTIFICADO = "NAO_IDENTIFICADO"


class FinalidadeProduto(str, Enum):
    """Valores padronizados para FINALIDADE_PRODUTO."""

    ALIMENTACAO_HUMANA = "ALIMENTACAO_HUMANA"
    ALIMENTACAO_ANIMAL = "ALIMENTACAO_ANIMAL"
    USO_INDUSTRIAL = "USO_INDUSTRIAL"
    USO_MEDICINAL = "USO_MEDICINAL"
    OUTRO = "OUTRO"
    NAO_INFORMADO = "NAO_INFORMADO"


class DestinacaoAnimal(str, Enum):
    """Valores padronizados para DESTINACAO_ANIMAL (condicional a ALIMENTACAO_ANIMAL)."""

    ANIMAIS_DOMESTICOS = "ANIMAIS_DOMESTICOS"
    PRODUCAO_AGROPECUARIA = "PRODUCAO_AGROPECUARIA"
    OUTROS_ANIMAIS = "OUTROS_ANIMAIS"
    NAO_INFORMADO = "NAO_INFORMADO"


class TipoDestinacaoAnimal(str, Enum):
    """Valores padronizados para TIPO_DESTINACAO_ANIMAL (condicional a ALIMENTACAO_ANIMAL)."""

    ALIMENTACAO_DIRETA_ANIMAL = "ALIMENTACAO_DIRETA_ANIMAL"
    FABRICACAO_RACAO_ANIMAL = "FABRICACAO_RACAO_ANIMAL"
    OUTRA_DESTINACAO = "OUTRA_DESTINACAO"
    NAO_INFORMADO = "NAO_INFORMADO"


@dataclass(frozen=True)
class ReferenceReleaseMetadata:
    """Metadados da release oficial resolvida dinamicamente em rtc_reference."""

    release_id: int
    source_repo: str
    source_tag: str
    source_commit_sha: str
    sqlite_sha256: str
    flyway_max_version: str
    status: str
    is_active: bool


@dataclass(frozen=True)
class OperationalContext:
    """Contexto operacional/regulatório opcional (fornecedor, adquirente, operação e MAPA)."""

    registro_mapa_exigido: bool | None = None
    registro_mapa_confirmado: bool | None = None
    fornecedor_regime_regular: bool | None = None
    adquirente_regime_regular: bool | None = None
    adquirente_produtor_rural_nao_contribuinte: bool | None = None
    uso_insumo_na_producao_de_bens: bool | None = None
    adquirente_direito_credito_presumido_art_168: bool | None = None
    operacao_importacao: bool | None = None
    parcela_insumo_efetivamente_utilizada_confirmada: bool | None = None
    hipotese_encerramento_diferimento: bool | None = None
    encerramento_diferimento_par_5_ocorrido: bool | None = None
    operacao_posterior_nao_diferida: bool | None = None
    encerramento_diferimento_par_9_ocorrido: bool | None = None
    operacao_sem_documento_fiscal: bool | None = None
    cenario_simulado_para_teste: bool = False


@dataclass(frozen=True)
class ProductInput:
    """Entrada cadastral do produto para análise preliminar no núcleo determinístico."""

    cod_produto: str
    descricao_produto: str
    ncm: str | None = None
    cest: str | None = None
    gtin: str | None = None
    unidade_medida: str | None = None
    categoria: str | None = None
    marca: str | None = None
    origem: str | None = None
    finalidade_produto: str | None = None
    destinacao_animal: str | None = None
    tipo_destinacao_animal: str | None = None
    caracteristicas_complementares: str | None = None
    origem_informacao_finalidade: OrigemInformacaoFinalidade | None = None
    status_verificacao_finalidade: StatusVerificacaoFinalidade | None = None
    tipo_dfe_codigo: int | None = None
    cclasstrib_informado: str | None = None
    cst_informado: str | None = None
    tributo_alvo: str | None = None
    contexto_operacional: OperationalContext | None = None


@dataclass(frozen=True)
class ProductValidationReport:
    """Resultado da validação cadastral básica sem inferência jurídica."""

    valido: bool
    ncm_normalizado: str | None
    ncm_possui_8_digitos: bool
    finalidade_normalizada: FinalidadeProduto
    destinacao_animal_normalizada: DestinacaoAnimal | None
    tipo_destinacao_animal_normalizado: TipoDestinacaoAnimal | None
    origem_informacao_finalidade: OrigemInformacaoFinalidade
    status_verificacao_finalidade: StatusVerificacaoFinalidade
    possui_texto_livre_complementar: bool
    erros_validacao: tuple[str, ...] = ()
    dados_ausentes: tuple[str, ...] = ()
    pendencias_cadastrais: tuple[str, ...] = ()


@dataclass(frozen=True)
class ExceptionEvidence:
    """Registro de exceção em EXCECAO_NCM_APLICAVEL."""

    encm_id: int
    encm_ncma_id: int
    encm_ncm_cd: str
    inicio_vigencia: date
    fim_vigencia: date | None
    cobre_ncm_consultado: bool


@dataclass(frozen=True)
class AnnexEvidence:
    """Registro de item de anexo em ANEXO vinculado a um NCM_APLICAVEL."""

    anxo_id: int
    anxo_numero: str
    anxo_numero_item: str
    anxo_texto_item: str


@dataclass(frozen=True)
class NcmLinkEvidence:
    """Vínculo vigente em NCM_APLICAVEL que cobre o NCM consultado."""

    ncma_id: int
    ncma_ncm_cd: str
    inicio_vigencia: date
    fim_vigencia: date | None
    anexo: AnnexEvidence
    excecoes_vigentes: tuple[ExceptionEvidence, ...]


@dataclass(frozen=True)
class OfficialCritiqueResult:
    """Resultado fiel da tabela-verdade A/E/S de NcmAplicavelService.criticar()."""

    status: ValidacaoTecnicaReceita
    tem_regras_ncm_na_classificacao: bool
    predicado_A_tem_ncm_aplicavel: bool | None
    predicado_E_tem_excecao_ncm_aplicavel: bool | None
    predicado_S_tem_ncm_aplicavel_sem_excecao: bool | None
    justificativa: str


@dataclass(frozen=True)
class RateStructureMetadata:
    """Separação arquitetural dos 5 conceitos de alíquota (sem cálculo financeiro na 5C.1)."""

    aliquota_referencia_base: dict[str, str | None]
    aliquota_padrao_fixada: dict[str, str | None]
    reducao_legal_aliquota: str | None
    percentual_reducao_tratamento: dict[str, str]
    aliquota_efetivamente_aplicavel: str
    nota_normativa: str


@dataclass(frozen=True)
class CandidateClassification:
    """Classificação tributária candidata identificada sempre por cltr_id (nunca só cltr_cd)."""

    cltr_id: int
    cltr_cd: str
    cltr_descricao: str
    sitr_id: int
    cst: str
    cst_descricao: str
    tributos: tuple[str, ...]
    trtr_id: int | None
    tratamento_descricao: str | None
    eh_simulacao_trtr_43: bool
    fdlg_id: int | None
    fdlg_texto_curto: str | None
    fdlg_referencia_normativa: str | None
    tmes_id: int | None
    tomador_especifico: str | None
    possui_restricao_ncm_aplicavel: bool
    vinculos_ncm: tuple[NcmLinkEvidence, ...]
    anexos: tuple[AnnexEvidence, ...]
    excecoes: tuple[ExceptionEvidence, ...]
    percentuais_reducao: dict[str, str]
    dfes_compativeis: tuple[str, ...]
    critica_tecnica: OfficialCritiqueResult


@dataclass(frozen=True)
class UnlinkedClassificationInfo:
    """Classificação vigente sem vínculo em NCM_APLICAVEL (caráter estritamente informativo)."""

    cltr_id: int
    cltr_cd: str
    tributos: tuple[str, ...]
    descricao: str
    fundamentacao_legal: str | None
    inicio_vigencia: date
    fim_vigencia: date | None
    outras_condicoes_identificadas: tuple[str, ...]
    limitacoes_aplicacao: tuple[str, ...]


@dataclass(frozen=True)
class CoverageSummary:
    """Cobertura separada entre release oficial carregada e legislação vigente/em tramitação."""

    cobertura_release_oficial: CoberturaReleaseOficial
    cobertura_normativa: CoberturaNormativa
    lacunas_release: tuple[str, ...]
    nota_transicao_2026_2027: str


@dataclass(frozen=True)
class QueryTrace:
    """Rastreabilidade de uma consulta somente leitura executada no PostgreSQL."""

    query_name: str
    tables: tuple[str, ...]
    row_count: int


@dataclass(frozen=True)
class EngineAnalysisResult:
    """Resultado estruturado da análise preliminar do núcleo determinístico (Etapa 5C.1)."""

    cod_produto: str
    descricao_produto: str
    ncm_informado: str | None
    ncm_vigente_na_data: bool | None
    ncm_descricao_oficial: str | None
    data_referencia: date
    release: ReferenceReleaseMetadata
    validacao_tecnica_receita: ValidacaoTecnicaReceita
    resultado_enquadramento: ResultadoEnquadramento
    categoria_relatorio: CategoriaRelatorio
    origem_informacao_finalidade: OrigemInformacaoFinalidade
    status_verificacao_finalidade: StatusVerificacaoFinalidade
    classificacoes_candidatas: tuple[CandidateClassification, ...]
    classificacoes_sem_vinculo_ncm_aplicavel: tuple[UnlinkedClassificationInfo, ...]
    classificacoes_por_codigo_informado: tuple[CandidateClassification, ...]
    estrutura_aliquotas: RateStructureMetadata
    cobertura: CoverageSummary
    dados_ausentes: tuple[str, ...]
    pendencias: tuple[str, ...]
    justificativa_tecnica: str
    rastreabilidade_consultas: tuple[QueryTrace, ...] = field(default_factory=tuple)
    avaliacoes_condicoes_por_classificacao: tuple[Any, ...] = field(default_factory=tuple)
    avaliacoes_por_codigo_informado: tuple[Any, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        """Serializa o resultado para dicionário compatível com JSON preservando tipos."""

        def _convert(value: Any) -> Any:
            if isinstance(value, Enum):
                return value.value
            if isinstance(value, date):
                return value.isoformat()
            if isinstance(value, Decimal):
                return str(value)
            if isinstance(value, dict):
                return {k: _convert(v) for k, v in value.items()}
            if isinstance(value, (list, tuple)):
                return [_convert(v) for v in value]
            return value

        raw = asdict(self)
        data = _convert(raw)
        data["VALIDACAO_TECNICA_RECEITA"] = self.validacao_tecnica_receita.value
        data["RESULTADO_ENQUADRAMENTO"] = self.resultado_enquadramento.value
        data["RESULTADO_CONSOLIDADO_PRODUTO"] = self.resultado_enquadramento.value
        data["ORIGEM_INFORMACAO_FINALIDADE"] = self.origem_informacao_finalidade.value
        data["STATUS_VERIFICACAO_FINALIDADE"] = self.status_verificacao_finalidade.value
        data["CATEGORIA_RELATORIO"] = self.categoria_relatorio.value
        data["CANDIDATOS_COM_RESTRICAO_NCM"] = data["classificacoes_candidatas"]
        data["CLASSIFICACOES_SEM_VINCULO_NCM_APLICAVEL"] = data[
            "classificacoes_sem_vinculo_ncm_aplicavel"
        ]
        for ev in data.get("avaliacoes_condicoes_por_classificacao", []):
            ev["RESULTADO_CLASSIFICACAO"] = ev.get("resultado_classificacao")
            for cond in ev.get("condicoes_avaliadas", []):
                cond["ESCOPO_CONDICAO"] = cond.get("escopo_condicao")
            if ev.get("ciclo_vida_diferimento"):
                cv = ev["ciclo_vida_diferimento"]
                ev["ELEGIBILIDADE_DIFERIMENTO"] = cv.get("elegibilidade_diferimento")
                ev["MANUTENCAO_DIFERIMENTO"] = cv.get("manutencao_diferimento")
                ev["EVENTO_ENCERRAMENTO_DIFERIMENTO"] = cv.get("evento_encerramento_diferimento")
                ev["STATUS_DIFERIMENTO"] = cv.get("status_diferimento")
        for ev in data.get("avaliacoes_por_codigo_informado", []):
            ev["RESULTADO_CLASSIFICACAO"] = ev.get("resultado_classificacao")
            for cond in ev.get("condicoes_avaliadas", []):
                cond["ESCOPO_CONDICAO"] = cond.get("escopo_condicao")
            if ev.get("ciclo_vida_diferimento"):
                cv = ev["ciclo_vida_diferimento"]
                ev["ELEGIBILIDADE_DIFERIMENTO"] = cv.get("elegibilidade_diferimento")
                ev["MANUTENCAO_DIFERIMENTO"] = cv.get("manutencao_diferimento")
                ev["EVENTO_ENCERRAMENTO_DIFERIMENTO"] = cv.get("evento_encerramento_diferimento")
                ev["STATUS_DIFERIMENTO"] = cv.get("status_diferimento")
        return data
