# Modelagem PostgreSQL — Schema `rtc_reference` (Etapa 3)

**Fonte oficial:** `calculadora-pro.db` (release `1.7.3`, commit `354241487cc78173aa4836084b4a29c4da29d353`, SHA-256 `2106EFF0E4FBAAC61BEE183A1F3A00914FE07BAACC2D361F091F8C794439CD52`)  
**Escopo:** 22 tabelas oficiais (`25.062` registros) + 2 tabelas de controle de versão (`reference_releases`, `reference_sync_logs`) = **24 tabelas**.  
**Script DDL correspondente:** [001_create_rtc_reference.sql](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/database/migrations/001_create_rtc_reference.sql) *(não executado remotamente)*.

---

## 1. Regras de mapeamento SQLite → PostgreSQL

1. **Fechamento referencial confirmado:** inspeção programática no `calculadora-pro.db` confirmou **0 FKs externas** fora do conjunto das 22 tabelas selecionadas.
2. **Identificadores preservados:** todas as chaves primárias originais (`CLTR_ID`, `SITR_ID`, `NCMA_ID`, `ENCM_ID`, `TBTO_ID`, `NCM_CD`, `UF_CD`, `MUNI_CD` etc.) são preservadas integralmente. **`CLTR_CD` NÃO é `UNIQUE`** (códigos do Imposto Seletivo colidem com códigos de IBS/CBS).
3. **Precisão decimal (`REAL` → `NUMERIC`):** colunas `PERE_VALOR`, `ALRE_VALOR` e `AADV_VALOR` são mapeadas para `NUMERIC(10, 4)` (e convertidas em Python via `Decimal(str(valor))`, eliminando ruído de ponto flutuante como `0.36500000953674316`).
4. **Datas e vigências (`TEXT` → `DATE` / `TIMESTAMPTZ`):**
   - Colunas `*_INICIO_VIGENCIA`, `*_FIM_VIGENCIA` e `CLTR_DATA_ATUALIZACAO` são mapeadas para `DATE` (com normalização no ETL para valores `YYYY-MM-DDTHH:MM:SS` observados em `MUNICIPIO`).
   - `VERSAO_BASE_DADO.VRBD_DATA` (que mistura `YYYY-MM-DD` e `YYYY-MM-DD HH:MM:SS`) é mapeada para `TIMESTAMPTZ` preservando a string original em `vrbd_data_raw TEXT` para rastreabilidade integral.
   - Semântica de vigência: intervalo fechado (`data_ref >= inicio AND (fim IS NULL OR data_ref <= fim)`), com `CHECK (fim IS NULL OR fim >= inicio)`.
5. **Preservação de `NULL`:** valores `NULL` originais (incluindo `AADV_VALOR IS NULL` para Imposto Seletivo `TBTO_ID = 1` após `afterMigrate.sql`) são preservados sem substituição por zero.
6. **Nomenclatura:** nomes de tabelas e colunas em `snake_case` minúsculo no PostgreSQL com mapeamento 1:1 documentado para as colunas originais em `UPPER_CASE` do SQLite. Nenhuma coluna ou registro oficial é descartado.

---

## 2. Diagrama Entidade-Relacionamento (`rtc_reference`)

```mermaid
erDiagram
    reference_releases ||--o{ reference_sync_logs : "registra"

    tributo ||--o{ tributo_situacao_tributaria : "possui"
    situacao_tributaria ||--o{ tributo_situacao_tributaria : "vincula"
    situacao_tributaria ||--o{ classificacao_tributaria : "classifica"
    tomador_especifico ||--o{ classificacao_tributaria : "restringe"

    classificacao_tributaria ||--o{ ncm_aplicavel : "habilita"
    anexo ||--o{ ncm_aplicavel : "referencia"
    ncm_aplicavel ||--o{ excecao_ncm_aplicavel : "exclui"
    ncm ||..o{ ncm_aplicavel : "prefixo 2-8 digitos (sem FK)"

    classificacao_tributaria ||--o{ fundamentacao_classificacao : "vincula"
    fundamentacao_legal ||--o{ fundamentacao_classificacao : "fundamenta"

    classificacao_tributaria ||--o{ tratamento_classificacao : "vincula"
    tratamento_tributario ||--o{ tratamento_classificacao : "rege"

    classificacao_tributaria ||--o{ percentual_reducao : "reduz"
    tributo ||--o{ percentual_reducao : "tributo"

    grupo_dfe ||--o{ tipo_dfe : "agrupa"
    tipo_dfe ||--o{ tipo_dfe_classificacao : "habilita"
    classificacao_tributaria ||--o{ tipo_dfe_classificacao : "usa"

    tributo ||--o{ aliquota_referencia : "referencia"
    tributo ||--o{ aliquota_ad_valorem : "ad valorem"
    classificacao_tributaria ||--o{ aliquota_ad_valorem : "opcional"

    uf ||--o{ municipio : "contem"
```

---

## 3. Tabelas de controle de versão (`rtc_reference`)

