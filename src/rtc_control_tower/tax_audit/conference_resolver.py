"""Resolvedor determinístico de conferência tributária (IBS/CBS) e inconsistências de arquivo.

Consolida, a partir da base oficial Receita Federal 1.7.3 (rtc_reference) e das avaliações
do motor determinístico, os campos executivos do relatório de 7 abas:
- cClassTrib no arquivo, CST IBS/CBS, cClassTrib conferido, % redução, Enquadramento, Anexo/item
- Resultado (Confere / Preenchido / Alterado), Status (OK / Revisar), Impacto Tributário e Observação
- Inconsistências do arquivo (EAN repetido, NCM inválido/ausente, linhas rejeitadas)
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from decimal import Decimal

import psycopg

from rtc_control_tower.engine.engine_result import (
    CandidateClassification,
    EngineAnalysisResult,
    ResultadoEnquadramento,
    ValidacaoTecnicaReceita,
)
from rtc_control_tower.ingestion.models import ParsedProductRow
from rtc_control_tower.tax_audit.models import (
    AuditedProductRecord,
    ConferenceSummary,
    FileInconsistency,
)


@dataclass(frozen=True)
class OfficialClassificationMeta:
    """Metadados oficiais de uma classificação IBS/CBS carregados de rtc_reference."""

    cltr_id: int
    cltr_cd: str
    cst: str
    descricao: str
    percentual_reducao: int  # 0, 60, 100, etc.
    fundamentacao_curta: str


def load_official_ibs_cbs_catalog(
    conn: psycopg.Connection,
    release_id: int,
) -> dict[str, OfficialClassificationMeta]:
    """Carrega catálogo de classificações IBS/CBS (por cltr_cd) da release oficial em rtc_reference."""
    catalog: dict[str, OfficialClassificationMeta] = {}
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT DISTINCT ON (ct.cltr_cd)
                ct.cltr_id,
                ct.cltr_cd,
                st.sitr_cd,
                ct.cltr_descricao,
                COALESCE(pr.pere_valor, 0) AS pere_valor,
                COALESCE(fl.fdlg_texto_curto, 'LC 214/2025') AS fdlg_texto_curto
            FROM rtc_reference.classificacao_tributaria ct
            JOIN rtc_reference.situacao_tributaria st
              ON st.sitr_id = ct.cltr_sitr_id AND st.release_id = ct.release_id
            LEFT JOIN rtc_reference.percentual_reducao pr
              ON pr.pere_cltr_id = ct.cltr_id AND pr.release_id = ct.release_id
            LEFT JOIN rtc_reference.tributo t
              ON t.tbto_id = pr.pere_tbto_id AND t.release_id = ct.release_id
            LEFT JOIN rtc_reference.fundamentacao_classificacao fc
              ON fc.fdcl_cltr_id = ct.cltr_id AND fc.release_id = ct.release_id
            LEFT JOIN rtc_reference.fundamentacao_legal fl
              ON fl.fdlg_id = fc.fdcl_fdlg_id AND fl.release_id = ct.release_id
            WHERE ct.release_id = %s
              AND (t.tbto_sigla IS NULL OR t.tbto_sigla IN ('CBS', 'IBS'))
            ORDER BY ct.cltr_cd,
                     CASE WHEN t.tbto_sigla = 'CBS' THEN 0 ELSE 1 END,
                     ct.cltr_id
            """,
            (release_id,),
        )
        for cltr_id, cltr_cd, sitr_cd, desc, pere_val, fdlg in cur.fetchall():
            pct = int(round(float(Decimal(str(pere_val)))))
            catalog[str(cltr_cd).strip()] = OfficialClassificationMeta(
                cltr_id=int(cltr_id),
                cltr_cd=str(cltr_cd).strip(),
                cst=str(sitr_cd).strip(),
                descricao=str(desc or "").strip(),
                percentual_reducao=pct,
                fundamentacao_curta=str(fdlg or "LC 214/2025").strip(),
            )
    return catalog


