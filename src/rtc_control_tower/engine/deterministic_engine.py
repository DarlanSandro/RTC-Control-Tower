"""Orquestrador do núcleo determinístico preliminar (Etapa 5C.1).

Responsabilidade estrita da Etapa 5C.1:
- Resolver inequivocamente a release oficial por (source_tag, commit_sha, sqlite_sha256).
- Validar dados cadastrais básicos sem inferir características por texto livre.
- Localizar todas as classificações candidatas por NCM (e eventuais códigos informados),
  preservando múltiplas correspondências, colisões por cltr_id/tributo, anexos e exceções.
- Executar a crítica técnica oficial A/E/S (NcmAplicavelService.criticar()).
- Produzir análise preliminar rastreável SEM promover automaticamente nenhum candidato
  a enquadramento tributário definitivo.
"""

from __future__ import annotations

from datetime import date

import psycopg

from rtc_control_tower.engine.condition_evaluator import (
    ClassificationEligibility,
    evaluate_candidate_conditions,
)
from rtc_control_tower.engine.engine_result import (
    CandidateClassification,
    CategoriaRelatorio,
    CoberturaNormativa,
    CoberturaReleaseOficial,
    CoverageSummary,
    EngineAnalysisResult,
    ProductInput,
    QueryTrace,
    RateStructureMetadata,
    ReferenceReleaseMetadata,
    ResultadoEnquadramento,
    ValidacaoTecnicaReceita,
)
from rtc_control_tower.engine.ncm_candidate_finder import NcmCandidateFinder
from rtc_control_tower.engine.product_validator import validate_product_input
from rtc_control_tower.engine.reference_resolver import (
    OFFICIAL_COMMIT_SHA,
    OFFICIAL_SOURCE_TAG,
    OFFICIAL_SQLITE_SHA256,
    resolve_reference_release,
)