### 3.1 `rtc_reference.reference_releases`
Registra cada versão oficial carregada a partir da Receita Federal.
- **PK:** `release_id UUID` (ou `BIGINT GENERATED ALWAYS AS IDENTITY`)
- **Colunas:** `release_id`, `source_repo TEXT NOT NULL`, `source_tag TEXT NOT NULL`, `source_commit_sha CHAR(40) NOT NULL`, `b0001_sha256 CHAR(64) NOT NULL`, `sqlite_sha256 CHAR(64) NOT NULL UNIQUE`, `sqlite_size_bytes BIGINT NOT NULL`, `flyway_max_version TEXT NOT NULL`, `total_tables INTEGER NOT NULL`, `total_rows INTEGER NOT NULL`, `row_counts JSONB NOT NULL`, `status TEXT NOT NULL` (`'staged' | 'active' | 'superseded' | 'failed'`), `is_active BOOLEAN NOT NULL DEFAULT FALSE`, `loaded_at TIMESTAMPTZ NOT NULL DEFAULT NOW()`.
- **Índice único parcial:** `UNIQUE (is_active) WHERE is_active = TRUE` (garante no máximo uma release ativa por vez).

### 3.2 `rtc_reference.reference_sync_logs`
Trilha de auditoria de cada execução do ETL (inclusive dry-runs promovidos ou re-execuções idempotentes).
- **PK:** `sync_log_id BIGINT GENERATED ALWAYS AS IDENTITY`
- **FK:** `release_id -> rtc_reference.reference_releases(release_id)`
- **Colunas:** `sync_log_id`, `release_id`, `execution_mode TEXT NOT NULL` (`'dry_run' | 'load'`), `source_tag TEXT NOT NULL`, `source_commit_sha CHAR(40) NOT NULL`, `sqlite_sha256 CHAR(64) NOT NULL`, `started_at TIMESTAMPTZ NOT NULL`, `finished_at TIMESTAMPTZ`, `outcome TEXT NOT NULL` (`'success' | 'noop_idempotent' | 'failed'`), `table_counts JSONB NOT NULL`, `validation_summary JSONB NOT NULL`, `error_message TEXT`.

---

## 4. Dicionário de dados — 22 tabelas oficiais

*(Todas as tabelas abaixo herdam rastreabilidade via `source_release_id BIGINT REFERENCES rtc_reference.reference_releases(release_id)` ou carga versionada vinculada à release ativa.)*