def _format_enquadramento(
    cltr_cd: str,
    meta: OfficialClassificationMeta | None,
    cand: CandidateClassification | None,
) -> tuple[str, str]:
    """Monta descrição legível do enquadramento e código Anexo/item (ex.: I-19, XV-2, VII-7)."""
    if cltr_cd == "000001":
        return "Tributação integral", ""

    anexo_item = ""
    anexo_num = ""
    if cand is not None and cand.anexos:
        first_anx = cand.anexos[0]
        anexo_num = first_anx.anxo_numero.strip()
        item_num = first_anx.anxo_numero_item.strip()
        anexo_item = f"{anexo_num}-{item_num}" if anexo_num and item_num else anexo_num

    art = (
        (cand.fdlg_texto_curto if cand and cand.fdlg_texto_curto else None)
        or (meta.fundamentacao_curta if meta else "LC 214/2025")
    )
    desc = (
        (cand.cltr_descricao if cand and cand.cltr_descricao else None)
        or (meta.descricao if meta else f"Classificação {cltr_cd}")
    )

    # Resumo limpo preservando referência oficial de Anexo e Artigo
    short_desc = desc.split(";")[0].strip()
    if len(short_desc) > 58:
        short_desc = short_desc[:55].rstrip() + "..."

    if anexo_num and anexo_num not in short_desc:
        enq = f"{short_desc} – Anexo {anexo_num} ({art})"
    elif art and art not in short_desc:
        enq = f"{short_desc} ({art})"
    else:
        enq = short_desc
    return enq, anexo_item


def _compute_impacto_tributario(
    cclass_arquivo: str,
    cclass_conferido: str,
    pct_conferido: int,
    catalog: dict[str, OfficialClassificationMeta],
    status: str,
) -> str:
    """Classifica o impacto tributário em linguagem de negócio (Oportunidade × Risco Fiscal)."""
    if not cclass_arquivo:
        if pct_conferido > 0:
            return f"Benefício Identificado ({pct_conferido}% redução)"
        return "Preenchimento Integral (0%)"

    if cclass_arquivo == cclass_conferido:
        return "Revisão Recomendada" if status == "Revisar" else "Sem alteração"

    meta_arq = catalog.get(cclass_arquivo)
    if meta_arq is None:
        return f"Correção de Código Inválido → {cclass_conferido} ({pct_conferido}%)"

    pct_arq = meta_arq.percentual_reducao
    if pct_conferido > pct_arq:
        if pct_arq == 0:
            return f"Oportunidade de Redução (0% → {pct_conferido}%)"
        return f"Ampliação de Benefício ({pct_arq}% → {pct_conferido}%)"
    if pct_conferido < pct_arq:
        return f"Risco Fiscal — Benefício Indevido ({pct_arq}% → {pct_conferido}%)"
    return f"Reclassificação ({cclass_arquivo} → {cclass_conferido})"


def _pick_ibs_cbs_candidate(
    row: ParsedProductRow,
    eng: EngineAnalysisResult,
    catalog: dict[str, OfficialClassificationMeta],
) -> tuple[CandidateClassification | None, list[CandidateClassification], bool]:
    """Seleciona candidato IBS/CBS elegível a partir da crítica oficial e avaliação de condições.

    Retorna: (candidato_principal, candidatos_elegiveis, exige_revisao_multipla)
    """
    eval_by_cltr = {
        e.cltr_id: e for e in eng.avaliacoes_condicoes_por_classificacao
    }

    fin = row.finalidade_normalizada or "NAO_INFORMADO"

    # Mantém apenas candidatos IBS/CBS aceitos na crítica oficial e NÃO marcados como DIVERGENTE
    eligible: list[CandidateClassification] = []
    for c in eng.classificacoes_candidatas:
        if not any(t in ("IBS", "CBS") for t in c.tributos):
            continue
        if c.critica_tecnica.status != ValidacaoTecnicaReceita.ACEITA:
            continue
        ev = eval_by_cltr.get(c.cltr_id)
        if ev is not None and ev.resultado_classificacao == ResultadoEnquadramento.DIVERGENTE:
            continue
        # Regra legal art. 138 (Anexo IX — Insumos Agropecuários): 200038 e 515001 não se aplicam a ALIMENTACAO_HUMANA
        if c.cltr_cd in ("200038", "515001") and fin == "ALIMENTACAO_HUMANA":
            continue
        eligible.append(c)

    if not eligible:
        return None, [], False

    # Ordena conforme precedência legal do art. 7º-A da LC 214/2025:
    # maior % de redução primeiro (100% antes de 60%), depois não-diferimento (CST 200) antes de diferimento (515)
    def _precedence_key(c: CandidateClassification) -> tuple[int, int, str]:
        meta = catalog.get(c.cltr_cd)
        pct = meta.percentual_reducao if meta else 0
        is_deferral = 1 if c.cst == "515" else 0
        return (-pct, is_deferral, c.cltr_cd)

    eligible.sort(key=_precedence_key)
    primary = eligible[0]

    # Se há mais de um candidato não-diferimento com CST 200 (ex.: 200014 e 200034),
    # ou se o único candidato é diferimento/agropecuário para produto com finalidade animal sem destinação confirmada
    non_deferral = [c for c in eligible if c.cst != "515"]
    ambiguous = len(non_deferral) > 1
    return primary, eligible, ambiguous