def _build_coverage_and_rates(
    ref_date: date,
    ref_rates: dict[str, str | None],
    candidates: tuple[CandidateClassification, ...],
) -> tuple[CoverageSummary, RateStructureMetadata]:
    year = ref_date.year
    reducoes_amostra: dict[str, str] = {}
    if len(candidates) == 1:
        reducoes_amostra = dict(candidates[0].percentuais_reducao)

    if year < 2026:
        cov = CoverageSummary(
            cobertura_release_oficial=CoberturaReleaseOficial.NAO_COBERTO,
            cobertura_normativa=CoberturaNormativa.FUNDAMENTO_IDENTIFICADO,
            lacunas_release=("AUSENCIA_DE_VIGENCIA_ANTES_DE_2026_01_01",),
            nota_transicao_2026_2027=(
                "Data anterior ao início de vigência do período de teste da LC 214/2025 (01/01/2026)."
            ),
        )
        rates = RateStructureMetadata(
            aliquota_referencia_base={},
            aliquota_padrao_fixada={},
            reducao_legal_aliquota=None,
            percentual_reducao_tratamento=reducoes_amostra,
            aliquota_efetivamente_aplicavel="NAO_CALCULADA_NA_ETAPA_5C1",
            nota_normativa="Sem vigência de IBS/CBS/IS antes de 01/01/2026.",
        )
        return (cov, rates)

    if year == 2026:
        cov = CoverageSummary(
            cobertura_release_oficial=CoberturaReleaseOficial.COBERTO,
            cobertura_normativa=CoberturaNormativa.FUNDAMENTO_IDENTIFICADO,
            lacunas_release=(),
            nota_transicao_2026_2027=(
                "Ano de teste 2026 (LC 214/2025): alíquotas de teste (CBS 0,9%, IBS 0,1%) "
                "não equivalem a valor efetivamente devido; eventual dispensa/compensação "
                "depende do art. 348 da LC 214/2025 (obrigações acessórias e regime do Simples Nacional)."
            ),
        )
        rates = RateStructureMetadata(
            aliquota_referencia_base=ref_rates,
            aliquota_padrao_fixada={"CBS": None, "IBSUF": None, "IBSMun": None},
            reducao_legal_aliquota=None,
            percentual_reducao_tratamento=reducoes_amostra,
            aliquota_efetivamente_aplicavel="NAO_CALCULADA_NA_ETAPA_5C1",
            nota_normativa=(
                "Alíquotas de referência 2026 carregadas da release 1.7.3 (período de teste). "
                "Cálculo financeiro fora do escopo da Etapa 5C.1."
            ),
        )
        return (cov, rates)

    # 2027 ou posterior
    lacunas = [
        "AUSENCIA_DE_ALIQUOTA_REFERENCIA_CBS_IBS_2027_OU_POSTERIOR_NA_RELEASE_1_7_3",
        "AUSENCIA_DE_ALIQUOTAS_IS_37_NULL_NA_RELEASE_1_7_3",
    ]
    cov_norm = (
        CoberturaNormativa.FUNDAMENTO_PARCIAL
        if year == 2027
        else CoberturaNormativa.PENDENTE_DE_DEFINICAO
    )
    cov = CoverageSummary(
        cobertura_release_oficial=CoberturaReleaseOficial.PARCIAL,
        cobertura_normativa=cov_norm,
        lacunas_release=tuple(lacunas),
        nota_transicao_2026_2027=(
            "2027-2028: IBS previsto no art. 344 da LC 214/2025 (0,05% UF + 0,05% Mun); "
            "CBS segue art. 347 (redução de 0,1 p.p. sobre a alíquota do art. 14; TCU Acórdão 2.933/2026 "
            "calculou 11,3%, pendente de Resolução do Senado conforme informação normativa versionada); "
            "IS regulado pela MP 1.399/2026 (efeitos em 02/02/2027, Comissão Mista) fora da release 1.7.3."
        ),
    )
    rates = RateStructureMetadata(
        aliquota_referencia_base=ref_rates,
        aliquota_padrao_fixada={"CBS": None, "IBSUF": None, "IBSMun": None, "IS": None},
        reducao_legal_aliquota="Art. 347 da LC 214/2025: -0,1 ponto percentual na CBS (2027-2028), ressalvados combustíveis (arts. 172-180).",
        percentual_reducao_tratamento=reducoes_amostra,
        aliquota_efetivamente_aplicavel="NAO_CALCULADA_NA_ETAPA_5C1",
        nota_normativa=(
            "A release 1.7.3 não contém alíquotas de referência para 2027+ e possui 37/37 NULL para IS "
            "(nunca interpretar NULL como zero ou isenção)."
        ),
    )
    return (cov, rates)