| # | Tabela PostgreSQL (`rtc_reference.*`) | Origem SQLite | Registros (`1.7.3`) | PK | FKs | Finalidade |
|---:|---|---|---:|---|---|---|
| 1 | `tributo` | `TRIBUTO` | 4 | `tbto_id INTEGER` | — | Catálogo dos tributos federais/subnacionais (IS, CBS, IBS UF, IBS Mun). |
| 2 | `situacao_tributaria` | `SITUACAO_TRIBUTARIA` | 25 | `sitr_id INTEGER` | — | Códigos CST e 7 indicadores de grupos XML (`sitr_ind_*`). |
| 3 | `tributo_situacao_tributaria` | `TRIBUTO_SITUACAO_TRIBUTARIA` | 61 | `trst_id INTEGER` | `trst_sitr_id -> situacao_tributaria`, `trst_tbto_id -> tributo` | Relaciona cada CST aos tributos aplicáveis (resolve colisão IS × IBS/CBS). |
| 4 | `tomador_especifico` | `TOMADOR_ESPECIFICO` | 6 | `tmes_id INTEGER` | — | Catálogo de tomadores específicos que condicionam classificações. |
| 5 | `classificacao_tributaria` | `CLASSIFICACAO_TRIBUTARIA` | 202 | `cltr_id INTEGER` | `cltr_sitr_id -> situacao_tributaria`, `cltr_tmes_id -> tomador_especifico` | Núcleo de `cClassTrib` (26 colunas oficiais: crédito, monofasia, anexo, `tpRBSN`, `tpDoacao`, vigências). **`cltr_cd` não é único.** |
| 6 | `anexo` | `ANEXO` | 821 | `anxo_id INTEGER` | — | Anexos e itens da LC 214/2025 que amparam benefícios/reduções. |
| 7 | `ncm` | `NCM` | 15.162 | `ncm_cd TEXT` | — | Tabela oficial de NCMs (preservada como `TEXT` com zeros à esquerda) e vigências. |
| 8 | `ncm_aplicavel` | `NCM_APLICAVEL` | 1.372 | `ncma_id INTEGER` | `ncma_cltr_id -> classificacao_tributaria`, `ncma_anxo_id -> anexo` | Relaciona prefixos/códigos NCM (2–8 dígitos, sem FK rígida para `ncm`) às classificações e anexos. |
| 9 | `excecao_ncm_aplicavel` | `EXCECAO_NCM_APLICAVEL` | 75 | `encm_id INTEGER` | `encm_ncma_id -> ncm_aplicavel` | Exceções por prefixo/código NCM que excluem itens de uma regra de `ncm_aplicavel`. |
| 10 | `fundamentacao_legal` | `FUNDAMENTACAO_LEGAL` | 202 | `fdlg_id INTEGER` | — | Texto completo, texto curto e referência normativa (LC 214/2025). |
| 11 | `fundamentacao_classificacao` | `FUNDAMENTACAO_CLASSIFICACAO` | 202 | `fdcl_id INTEGER` | `fdcl_cltr_id -> classificacao_tributaria`, `fdcl_fdlg_id -> fundamentacao_legal` | Associação N:N entre classificação tributária e fundamentação legal. |
| 12 | `tratamento_tributario` | `TRATAMENTO_TRIBUTARIO` | 43 | `trtr_id INTEGER` | — | Regras e expressões de cálculo, flags de redução/ajuste/redutor/monofasia (inclui `trtr_id = 43` sinalizado como fictício). |
| 13 | `tratamento_classificacao` | `TRATAMENTO_CLASSIFICACAO` | 202 | `trcl_id INTEGER` | `trcl_cltr_id -> classificacao_tributaria`, `trcl_trtr_id -> tratamento_tributario` | Associação N:N entre classificação e tratamento tributário. |
| 14 | `percentual_reducao` | `PERCENTUAL_REDUCAO` | 519 | `pere_id INTEGER` | `pere_cltr_id -> classificacao_tributaria`, `pere_tbto_id -> tributo` | Percentuais de redução (`pere_valor NUMERIC(10,4)`) por classificação e tributo. |
| 15 | `grupo_dfe` | `GRUPO_DFE` | 5 | `grdf_id INTEGER` | — | Grupos de documentos fiscais eletrônicos. |
| 16 | `tipo_dfe` | `TIPO_DFE` | 18 | `tpdf_id INTEGER` | `tpdf_grdf_id -> grupo_dfe` | Tipos de DF-e (NF-e 55, NFC-e 65, NFS-e etc.) e flags `permite_ncm_zero` / `possui_tratamento_calculadora`. |
| 17 | `tipo_dfe_classificacao` | `TIPO_DFE_CLASSIFICACAO` | 419 | `tdcl_id INTEGER` | `tdcl_cltr_id -> classificacao_tributaria`, `tdcl_tpdf_id -> tipo_dfe` | Define quais classificações são admitidas em cada tipo de DF-e. |
| 18 | `aliquota_referencia` | `ALIQUOTA_REFERENCIA` | 3 | `alre_id INTEGER` | `alre_tbto_id -> tributo` | Alíquotas de referência (`alre_valor NUMERIC(10,4)`) vigentes em 2026 (CBS 0,9%, IBS UF 0,1%, IBS Mun 0,0%). |
| 19 | `uf` | `UF` | 28 | `uf_cd INTEGER` | — | Unidades da Federação (código IBGE + `99` Exterior). |
| 20 | `municipio` | `MUNICIPIO` | 5.573 | `muni_cd INTEGER` | `muni_uf_cd -> uf` | Municípios IBGE + Exterior (`9999999`), com `muni_inicio_vigencia DATE` e `muni_fim_vigencia DATE`. |
| 21 | `versao_base_dado` | `VERSAO_BASE_DADO` | 74 | `vrbd_id INTEGER` | — | Histórico interno das 74 versões/migrações aplicadas na base oficial. |
| 22 | `aliquota_ad_valorem` | `ALIQUOTA_AD_VALOREM` | 46 | `aadv_id INTEGER` | `aadv_tbto_id -> tributo`, `aadv_cltr_id -> classificacao_tributaria` | Alíquotas ad valorem fixas/setoriais (`aadv_valor NUMERIC(10,4) NULL`, preservando `NULL` para IS `tbto_id = 1`). |

### Índices principais previstos em `001_create_rtc_reference.sql`
- **Índices de vigência** `(inicio_vigencia, fim_vigencia)` em todas as tabelas com vigência.
- **Índices de busca de NCM por prefixo:** `idx_ncm_aplicavel_ncm_cd_pattern` (`ncma_ncm_cd text_pattern_ops`) e `idx_excecao_ncm_aplicavel_ncm_cd_pattern` (`encm_ncm_cd text_pattern_ops`) para suportar matching rápido de NCM de 8 dígitos contra prefixos de 2 a 8 dígitos.
- **Índices de FK e consulta frequente:** `cltr_cd` (não único), `cltr_sitr_id`, `ncma_cltr_id`, `encm_ncma_id`, `pere_cltr_id`, `fdcl_cltr_id`, `trcl_cltr_id`, `tdcl_cltr_id`, `muni_uf_cd`, `aadv_tbto_id`, `aadv_cltr_id`.

*(A definição coluna a coluna com todos os tipos, `NOT NULL`, `DEFAULT` e `CHECK` consta integralmente em [001_create_rtc_reference.sql](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/database/migrations/001_create_rtc_reference.sql).)*