def resolve_product_conference(
    row: ParsedProductRow,
    eng: EngineAnalysisResult,
    catalog: dict[str, OfficialClassificationMeta],
) -> ConferenceSummary:
    """Resolve os campos executivos da aba Conferência, Alterados e Revisar para um produto."""
    cclass_arq = ((row.group_b_payload or {}).get("CCLASS_TRIB_ATUAL") or "").strip()
    fin = row.finalidade_normalizada or "NAO_INFORMADO"

    # 1. NCM ausente ou inválido na base oficial 1.7.3
    if not row.ncm_normalizado or eng.ncm_vigente_na_data is False:
        enq, anx = _format_enquadramento("000001", catalog.get("000001"), None)
        problema_ncm = (
            f"NCM inválido ({row.ncm_original}) — corrigir o NCM no cadastro."
            if row.ncm_original
            else "NCM ausente — informar NCM de 8 dígitos vigente no cadastro."
        )
        resultado = (
            "Preenchido (estava em branco)"
            if not cclass_arq
            else (
                "Confere"
                if cclass_arq == "000001"
                else f"Alterado (arquivo: {cclass_arq})"
            )
        )
        return ConferenceSummary(
            cclasstrib_arquivo=cclass_arq,
            cst_ibs_cbs="000",
            cclasstrib_conferido="000001",
            percentual_reducao=0,
            enquadramento=enq,
            anexo_item=anx,
            resultado=resultado,
            status="Revisar",
            cor_destaque="amarelo",
            impacto_tributario="Revisão Necessária (NCM inválido)",
            observacao=problema_ncm,
            o_que_conferir=problema_ncm,
        )

    primary, eligible, ambiguous = _pick_ibs_cbs_candidate(row, eng, catalog)

    # 2a. Classificação específica sem vínculo NCM (ex.: 200013 Absorventes, art. 147, 100%)
    # Quando informada no arquivo e vigente na RFB 1.7.3, tem precedência legal (100% > 60%) sobre 200035 (fraldas)
    unlinked_codes = {u.cltr_cd for u in eng.classificacoes_sem_vinculo_ncm_aplicavel}
    if cclass_arq == "200013" and "200013" in unlinked_codes and "200013" in catalog:
        meta = catalog["200013"]
        enq, anx = _format_enquadramento("200013", meta, None)
        return ConferenceSummary(
            cclasstrib_arquivo=cclass_arq,
            cst_ibs_cbs=meta.cst,
            cclasstrib_conferido="200013",
            percentual_reducao=meta.percentual_reducao,
            enquadramento=enq,
            anexo_item=anx,
            resultado="Confere",
            status="OK",
            cor_destaque="nenhuma",
            impacto_tributario="Sem alteração",
            observacao=f"Confere — {enq} (alíquota zero própria, art. 147 da LC 214/2025).",
            o_que_conferir="",
        )

    # 2b. Anexo IX (200038/515001) com FINALIDADE_PRODUTO = OUTRA (ex.: inseticida doméstico):
    # não atribuir benefício agropecuário automaticamente a produto de uso doméstico/outro
    if fin == "OUTRA" and primary is not None and all(c.cltr_cd in ("200038", "515001") for c in eligible):
        enq, anx = _format_enquadramento("000001", catalog.get("000001"), None)
        obs = (
            "NCM possui benefício apenas para insumos agropecuários (Anexo IX — 200038/515001). "
            "Para uso doméstico/outra finalidade, aplica-se tributação integral (000001)."
        )
        resultado = (
            "Preenchido (estava em branco)"
            if not cclass_arq
            else (
                "Confere"
                if cclass_arq == "000001"
                else f"Alterado (arquivo: {cclass_arq})"
            )
        )
        return ConferenceSummary(
            cclasstrib_arquivo=cclass_arq,
            cst_ibs_cbs="000",
            cclasstrib_conferido="000001",
            percentual_reducao=0,
            enquadramento=enq,
            anexo_item=anx,
            resultado=resultado,
            status="OK" if cclass_arq == "000001" else "Revisar",
            cor_destaque="nenhuma" if cclass_arq == "000001" else ("verde" if not cclass_arq else "salmao"),
            impacto_tributario=_compute_impacto_tributario(cclass_arq, "000001", 0, catalog, "OK" if cclass_arq == "000001" else "Revisar"),
            observacao=obs,
            o_que_conferir="" if cclass_arq == "000001" else obs,
        )

    # 2. Caso especial obrigatório: ALIMENTACAO_ANIMAL em NCM com benefícios agropecuários (ex.: Arroz Pet 10063021)
    # Anexo IX item 19 exclui animais domésticos (pet) — exige confirmação de destinação animal
    if fin == "ALIMENTACAO_ANIMAL" and any(c.cltr_cd in ("200038", "515001") for c in eligible):
        enq, anx = _format_enquadramento("000001", catalog.get("000001"), None)
        resultado = (
            "Preenchido (estava em branco)"
            if not cclass_arq
            else (
                "Confere"
                if cclass_arq == "000001"
                else f"Alterado (arquivo: {cclass_arq})"
            )
        )
        obs = (
            "Produto de alimentação animal: Anexo I é exclusivo para alimentação humana e "
            "Anexo IX (item 19) exclui animais domésticos (pet). Se destinado a pets, tributação integral (000001); "
            "se insumo direto à produção agropecuária, avaliar 200038/515001."
        )
        return ConferenceSummary(
            cclasstrib_arquivo=cclass_arq,
            cst_ibs_cbs="000",
            cclasstrib_conferido="000001",
            percentual_reducao=0,
            enquadramento=enq,
            anexo_item=anx,
            resultado=resultado,
            status="Revisar",
            cor_destaque="amarelo",
            impacto_tributario=_compute_impacto_tributario(cclass_arq, "000001", 0, catalog, "Revisar"),
            observacao=obs,
            o_que_conferir=obs,
        )

    # 3. Produto com candidato específico aceito na base oficial RFB 1.7.3
    if primary is not None:
        conferido = primary.cltr_cd
        meta = catalog.get(conferido)
        pct = meta.percentual_reducao if meta else 0
        cst = primary.cst
        enq, anx = _format_enquadramento(conferido, meta, primary)

        if not cclass_arq:
            resultado = "Preenchido (estava em branco)"
            cor = "verde"
        elif cclass_arq == conferido:
            resultado = "Confere"
            cor = "nenhuma"
        else:
            resultado = f"Alterado (arquivo: {cclass_arq})"
            cor = "salmao"

        # Se há finalidade não informada ou exceção/ambiguidade entre anexos, marca Revisar
        needs_review = False
        obs_parts: list[str] = []
        if fin == "NAO_INFORMADO":
            needs_review = True
            obs_parts.append("Finalidade não informada; confirmar destinação do produto.")
        excecoes_list = [
            ex for v in primary.vinculos_ncm for ex in v.excecoes_vigentes
        ]
        if excecoes_list:
            needs_review = True
            obs_parts.append(
                f"NCM possui exceção vigente na base RFB 1.7.3 ({len(excecoes_list)} registro(s)); "
                "confirmar descrição/composição no rótulo."
            )
        if ambiguous:
            outros = ", ".join(c.cltr_cd for c in eligible if c.cltr_cd != conferido)
            obs_parts.append(
                f"Múltiplos candidatos no NCM ({conferido}; também: {outros}). "
                f"Priorizado {conferido} ({pct}% redução) conforme precedência do art. 7º-A da LC 214/2025."
            )

        status = "Revisar" if needs_review else "OK"
        if needs_review and cor == "nenhuma":
            cor = "amarelo"

        if not obs_parts:
            if resultado == "Confere":
                obs_parts.append(f"Confere com a base oficial RFB 1.7.3 ({enq}).")
            elif resultado.startswith("Alterado"):
                obs_parts.append(
                    f"Alterado de {cclass_arq} para {conferido} conforme base oficial RFB 1.7.3 ({enq})."
                )
            else:
                obs_parts.append(f"Classificado automaticamente pela base RFB 1.7.3 ({enq}).")

        obs_txt = " ".join(obs_parts)
        return ConferenceSummary(
            cclasstrib_arquivo=cclass_arq,
            cst_ibs_cbs=cst,
            cclasstrib_conferido=conferido,
            percentual_reducao=pct,
            enquadramento=enq,
            anexo_item=anx,
            resultado=resultado,
            status=status,
            cor_destaque=cor,
            impacto_tributario=_compute_impacto_tributario(cclass_arq, conferido, pct, catalog, status),
            observacao=obs_txt,
            o_que_conferir=obs_txt if status == "Revisar" else "",
        )

    # 4. Nenhum candidato aceito em NCM_APLICAVEL
    # 4a. Se o cliente informou um código vigente SEM vínculo NCM específico (ex.: 200013 Absorventes, art. 147)
    unlinked_codes = {u.cltr_cd for u in eng.classificacoes_sem_vinculo_ncm_aplicavel}
    if cclass_arq and cclass_arq != "000001" and cclass_arq in unlinked_codes and cclass_arq in catalog:
        meta = catalog[cclass_arq]
        enq, anx = _format_enquadramento(cclass_arq, meta, None)
        other_ncm_cands = [c.cltr_cd for c in eng.classificacoes_candidatas]
        obs = (
            f"Classificação {cclass_arq} vigente na RFB 1.7.3 sem vínculo específico em NCM_APLICAVEL ({enq})."
        )
        if other_ncm_cands:
            obs += f" Confirmar descrição (NCM também possui vínculo com {', '.join(other_ncm_cands)})."
        return ConferenceSummary(
            cclasstrib_arquivo=cclass_arq,
            cst_ibs_cbs=meta.cst,
            cclasstrib_conferido=cclass_arq,
            percentual_reducao=meta.percentual_reducao,
            enquadramento=enq,
            anexo_item=anx,
            resultado="Confere",
            status="OK",
            cor_destaque="nenhuma",
            impacto_tributario="Sem alteração",
            observacao=obs,
            o_que_conferir="",
        )

    # 4b. Sem benefício específico para este NCM na base 1.7.3 -> Tributação integral (000001)
    meta_int = catalog.get("000001")
    enq, anx = _format_enquadramento("000001", meta_int, None)
    if not cclass_arq:
        resultado = "Preenchido (estava em branco)"
        cor = "verde"
        status = "OK"
        obs = "Sem benefício específico por NCM na base oficial RFB 1.7.3 — Tributação integral (000001)."
    elif cclass_arq == "000001":
        resultado = "Confere"
        cor = "nenhuma"
        status = "OK"
        obs = "Confere — Tributação integral (sem benefício específico por NCM na RFB 1.7.3)."
    else:
        resultado = f"Alterado (arquivo: {cclass_arq})"
        cor = "salmao"
        status = "Revisar"
        obs = (
            f"Alterado de {cclass_arq} para 000001: o NCM {row.ncm_normalizado} não possui benefício "
            f"aceito para {cclass_arq} na base oficial RFB 1.7.3. Conferir se o NCM está correto ou se o produto "
            "não se enquadra no anexo."
        )

    return ConferenceSummary(
        cclasstrib_arquivo=cclass_arq,
        cst_ibs_cbs="000",
        cclasstrib_conferido="000001",
        percentual_reducao=0,
        enquadramento=enq,
        anexo_item=anx,
        resultado=resultado,
        status=status,
        cor_destaque=cor,
        impacto_tributario=_compute_impacto_tributario(cclass_arq, "000001", 0, catalog, status),
        observacao=obs,
        o_que_conferir=obs if status == "Revisar" else "",
    )