class DeterministicTaxEngine:
    """Núcleo determinístico preliminar da Etapa 5C.1 (somente leitura em rtc_reference)."""

    def __init__(
        self,
        conn: psycopg.Connection,
        *,
        source_tag: str = OFFICIAL_SOURCE_TAG,
        source_commit_sha: str = OFFICIAL_COMMIT_SHA,
        sqlite_sha256: str = OFFICIAL_SQLITE_SHA256,
    ) -> None:
        self._conn = conn
        self._release: ReferenceReleaseMetadata = resolve_reference_release(
            conn,
            source_tag=source_tag,
            source_commit_sha=source_commit_sha,
            sqlite_sha256=sqlite_sha256,
        )
        self._finder = NcmCandidateFinder(conn, self._release.release_id)

    @property
    def release(self) -> ReferenceReleaseMetadata:
        return self._release

    def analyze_product(
        self, product: ProductInput, ref_date: date
    ) -> EngineAnalysisResult:
        """Executa análise preliminar determinística de um produto para uma data de referência."""
        traces: list[QueryTrace] = []
        validation = validate_product_input(product)

        ref_rates, rate_trace = self._finder.fetch_reference_rates(ref_date)
        traces.append(rate_trace)

        ncm_vigente: bool | None = None
        ncm_desc: str | None = None
        candidates: tuple[CandidateClassification, ...] = ()
        informed_matches: tuple[CandidateClassification, ...] = ()

        unlinked_classifications, unlinked_traces = (
            self._finder.find_classifications_without_ncm_link(
                ref_date, exclude_nbs_only=True
            )
        )
        traces.extend(unlinked_traces)

        if validation.ncm_possui_8_digitos and validation.ncm_normalizado:
            ncm_vigente, ncm_desc, ncm_trace = self._finder.lookup_ncm(
                validation.ncm_normalizado, ref_date
            )
            traces.append(ncm_trace)
            if ncm_vigente:
                candidates, cand_traces = self._finder.find_candidates_by_ncm(
                    validation.ncm_normalizado, ref_date
                )
                traces.extend(cand_traces)

        if product.cclasstrib_informado:
            informed_matches, inf_traces = self._finder.find_classifications_by_code(
                product.cclasstrib_informado,
                ncm_8d=validation.ncm_normalizado if validation.ncm_possui_8_digitos else None,
                ref_date=ref_date,
                cst=product.cst_informado,
                tributo_sigla=product.tributo_alvo,
                incluir_nao_vigentes_tributo=True,
            )
            traces.extend(inf_traces)

        cov, rates_meta = _build_coverage_and_rates(ref_date, ref_rates, candidates)
        pendencias: list[str] = list(validation.erros_validacao) + list(
            validation.pendencias_cadastrais
        )

        # Determinação separada de VALIDACAO_TECNICA_RECEITA e RESULTADO_ENQUADRAMENTO
        # (Na Etapa 5C.1, nenhum candidato é promovido automaticamente a VALIDADO definitivo.)
        validacao_tecnica = ValidacaoTecnicaReceita.NAO_EXECUTADA
        enquadramento = ResultadoEnquadramento.PENDENTE
        categoria = CategoriaRelatorio.PENDENTE_DE_REVISAO_HUMANA
        justificativa = ""

        # 1. Registro fictício TRTR_ID = 43
        if any(c.eh_simulacao_trtr_43 for c in informed_matches) or any(
            c.eh_simulacao_trtr_43 for c in candidates
        ):
            validacao_tecnica = ValidacaoTecnicaReceita.ACEITA
            enquadramento = ResultadoEnquadramento.SIMULACAO
            categoria = CategoriaRelatorio.SIMULACAO_EXCLUIDA_DE_RESULTADO_REAL
            justificativa = (
                "Classificação vinculada a TRTR_ID=43 ('Alíquota fixa fictícia'): "
                "sinalizada como SIMULACAO e excluída de qualquer resultado tributário real."
            )
        # 2. Data fora de cobertura da release 1.7.3 (antes de 2026 ou 2027+)
        elif ref_date.year < 2026 or ref_date.year >= 2027:
            validacao_tecnica = (
                ValidacaoTecnicaReceita.NAO_EXECUTADA
                if ref_date.year < 2026
                else ValidacaoTecnicaReceita.ACEITA
                if any(
                    c.critica_tecnica.status == ValidacaoTecnicaReceita.ACEITA
                    for c in (informed_matches or candidates)
                )
                else ValidacaoTecnicaReceita.NAO_EXECUTADA
            )
            enquadramento = ResultadoEnquadramento.NAO_COBERTO_PELA_BASE
            categoria = CategoriaRelatorio.NAO_COBERTO_PELA_BASE_REQUER_ATUALIZACAO
            justificativa = (
                f"A release oficial {self._release.source_tag} não possui cobertura integral para "
                f"{ref_date.isoformat()} ({', '.join(cov.lacunas_release)})."
            )
            pendencias.append(
                "Necessária atualização da base oficial de referências para o período consultado."
            )
        # 3. NCM inválido ou expirado na data de referência
        elif not validation.valido or (
            validation.ncm_possui_8_digitos and ncm_vigente is False
        ):
            validacao_tecnica = (
                ValidacaoTecnicaReceita.REJEITADA
                if ncm_vigente is False
                else ValidacaoTecnicaReceita.NAO_EXECUTADA
            )
            enquadramento = (
                ResultadoEnquadramento.DIVERGENTE
                if ncm_vigente is False
                else ResultadoEnquadramento.PENDENTE
            )
            categoria = (
                CategoriaRelatorio.DIVERGENTE_INCOMPATIBILIDADE_OBJETIVA
                if ncm_vigente is False
                else CategoriaRelatorio.PENDENTE_DE_INFORMACAO
            )
            justificativa = (
                f"NCM '{validation.ncm_normalizado}' não encontrado ou expirado em {ref_date.isoformat()} na tabela rtc_reference.ncm."
                if ncm_vigente is False
                else "Validação cadastral básica incompleta ou inválida; crítica técnica não executada."
            )
        # 4. Avaliação de classificação explicitamente informada pelo cliente
        elif informed_matches:
            # Verifica compatibilidade de DF-e quando informado
            dfe_tag = f"({product.tipo_dfe_codigo})" if product.tipo_dfe_codigo is not None else None
            any_accepted = any(
                c.critica_tecnica.status == ValidacaoTecnicaReceita.ACEITA
                for c in informed_matches
            )
            all_rejected = all(
                c.critica_tecnica.status == ValidacaoTecnicaReceita.REJEITADA
                for c in informed_matches
            )
            dfe_incompat = bool(
                dfe_tag
                and all(
                    not any(dfe_tag in d for d in c.dfes_compativeis)
                    for c in informed_matches
                )
            )

            if all_rejected or dfe_incompat:
                validacao_tecnica = ValidacaoTecnicaReceita.REJEITADA
                enquadramento = ResultadoEnquadramento.DIVERGENTE
                categoria = CategoriaRelatorio.DIVERGENTE_INCOMPATIBILIDADE_OBJETIVA
                justificativa = (
                    "Classificação informada incompatível com o tipo de DF-e em tipo_dfe_classificacao."
                    if dfe_incompat
                    else "Classificação informada rejeitada pela crítica técnica oficial A/E/S."
                )
            else:
                validacao_tecnica = (
                    ValidacaoTecnicaReceita.ACEITA
                    if any_accepted
                    else ValidacaoTecnicaReceita.NAO_EXECUTADA
                )
                enquadramento = ResultadoEnquadramento.PENDENTE
                categoria = CategoriaRelatorio.PENDENTE_DE_REVISAO_HUMANA
                if len(informed_matches) > 1:
                    pendencias.append(
                        f"Colisão de cltr_cd='{product.cclasstrib_informado}': localizadas {len(informed_matches)} classificações distintas por cltr_id e tributo."
                    )
                pendencias.append(
                    "Análise preliminar da Etapa 5C.1: aceitação técnica não converte automaticamente em enquadramento tributário definitivo."
                )
                justificativa = (
                    f"Crítica técnica oficial executada para cltr_cd='{product.cclasstrib_informado}' "
                    f"({len(informed_matches)} registro(s) por cltr_id). Mantido como PENDENTE na análise preliminar."
                )
        # 5. Análise preliminar por NCM (preservando todos os candidatos sem escolha automática)
        else:
            accepted_cands = [
                c
                for c in candidates
                if c.critica_tecnica.status == ValidacaoTecnicaReceita.ACEITA
            ]
            if accepted_cands:
                validacao_tecnica = ValidacaoTecnicaReceita.ACEITA
            elif candidates:
                validacao_tecnica = ValidacaoTecnicaReceita.REJEITADA
            else:
                validacao_tecnica = ValidacaoTecnicaReceita.NAO_EXECUTADA

            enquadramento = ResultadoEnquadramento.PENDENTE
            categoria = (
                CategoriaRelatorio.PENDENTE_DE_INFORMACAO
                if validation.dados_ausentes
                else CategoriaRelatorio.PENDENTE_DE_REVISAO_HUMANA
            )
            if not candidates:
                pendencias.append(
                    f"Sem correspondência específica na tabela NCM_APLICAVEL para NCM {validation.ncm_normalizado} "
                    f"(não significa inexistência de tratamento tributário): existem {len(unlinked_classifications)} "
                    "classificações vigentes sem vínculo específico em NCM_APLICAVEL listadas em "
                    "CLASSIFICACOES_SEM_VINCULO_NCM_APLICAVEL (incluindo 000001, não atribuído automaticamente)."
                )
            elif len(accepted_cands) > 1:
                pendencias.append(
                    f"Múltiplas classificações candidatas aceitas pela crítica técnica ({len(accepted_cands)} de {len(candidates)}): "
                    "exige verificação das condições legais dos anexos e do cenário operacional."
                )
            pendencias.append(
                "Análise preliminar da Etapa 5C.1/5C.1.1: nenhum candidato (com ou sem vínculo NCM) é promovido automaticamente a enquadramento definitivo."
            )
            if not candidates:
                justificativa = (
                    f"Não foram localizadas correspondências específicas em NCM_APLICAVEL para o NCM {validation.ncm_normalizado}. "
                    f"Isso não implica inexistência de tratamento tributário: foram preservadas {len(unlinked_classifications)} "
                    "classificações vigentes sem vínculo específico de NCM em CLASSIFICACOES_SEM_VINCULO_NCM_APLICAVEL "
                    "(caráter informativo; nenhuma atribuída automaticamente)."
                )
            else:
                justificativa = (
                    f"Localizados {len(candidates)} candidato(s) com restrição específica em NCM_APLICAVEL para NCM {validation.ncm_normalizado} "
                    f"({len(accepted_cands)} aceito(s) pela crítica técnica A/E/S), além de {len(unlinked_classifications)} "
                    "classificações vigentes sem vínculo específico de NCM em coleção informativa separada. "
                    "Resultado preliminar mantido como PENDENTE para preservação de todas as hipóteses."
                )

        # Avaliação determinística individual das condições legais (Etapa 5C.2)
        # Somente sobre candidatos reais (CANDIDATOS_COM_RESTRICAO_NCM e códigos informados);
        # NUNCA sobre as 129 classificações informativas de CLASSIFICACOES_SEM_VINCULO_NCM_APLICAVEL.
        eligibilities_ncm: tuple[ClassificationEligibility, ...] = tuple(
            evaluate_candidate_conditions(cand, product, validation, ref_date)
            for cand in candidates
        )
        eligibilities_informed: tuple[ClassificationEligibility, ...] = tuple(
            evaluate_candidate_conditions(cand, product, validation, ref_date)
            for cand in informed_matches
        )

        # Regra 5C.2.1 §7: quando todos os benefícios em NCM_APLICAVEL forem DIVERGENTE,
        # o resultado consolidado do produto permanece PENDENTE (nunca DIVERGENTE global e sem fallback automático 000001).
        if (
            eligibilities_ncm
            and not informed_matches
            and all(
                e.resultado_classificacao == ResultadoEnquadramento.DIVERGENTE
                for e in eligibilities_ncm
            )
            and enquadramento == ResultadoEnquadramento.PENDENTE
        ):
            pendencias.append(
                "Todos os benefícios específicos encontrados em NCM_APLICAVEL foram incompatíveis (DIVERGENTE); "
                "resultado consolidado do produto mantido como PENDENTE sem atribuição automática de 000001."
            )

        return EngineAnalysisResult(
            cod_produto=product.cod_produto,
            descricao_produto=product.descricao_produto,
            ncm_informado=validation.ncm_normalizado,
            ncm_vigente_na_data=ncm_vigente,
            ncm_descricao_oficial=ncm_desc,
            data_referencia=ref_date,
            release=self._release,
            validacao_tecnica_receita=validacao_tecnica,
            resultado_enquadramento=enquadramento,
            categoria_relatorio=categoria,
            origem_informacao_finalidade=validation.origem_informacao_finalidade,
            status_verificacao_finalidade=validation.status_verificacao_finalidade,
            classificacoes_candidatas=candidates,
            classificacoes_sem_vinculo_ncm_aplicavel=unlinked_classifications,
            classificacoes_por_codigo_informado=informed_matches,
            avaliacoes_condicoes_por_classificacao=eligibilities_ncm,
            avaliacoes_por_codigo_informado=eligibilities_informed,
            estrutura_aliquotas=rates_meta,
            cobertura=cov,
            dados_ausentes=validation.dados_ausentes,
            pendencias=tuple(dict.fromkeys(pendencias)),
            justificativa_tecnica=justificativa,
            rastreabilidade_consultas=tuple(traces),
        )
