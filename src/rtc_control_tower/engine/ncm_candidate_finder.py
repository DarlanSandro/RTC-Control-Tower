"""Consultas parametrizadas somente leitura em rtc_reference para localização de candidatos."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal

import psycopg

from rtc_control_tower.engine.engine_result import (
    AnnexEvidence,
    CandidateClassification,
    ExceptionEvidence,
    NcmLinkEvidence,
    QueryTrace,
    UnlinkedClassificationInfo,
)
from rtc_control_tower.engine.ncm_exception_evaluator import (
    evaluate_classification_exceptions,
    matches_prefix,
)

FICTITIOUS_TREATMENT_ID = 43


class NcmCandidateFinder:
    """Localiza NCM, prefixos aplicáveis, exceções e metadados tributários em rtc_reference."""

    def __init__(self, conn: psycopg.Connection, release_id: int) -> None:
        self._conn = conn
        self._release_id = release_id

    def lookup_ncm(
        self, ncm_8d: str, ref_date: date
    ) -> tuple[bool, str | None, QueryTrace]:
        """Verifica se o NCM de 8 dígitos existe e está vigente em rtc_reference.ncm."""
        with self._conn.cursor() as cur:
            cur.execute(
                """
                SELECT ncm_cd, ncm_descricao
                FROM rtc_reference.ncm
                WHERE release_id = %s
                  AND ncm_cd = %s
                  AND LENGTH(ncm_cd) = 8
                  AND ncm_inicio_vigencia <= %s
                  AND (ncm_fim_vigencia IS NULL OR ncm_fim_vigencia >= %s)
                """,
                (self._release_id, ncm_8d, ref_date, ref_date),
            )
            row = cur.fetchone()
        trace = QueryTrace(
            query_name="lookup_ncm_vigente",
            tables=("rtc_reference.ncm",),
            row_count=1 if row else 0,
        )
        if not row:
            return (False, None, trace)
        return (True, str(row[1]), trace)

    def fetch_reference_rates(
        self, ref_date: date
    ) -> tuple[dict[str, str | None], QueryTrace]:
        """Consulta alíquotas de referência vigentes na data (sem cálculo financeiro)."""
        with self._conn.cursor() as cur:
            cur.execute(
                """
                SELECT t.tbto_sigla, ar.alre_valor
                FROM rtc_reference.aliquota_referencia ar
                JOIN rtc_reference.tributo t
                  ON t.release_id = ar.release_id
                 AND t.tbto_id = ar.alre_tbto_id
                WHERE ar.release_id = %s
                  AND ar.alre_inicio_vigencia <= %s
                  AND (ar.alre_fim_vigencia IS NULL OR ar.alre_fim_vigencia >= %s)
                  AND t.tbto_inicio_vigencia <= %s
                  AND (t.tbto_fim_vigencia IS NULL OR t.tbto_fim_vigencia >= %s)
                ORDER BY t.tbto_id
                """,
                (self._release_id, ref_date, ref_date, ref_date, ref_date),
            )
            rows = cur.fetchall()
        rates: dict[str, str | None] = {}
        for sigla, valor in rows:
            rates[str(sigla)] = (
                None if valor is None else str(Decimal(str(valor)))
            )
        trace = QueryTrace(
            query_name="fetch_aliquota_referencia_vigente",
            tables=("rtc_reference.aliquota_referencia", "rtc_reference.tributo"),
            row_count=len(rows),
        )
        return (rates, trace)

    def find_candidates_by_ncm(
        self, ncm_8d: str, ref_date: date
    ) -> tuple[tuple[CandidateClassification, ...], tuple[QueryTrace, ...]]:
        """Localiza todas as classificações candidatas em ncm_aplicavel por prefixo (2–8 dígitos)."""
        traces: list[QueryTrace] = []
        with self._conn.cursor() as cur:
            cur.execute(
                """
                SELECT DISTINCT na.ncma_cltr_id
                FROM rtc_reference.ncm_aplicavel na
                JOIN rtc_reference.classificacao_tributaria ct
                  ON ct.release_id = na.release_id
                 AND ct.cltr_id = na.ncma_cltr_id
                WHERE na.release_id = %s
                  AND na.ncma_ncm_cd = LEFT(%s, LENGTH(na.ncma_ncm_cd))
                  AND na.ncma_inicio_vigencia <= %s
                  AND (na.ncma_fim_vigencia IS NULL OR na.ncma_fim_vigencia >= %s)
                  AND ct.cltr_inicio_vigencia <= %s
                  AND (ct.cltr_fim_vigencia IS NULL OR ct.cltr_fim_vigencia >= %s)
                ORDER BY na.ncma_cltr_id
                """,
                (self._release_id, ncm_8d, ref_date, ref_date, ref_date, ref_date),
            )
            cltr_ids = [int(r[0]) for r in cur.fetchall()]
        traces.append(
            QueryTrace(
                query_name="find_cltr_ids_by_ncm_prefix",
                tables=(
                    "rtc_reference.ncm_aplicavel",
                    "rtc_reference.classificacao_tributaria",
                ),
                row_count=len(cltr_ids),
            )
        )
        if not cltr_ids:
            return ((), tuple(traces))

        candidates, detail_traces = self._hydrate_classifications(
            cltr_ids=cltr_ids, ncm_8d=ncm_8d, ref_date=ref_date
        )
        traces.extend(detail_traces)
        return (candidates, tuple(traces))

    def find_classifications_by_code(
        self,
        cltr_cd: str,
        *,
        ncm_8d: str | None,
        ref_date: date,
        cst: str | None = None,
        tributo_sigla: str | None = None,
        incluir_nao_vigentes_tributo: bool = False,
    ) -> tuple[tuple[CandidateClassification, ...], tuple[QueryTrace, ...]]:
        """Busca TODAS as ocorrências de cltr_cd preservando colisões por cltr_id e tributo."""
        traces: list[QueryTrace] = []
        with self._conn.cursor() as cur:
            params: list = [self._release_id, cltr_cd.strip(), ref_date, ref_date]
            extra_sql = ""
            if cst:
                extra_sql += " AND st.sitr_cd = %s"
                params.append(cst.strip())
            if tributo_sigla:
                extra_sql += """
                  AND EXISTS (
                      SELECT 1
                      FROM rtc_reference.tributo_situacao_tributaria tst
                      JOIN rtc_reference.tributo tb
                        ON tb.release_id = tst.release_id AND tb.tbto_id = tst.trst_tbto_id
                      WHERE tst.release_id = st.release_id
                        AND tst.trst_sitr_id = st.sitr_id
                        AND UPPER(tb.tbto_sigla) = UPPER(%s)
                  )
                """
                params.append(tributo_sigla.strip())
            cur.execute(
                f"""
                SELECT DISTINCT ct.cltr_id
                FROM rtc_reference.classificacao_tributaria ct
                JOIN rtc_reference.situacao_tributaria st
                  ON st.release_id = ct.release_id AND st.sitr_id = ct.cltr_sitr_id
                WHERE ct.release_id = %s
                  AND ct.cltr_cd = %s
                  AND ct.cltr_inicio_vigencia <= %s
                  AND (ct.cltr_fim_vigencia IS NULL OR ct.cltr_fim_vigencia >= %s)
                  {extra_sql}
                ORDER BY ct.cltr_id
                """,
                tuple(params),
            )
            cltr_ids = [int(r[0]) for r in cur.fetchall()]
        traces.append(
            QueryTrace(
                query_name="find_cltr_ids_by_code",
                tables=(
                    "rtc_reference.classificacao_tributaria",
                    "rtc_reference.situacao_tributaria",
                ),
                row_count=len(cltr_ids),
            )
        )
        if not cltr_ids:
            return ((), tuple(traces))

        candidates, detail_traces = self._hydrate_classifications(
            cltr_ids=cltr_ids,
            ncm_8d=ncm_8d,
            ref_date=ref_date,
            incluir_nao_vigentes_tributo=incluir_nao_vigentes_tributo,
        )
        traces.extend(detail_traces)
        return (candidates, tuple(traces))

    def find_classifications_without_ncm_link(
        self,
        ref_date: date,
        *,
        exclude_nbs_only: bool = True,
    ) -> tuple[tuple[UnlinkedClassificationInfo, ...], tuple[QueryTrace, ...]]:
        """Lista classificações vigentes sem vínculo em NCM_APLICAVEL (caráter informativo).

        Não atribui nenhuma classificação ao produto; preserva condições adicionais e limitações.
        """
        traces: list[QueryTrace] = []
        nbs_filter = "AND COALESCE(ct.cltr_nomenclatura, '') <> 'NBS'" if exclude_nbs_only else ""
        with self._conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT
                    ct.cltr_id,
                    ct.cltr_cd,
                    ct.cltr_descricao,
                    ct.cltr_nomenclatura,
                    ct.cltr_anexo,
                    ct.cltr_inicio_vigencia,
                    ct.cltr_fim_vigencia,
                    tm.tmes_nome,
                    tr.trtr_id,
                    tr.trtr_descricao,
                    fl.fdlg_texto_curto,
                    ARRAY(
                        SELECT DISTINCT tb.tbto_sigla
                        FROM rtc_reference.tributo_situacao_tributaria tst
                        JOIN rtc_reference.tributo tb
                          ON tb.release_id = tst.release_id AND tb.tbto_id = tst.trst_tbto_id
                        WHERE tst.release_id = ct.release_id
                          AND tst.trst_sitr_id = ct.cltr_sitr_id
                          AND tst.trst_inicio_vigencia <= %s
                          AND (tst.trst_fim_vigencia IS NULL OR tst.trst_fim_vigencia >= %s)
                          AND tb.tbto_inicio_vigencia <= %s
                          AND (tb.tbto_fim_vigencia IS NULL OR tb.tbto_fim_vigencia >= %s)
                        ORDER BY tb.tbto_sigla
                    ) AS tributos,
                    ARRAY(
                        SELECT DISTINCT (tp.tpdf_sigla || ' (' || tp.tpdf_tipo || ')')
                        FROM rtc_reference.tipo_dfe_classificacao td
                        JOIN rtc_reference.tipo_dfe tp
                          ON tp.release_id = td.release_id AND tp.tpdf_id = td.tdcl_tpdf_id
                        WHERE td.release_id = ct.release_id
                          AND td.tdcl_cltr_id = ct.cltr_id
                          AND td.tdcl_inicio_vigencia <= %s
                          AND (td.tdcl_fim_vigencia IS NULL OR td.tdcl_fim_vigencia >= %s)
                        ORDER BY 1
                    ) AS dfes
                FROM rtc_reference.classificacao_tributaria ct
                LEFT JOIN rtc_reference.tomador_especifico tm
                  ON tm.release_id = ct.release_id AND tm.tmes_id = ct.cltr_tmes_id
                LEFT JOIN rtc_reference.tratamento_classificacao tc
                  ON tc.release_id = ct.release_id AND tc.trcl_cltr_id = ct.cltr_id
                 AND tc.trcl_inicio_vigencia <= %s
                 AND (tc.trcl_fim_vigencia IS NULL OR tc.trcl_fim_vigencia >= %s)
                LEFT JOIN rtc_reference.tratamento_tributario tr
                  ON tr.release_id = tc.release_id AND tr.trtr_id = tc.trcl_trtr_id
                LEFT JOIN rtc_reference.fundamentacao_classificacao fc
                  ON fc.release_id = ct.release_id AND fc.fdcl_cltr_id = ct.cltr_id
                 AND fc.fdcl_inicio_vigencia <= %s
                 AND (fc.fdcl_fim_vigencia IS NULL OR fc.fdcl_fim_vigencia >= %s)
                LEFT JOIN rtc_reference.fundamentacao_legal fl
                  ON fl.release_id = fc.release_id AND fl.fdlg_id = fc.fdcl_fdlg_id
                WHERE ct.release_id = %s
                  AND ct.cltr_inicio_vigencia <= %s
                  AND (ct.cltr_fim_vigencia IS NULL OR ct.cltr_fim_vigencia >= %s)
                  {nbs_filter}
                  AND NOT EXISTS (
                      SELECT 1
                      FROM rtc_reference.ncm_aplicavel na
                      WHERE na.release_id = ct.release_id
                        AND na.ncma_cltr_id = ct.cltr_id
                        AND na.ncma_inicio_vigencia <= %s
                        AND (na.ncma_fim_vigencia IS NULL OR na.ncma_fim_vigencia >= %s)
                  )
                ORDER BY ct.cltr_id
                """,
                (
                    ref_date, ref_date, ref_date, ref_date,
                    ref_date, ref_date,
                    ref_date, ref_date,
                    ref_date, ref_date,
                    self._release_id,
                    ref_date, ref_date,
                    ref_date, ref_date,
                ),
            )
            rows = cur.fetchall()
        traces.append(
            QueryTrace(
                query_name="find_classifications_without_ncm_link",
                tables=(
                    "rtc_reference.classificacao_tributaria",
                    "rtc_reference.ncm_aplicavel",
                    "rtc_reference.tributo_situacao_tributaria",
                    "rtc_reference.tributo",
                    "rtc_reference.tratamento_classificacao",
                    "rtc_reference.tratamento_tributario",
                    "rtc_reference.fundamentacao_classificacao",
                    "rtc_reference.fundamentacao_legal",
                    "rtc_reference.tipo_dfe_classificacao",
                ),
                row_count=len(rows),
            )
        )

        items: list[UnlinkedClassificationInfo] = []
        for (
            cid, ccd, desc, nom, anexo_num, ini, fim, tmes_nome,
            trtr_id, trtr_desc, fdlg_curto, tributos, dfes
        ) in rows:
            condicoes: list[str] = []
            if nom:
                condicoes.append(f"nomenclatura={nom}")
            if anexo_num is not None:
                condicoes.append(f"anexo_referenciado={anexo_num}")
            if tmes_nome:
                condicoes.append(f"tomador_especifico={tmes_nome}")
            if trtr_desc:
                condicoes.append(f"tratamento={trtr_desc}")
            if dfes:
                condicoes.append(f"dfes_compativeis={', '.join(dfes)}")

            limitacoes: list[str] = [
                "Sem vínculo específico em NCM_APLICAVEL: listagem estritamente informativa; não atribuída automaticamente.",
                "Aplicação depende de verificação das condições legais, subjetivas e operacionais da LC 214/2025.",
            ]
            if trtr_id == FICTITIOUS_TREATMENT_ID:
                limitacoes.append(
                    "REGISTRO FICTÍCIO (TRTR_ID=43): uso exclusivo de simulação; excluído de resultado tributário real."
                )
            if nom == "NBS":
                limitacoes.append("Exclusiva de serviços (nomenclatura NBS).")

            items.append(
                UnlinkedClassificationInfo(
                    cltr_id=int(cid),
                    cltr_cd=str(ccd),
                    tributos=tuple(str(t) for t in (tributos or [])),
                    descricao=str(desc),
                    fundamentacao_legal=str(fdlg_curto) if fdlg_curto is not None else None,
                    inicio_vigencia=ini,
                    fim_vigencia=fim,
                    outras_condicoes_identificadas=tuple(condicoes),
                    limitacoes_aplicacao=tuple(limitacoes),
                )
            )
        return (tuple(items), tuple(traces))

    def _hydrate_classifications(
        self,
        *,
        cltr_ids: list[int],
        ncm_8d: str | None,
        ref_date: date,
        incluir_nao_vigentes_tributo: bool = False,
    ) -> tuple[tuple[CandidateClassification, ...], list[QueryTrace]]:
        traces: list[QueryTrace] = []
        with self._conn.cursor() as cur:
            # 1. Metadados principais de classificacao_tributaria + CST + tratamento + fundamentacao + tomador
            cur.execute(
                """
                SELECT
                    ct.cltr_id,
                    ct.cltr_cd,
                    ct.cltr_descricao,
                    st.sitr_id,
                    st.sitr_cd,
                    st.sitr_descricao,
                    tr.trtr_id,
                    tr.trtr_descricao,
                    fl.fdlg_id,
                    fl.fdlg_texto_curto,
                    fl.fdlg_referencia_normativa,
                    tm.tmes_id,
                    tm.tmes_nome,
                    EXISTS (
                        SELECT 1
                        FROM rtc_reference.ncm_aplicavel na_any
                        WHERE na_any.release_id = ct.release_id
                          AND na_any.ncma_cltr_id = ct.cltr_id
                          AND na_any.ncma_inicio_vigencia <= %s
                          AND (na_any.ncma_fim_vigencia IS NULL OR na_any.ncma_fim_vigencia >= %s)
                    ) AS tem_regras_ncm
                FROM rtc_reference.classificacao_tributaria ct
                JOIN rtc_reference.situacao_tributaria st
                  ON st.release_id = ct.release_id AND st.sitr_id = ct.cltr_sitr_id
                LEFT JOIN rtc_reference.tomador_especifico tm
                  ON tm.release_id = ct.release_id AND tm.tmes_id = ct.cltr_tmes_id
                LEFT JOIN rtc_reference.tratamento_classificacao tc
                  ON tc.release_id = ct.release_id AND tc.trcl_cltr_id = ct.cltr_id
                 AND tc.trcl_inicio_vigencia <= %s
                 AND (tc.trcl_fim_vigencia IS NULL OR tc.trcl_fim_vigencia >= %s)
                LEFT JOIN rtc_reference.tratamento_tributario tr
                  ON tr.release_id = tc.release_id AND tr.trtr_id = tc.trcl_trtr_id
                LEFT JOIN rtc_reference.fundamentacao_classificacao fc
                  ON fc.release_id = ct.release_id AND fc.fdcl_cltr_id = ct.cltr_id
                 AND fc.fdcl_inicio_vigencia <= %s
                 AND (fc.fdcl_fim_vigencia IS NULL OR fc.fdcl_fim_vigencia >= %s)
                LEFT JOIN rtc_reference.fundamentacao_legal fl
                  ON fl.release_id = fc.release_id AND fl.fdlg_id = fc.fdcl_fdlg_id
                WHERE ct.release_id = %s
                  AND ct.cltr_id = ANY(%s)
                ORDER BY ct.cltr_id
                """,
                (
                    ref_date,
                    ref_date,
                    ref_date,
                    ref_date,
                    ref_date,
                    ref_date,
                    self._release_id,
                    cltr_ids,
                ),
            )
            base_rows = cur.fetchall()
            traces.append(
                QueryTrace(
                    query_name="hydrate_classificacao_metadata",
                    tables=(
                        "rtc_reference.classificacao_tributaria",
                        "rtc_reference.situacao_tributaria",
                        "rtc_reference.tomador_especifico",
                        "rtc_reference.tratamento_classificacao",
                        "rtc_reference.tratamento_tributario",
                        "rtc_reference.fundamentacao_classificacao",
                        "rtc_reference.fundamentacao_legal",
                    ),
                    row_count=len(base_rows),
                )
            )

            # 2. Tributos por cltr_id (via situacao_tributaria -> tributo_situacao_tributaria -> tributo)
            tributo_vig_filter = (
                ""
                if incluir_nao_vigentes_tributo
                else """
                  AND tst.trst_inicio_vigencia <= %s
                  AND (tst.trst_fim_vigencia IS NULL OR tst.trst_fim_vigencia >= %s)
                  AND tb.tbto_inicio_vigencia <= %s
                  AND (tb.tbto_fim_vigencia IS NULL OR tb.tbto_fim_vigencia >= %s)
                """
            )
            tb_params: tuple = (
                (self._release_id, cltr_ids)
                if incluir_nao_vigentes_tributo
                else (self._release_id, cltr_ids, ref_date, ref_date, ref_date, ref_date)
            )
            cur.execute(
                f"""
                SELECT DISTINCT ct.cltr_id, tb.tbto_id, tb.tbto_sigla
                FROM rtc_reference.classificacao_tributaria ct
                JOIN rtc_reference.tributo_situacao_tributaria tst
                  ON tst.release_id = ct.release_id AND tst.trst_sitr_id = ct.cltr_sitr_id
                JOIN rtc_reference.tributo tb
                  ON tb.release_id = tst.release_id AND tb.tbto_id = tst.trst_tbto_id
                WHERE ct.release_id = %s
                  AND ct.cltr_id = ANY(%s)
                  {tributo_vig_filter}
                ORDER BY ct.cltr_id, tb.tbto_id
                """,
                tb_params,
            )
            tributos_by_cltr: dict[int, list[str]] = defaultdict(list)
            tb_rows = cur.fetchall()
            for cid, _tid, sigla in tb_rows:
                tributos_by_cltr[int(cid)].append(str(sigla))
            traces.append(
                QueryTrace(
                    query_name="hydrate_tributos_por_classificacao",
                    tables=(
                        "rtc_reference.tributo_situacao_tributaria",
                        "rtc_reference.tributo",
                    ),
                    row_count=len(tb_rows),
                )
            )

            # 3. Percentuais de redução vigentes por (cltr_id, tributo)
            cur.execute(
                """
                SELECT pr.pere_cltr_id, tb.tbto_sigla, pr.pere_valor
                FROM rtc_reference.percentual_reducao pr
                JOIN rtc_reference.tributo tb
                  ON tb.release_id = pr.release_id AND tb.tbto_id = pr.pere_tbto_id
                WHERE pr.release_id = %s
                  AND pr.pere_cltr_id = ANY(%s)
                  AND pr.pere_inicio_vigencia <= %s
                  AND (pr.pere_fim_vigencia IS NULL OR pr.pere_fim_vigencia >= %s)
                ORDER BY pr.pere_cltr_id, tb.tbto_id
                """,
                (self._release_id, cltr_ids, ref_date, ref_date),
            )
            red_by_cltr: dict[int, dict[str, str]] = defaultdict(dict)
            red_rows = cur.fetchall()
            for cid, sigla, val in red_rows:
                red_by_cltr[int(cid)][str(sigla)] = str(Decimal(str(val)))
            traces.append(
                QueryTrace(
                    query_name="hydrate_percentual_reducao",
                    tables=("rtc_reference.percentual_reducao", "rtc_reference.tributo"),
                    row_count=len(red_rows),
                )
            )

            # 4. Tipos de DF-e compatíveis vigentes
            cur.execute(
                """
                SELECT td.tdcl_cltr_id, tp.tpdf_sigla, tp.tpdf_tipo
                FROM rtc_reference.tipo_dfe_classificacao td
                JOIN rtc_reference.tipo_dfe tp
                  ON tp.release_id = td.release_id AND tp.tpdf_id = td.tdcl_tpdf_id
                WHERE td.release_id = %s
                  AND td.tdcl_cltr_id = ANY(%s)
                  AND td.tdcl_inicio_vigencia <= %s
                  AND (td.tdcl_fim_vigencia IS NULL OR td.tdcl_fim_vigencia >= %s)
                ORDER BY td.tdcl_cltr_id, tp.tpdf_id
                """,
                (self._release_id, cltr_ids, ref_date, ref_date),
            )
            dfes_by_cltr: dict[int, list[str]] = defaultdict(list)
            dfe_rows = cur.fetchall()
            for cid, sigla, tipo_num in dfe_rows:
                dfes_by_cltr[int(cid)].append(f"{sigla} ({tipo_num})")
            traces.append(
                QueryTrace(
                    query_name="hydrate_tipo_dfe_classificacao",
                    tables=("rtc_reference.tipo_dfe_classificacao", "rtc_reference.tipo_dfe"),
                    row_count=len(dfe_rows),
                )
            )

            # 5. Vínculos NCM_APLICAVEL cobrindo ncm_8d + ANEXO + EXCECAO_NCM_APLICAVEL
            links_by_cltr: dict[int, list[NcmLinkEvidence]] = defaultdict(list)
            if ncm_8d and len(ncm_8d) == 8 and ncm_8d.isdigit():
                cur.execute(
                    """
                    SELECT
                        na.ncma_cltr_id,
                        na.ncma_id,
                        na.ncma_ncm_cd,
                        na.ncma_inicio_vigencia,
                        na.ncma_fim_vigencia,
                        an.anxo_id,
                        an.anxo_numero,
                        an.anxo_numero_item,
                        an.anxo_texto_item
                    FROM rtc_reference.ncm_aplicavel na
                    JOIN rtc_reference.anexo an
                      ON an.release_id = na.release_id AND an.anxo_id = na.ncma_anxo_id
                    WHERE na.release_id = %s
                      AND na.ncma_cltr_id = ANY(%s)
                      AND na.ncma_ncm_cd = LEFT(%s, LENGTH(na.ncma_ncm_cd))
                      AND na.ncma_inicio_vigencia <= %s
                      AND (na.ncma_fim_vigencia IS NULL OR na.ncma_fim_vigencia >= %s)
                    ORDER BY na.ncma_cltr_id, na.ncma_id
                    """,
                    (self._release_id, cltr_ids, ncm_8d, ref_date, ref_date),
                )
                na_rows = cur.fetchall()
                traces.append(
                    QueryTrace(
                        query_name="hydrate_ncm_aplicavel_e_anexo",
                        tables=("rtc_reference.ncm_aplicavel", "rtc_reference.anexo"),
                        row_count=len(na_rows),
                    )
                )

                ncma_ids = [int(r[1]) for r in na_rows]
                excs_by_ncma: dict[int, list[ExceptionEvidence]] = defaultdict(list)
                if ncma_ids:
                    cur.execute(
                        """
                        SELECT
                            encm_id,
                            encm_ncma_id,
                            encm_ncm_cd,
                            encm_inicio_vigencia,
                            encm_fim_vigencia
                        FROM rtc_reference.excecao_ncm_aplicavel
                        WHERE release_id = %s
                          AND encm_ncma_id = ANY(%s)
                          AND encm_inicio_vigencia <= %s
                          AND (encm_fim_vigencia IS NULL OR encm_fim_vigencia >= %s)
                        ORDER BY encm_ncma_id, encm_id
                        """,
                        (self._release_id, ncma_ids, ref_date, ref_date),
                    )
                    exc_rows = cur.fetchall()
                    traces.append(
                        QueryTrace(
                            query_name="hydrate_excecao_ncm_aplicavel",
                            tables=("rtc_reference.excecao_ncm_aplicavel",),
                            row_count=len(exc_rows),
                        )
                    )
                    for eid, nid, ecd, eini, efim in exc_rows:
                        excs_by_ncma[int(nid)].append(
                            ExceptionEvidence(
                                encm_id=int(eid),
                                encm_ncma_id=int(nid),
                                encm_ncm_cd=str(ecd),
                                inicio_vigencia=eini,
                                fim_vigencia=efim,
                                cobre_ncm_consultado=matches_prefix(ncm_8d, str(ecd)),
                            )
                        )

                for (
                    cid,
                    nid,
                    prefix,
                    nini,
                    nfim,
                    aid,
                    anum,
                    aitem,
                    atexto,
                ) in na_rows:
                    links_by_cltr[int(cid)].append(
                        NcmLinkEvidence(
                            ncma_id=int(nid),
                            ncma_ncm_cd=str(prefix),
                            inicio_vigencia=nini,
                            fim_vigencia=nfim,
                            anexo=AnnexEvidence(
                                anxo_id=int(aid),
                                anxo_numero=str(anum),
                                anxo_numero_item=str(aitem),
                                anxo_texto_item=str(atexto),
                            ),
                            excecoes_vigentes=tuple(excs_by_ncma.get(int(nid), [])),
                        )
                    )

        results: list[CandidateClassification] = []
        for row in base_rows:
            cid = int(row[0])
            links = tuple(links_by_cltr.get(cid, []))
            tem_regras_ncm = bool(row[13])

            critica = evaluate_classification_exceptions(
                ncm_8d=ncm_8d,
                tem_regras_ncm_na_classificacao=tem_regras_ncm,
                links_covering_ncm=links,
            )

            unique_anexos: dict[int, AnnexEvidence] = {}
            all_excs: list[ExceptionEvidence] = []
            for lk in links:
                unique_anexos[lk.anexo.anxo_id] = lk.anexo
                all_excs.extend(lk.excecoes_vigentes)

            trtr_id = int(row[6]) if row[6] is not None else None
            results.append(
                CandidateClassification(
                    cltr_id=cid,
                    cltr_cd=str(row[1]),
                    cltr_descricao=str(row[2]),
                    sitr_id=int(row[3]),
                    cst=str(row[4]),
                    cst_descricao=str(row[5]),
                    tributos=tuple(tributos_by_cltr.get(cid, [])),
                    trtr_id=trtr_id,
                    tratamento_descricao=str(row[7]) if row[7] is not None else None,
                    eh_simulacao_trtr_43=(trtr_id == FICTITIOUS_TREATMENT_ID),
                    fdlg_id=int(row[8]) if row[8] is not None else None,
                    fdlg_texto_curto=str(row[9]) if row[9] is not None else None,
                    fdlg_referencia_normativa=str(row[10]) if row[10] is not None else None,
                    tmes_id=int(row[11]) if row[11] is not None else None,
                    tomador_especifico=str(row[12]) if row[12] is not None else None,
                    possui_restricao_ncm_aplicavel=tem_regras_ncm,
                    vinculos_ncm=links,
                    anexos=tuple(unique_anexos.values()),
                    excecoes=tuple(all_excs),
                    percentuais_reducao=dict(red_by_cltr.get(cid, {})),
                    dfes_compativeis=tuple(dfes_by_cltr.get(cid, [])),
                    critica_tecnica=critica,
                )
            )

        return (tuple(results), traces)