def detect_file_inconsistencies(
    items: tuple[AuditedProductRecord, ...] | list[AuditedProductRecord],
    rejected_rows: tuple[ParsedProductRow, ...] | list[ParsedProductRow],
) -> tuple[FileInconsistency, ...]:
    """Detecta inconsistências estruturais do arquivo: EAN repetido, NCM inválido/ausente e linhas rejeitadas."""
    inconsistencies: list[FileInconsistency] = []

    # 1. EAN repetido em 2 ou mais produtos
    ean_counts = Counter(
        it.row.gtin_ean_original.strip()
        for it in items
        if it.row.gtin_ean_original and it.row.gtin_ean_original.strip()
    )
    for it in items:
        r = it.row
        gb = r.group_b_payload or {}
        cst_arq = (gb.get("CST_IBS_CBS_ATUAL") or "").strip()
        cclass_arq = (gb.get("CCLASS_TRIB_ATUAL") or "").strip()

        ean = (r.gtin_ean_original or "").strip()
        if ean and ean_counts[ean] > 1:
            inconsistencies.append(
                FileInconsistency(
                    cod_produto=r.cod_produto_original,
                    nome=r.descricao_original,
                    ncm=r.ncm_original or "",
                    cst_arquivo=cst_arq,
                    cclasstrib_arquivo=cclass_arq,
                    problema=f"EAN {ean} repetido em {ean_counts[ean]} produtos",
                )
            )

        # 2. NCM ausente ou inválido na base RFB 1.7.3
        if not r.ncm_normalizado:
            inconsistencies.append(
                FileInconsistency(
                    cod_produto=r.cod_produto_original,
                    nome=r.descricao_original,
                    ncm=r.ncm_original or "",
                    cst_arquivo=cst_arq,
                    cclasstrib_arquivo=cclass_arq,
                    problema=(
                        f"NCM com formato inválido ({r.ncm_original})"
                        if r.ncm_original
                        else "NCM ausente no cadastro"
                    ),
                )
            )
        elif it.engine_result.ncm_vigente_na_data is False:
            inconsistencies.append(
                FileInconsistency(
                    cod_produto=r.cod_produto_original,
                    nome=r.descricao_original,
                    ncm=r.ncm_original or "",
                    cst_arquivo=cst_arq,
                    cclasstrib_arquivo=cclass_arq,
                    problema=f"NCM inválido ou inexistente na tabela oficial RFB 1.7.3 ({r.ncm_original})",
                )
            )

    # 3. Linhas rejeitadas na importação (ex.: código duplicado ou sem descrição)
    for r in rejected_rows:
        gb = r.group_b_payload or {}
        reasons = "; ".join(i.message for i in r.issues) or "Linha rejeitada na validação de entrada"
        inconsistencies.append(
            FileInconsistency(
                cod_produto=r.cod_produto_original or f"LINHA_{r.row_number}",
                nome=r.descricao_original or "",
                ncm=r.ncm_original or "",
                cst_arquivo=(gb.get("CST_IBS_CBS_ATUAL") or "").strip(),
                cclasstrib_arquivo=(gb.get("CCLASS_TRIB_ATUAL") or "").strip(),
                problema=reasons,
            )
        )

    return tuple(inconsistencies)
