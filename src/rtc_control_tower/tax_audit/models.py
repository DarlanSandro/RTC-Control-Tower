"""Modelos da camada de orquestração de auditoria tributária (Fechamento Etapa 8)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from rtc_control_tower.engine.engine_result import (
    EngineAnalysisResult,
    ReferenceReleaseMetadata,
)
from rtc_control_tower.ingestion.models import ParsedProductRow


@dataclass(frozen=True)
class GroupBDivergence:
    """Divergência objetiva entre o cadastro tributário atual (Grupo B) e a referência oficial IBS/CBS."""

    cod_produto: str
    tributo: str  # 'IBS_CBS' | 'PIS_COFINS'
    campo_grupo_b: str
    valor_informado_cliente: str
    valor_referencia_ou_esperado: str
    severidade: str  # 'alta' | 'media' | 'informativa'
    motivo: str


@dataclass(frozen=True)
class ConditionalQuestion:
    """Pergunta condicional gerada somente quando uma regra depende de informação ausente."""

    cod_produto: str
    question_code: str
    question_text: str
    reason: str
    suggested_action: str


@dataclass(frozen=True)
class ConferenceSummary:
    """Resultado executivo da conferência IBS/CBS baseado na base oficial RFB 1.7.3."""

    cclasstrib_arquivo: str
    cst_ibs_cbs: str
    cclasstrib_conferido: str
    percentual_reducao: int
    enquadramento: str
    anexo_item: str
    resultado: str  # 'Confere' | 'Preenchido (estava em branco)' | 'Alterado (arquivo: X)'
    status: str  # 'OK' | 'Revisar'
    cor_destaque: str  # 'nenhuma' | 'verde' | 'salmao' | 'amarelo'
    impacto_tributario: str
    observacao: str
    o_que_conferir: str


@dataclass(frozen=True)
class FileInconsistency:
    """Inconsistência estrutural ou cadastral detectada no arquivo enviado."""

    cod_produto: str
    nome: str
    ncm: str
    cst_arquivo: str
    cclasstrib_arquivo: str
    problema: str


@dataclass(frozen=True)
class AuditedProductRecord:
    """Consolidação auditada de um produto importado (Reforma Tributária IBS/CBS/IS + Conferência + pendências)."""

    row: ParsedProductRow
    product_id: str | None
    engine_result: EngineAnalysisResult
    conference: ConferenceSummary
    divergences: tuple[GroupBDivergence, ...]
    conditional_questions: tuple[ConditionalQuestion, ...]
    product_snapshot: dict[str, Any]


@dataclass(frozen=True)
class AuditBatchResult:
    """Resultado completo de um lote auditado pronto para persistência e geração do Excel (7 abas)."""

    file_name: str
    file_sha256: str
    template_version: str
    reference_date: date
    release: ReferenceReleaseMetadata
    is_synthetic_demo: bool
    items: tuple[AuditedProductRecord, ...]
    rejected_rows: tuple[ParsedProductRow, ...]
    file_inconsistencies: tuple[FileInconsistency, ...] = ()
    analysis_run_id: str | None = None

    @property
    def summary_metrics(self) -> dict[str, int]:
        total_items = len(self.items)
        with_ncm = sum(1 for it in self.items if it.row.ncm_normalizado)
        with_candidates = sum(
            1 for it in self.items if len(it.engine_result.classificacoes_candidatas) > 0
        )
        total_pendencies = sum(len(it.conditional_questions) for it in self.items)
        total_divergences = sum(len(it.divergences) for it in self.items)
        preenchidos = sum(
            1 for it in self.items if it.conference.resultado.startswith("Preenchido")
        )
        conferem = sum(1 for it in self.items if it.conference.resultado == "Confere")
        alterados = sum(
            1 for it in self.items if it.conference.resultado.startswith("Alterado")
        )
        revisar = sum(1 for it in self.items if it.conference.status == "Revisar")
        return {
            "total_importados": total_items + len(self.rejected_rows),
            "total_analisados": total_items,
            "total_rejeitados_importacao": len(self.rejected_rows),
            "com_ncm_valido": with_ncm,
            "com_candidatos_ncm_oficial": with_candidates,
            "total_pendencias": total_pendencies,
            "total_divergencias": total_divergences,
            "preenchidos_em_branco": preenchidos,
            "conferem": conferem,
            "alterados": alterados,
            "revisar": revisar,
            "inconsistencias_arquivo": len(self.file_inconsistencies),
        }
