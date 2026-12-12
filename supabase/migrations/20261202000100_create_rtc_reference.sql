-- =============================================================================
-- Migration 20261202000100: Schema rtc_reference (Versionamento Imutável por release_id)
-- Migrado de: database/migrations/001_create_rtc_reference.sql
-- SHA-256 original: 28441AE1DDF31CD127AE45339A4D7889493C2165BA1139BF7BF67EDA50DB9134
-- Evolução Etapa 3C: PKs e FKs compostas com release_id para imutabilidade histórica.
-- Fonte base validada: Calculadora RTC Regime Regular 1.7.3
-- Commit: 354241487cc78173aa4836084b4a29c4da29d353
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS rtc_reference;

REVOKE ALL ON SCHEMA rtc_reference FROM PUBLIC;

-- =============================================================================
-- 1. Tabelas de controle de versão e auditoria do ETL
-- =============================================================================

CREATE TABLE IF NOT EXISTS rtc_reference.reference_releases (
    release_id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_repo        TEXT NOT NULL,
    source_tag         TEXT NOT NULL,
    source_commit_sha  CHAR(40) NOT NULL,
    b0001_sha256       CHAR(64) NOT NULL,
    sqlite_sha256      CHAR(64) NOT NULL UNIQUE,
    sqlite_size_bytes  BIGINT NOT NULL CHECK (sqlite_size_bytes > 0),
    flyway_max_version TEXT NOT NULL,
    total_tables       INTEGER NOT NULL CHECK (total_tables > 0),
    total_rows         INTEGER NOT NULL CHECK (total_rows >= 0),
    row_counts         JSONB NOT NULL,
    diff_summary       JSONB NOT NULL DEFAULT '{}'::jsonb,
    status             TEXT NOT NULL CHECK (status IN ('staged', 'active', 'superseded', 'failed')),
    is_active          BOOLEAN NOT NULL DEFAULT FALSE,
    extracted_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    loaded_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_reference_releases_single_active
    ON rtc_reference.reference_releases (is_active)
    WHERE is_active = TRUE;

CREATE TABLE IF NOT EXISTS rtc_reference.reference_sync_logs (
    sync_log_id        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    release_id         BIGINT REFERENCES rtc_reference.reference_releases(release_id),
    execution_mode     TEXT NOT NULL CHECK (execution_mode IN ('dry_run', 'load')),
    source_tag         TEXT NOT NULL,
    source_commit_sha  CHAR(40) NOT NULL,
    sqlite_sha256      CHAR(64) NOT NULL,
    started_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at        TIMESTAMPTZ,
    outcome            TEXT NOT NULL CHECK (outcome IN ('success', 'noop_idempotent', 'failed')),
    table_counts       JSONB NOT NULL,
    validation_summary JSONB NOT NULL,
    error_message      TEXT
);

-- =============================================================================
-- 2. Nível 1 — Tabelas raiz versionadas por release_id (imutáveis por release)
-- =============================================================================

CREATE TABLE IF NOT EXISTS rtc_reference.tributo (
    release_id           BIGINT NOT NULL REFERENCES rtc_reference.reference_releases(release_id),
    tbto_id              INTEGER NOT NULL,
    tbto_nome            TEXT NOT NULL,
    tbto_sigla           TEXT NOT NULL,
    tbto_ente_federativo TEXT NOT NULL,
    tbto_inicio_vigencia DATE NOT NULL,
    tbto_fim_vigencia    DATE CHECK (tbto_fim_vigencia IS NULL OR tbto_fim_vigencia >= tbto_inicio_vigencia),
    PRIMARY KEY (release_id, tbto_id)
);

CREATE TABLE IF NOT EXISTS rtc_reference.situacao_tributaria (
    release_id               BIGINT NOT NULL REFERENCES rtc_reference.reference_releases(release_id),
    sitr_id                  INTEGER NOT NULL,
    sitr_cd                  TEXT NOT NULL,
    sitr_descricao           TEXT NOT NULL,
    sitr_inicio_vigencia     DATE NOT NULL,
    sitr_fim_vigencia        DATE CHECK (sitr_fim_vigencia IS NULL OR sitr_fim_vigencia >= sitr_inicio_vigencia),
    sitr_ind_gibscbs         SMALLINT NOT NULL DEFAULT 0 CHECK (sitr_ind_gibscbs IN (0, 1)),
    sitr_ind_gibscbsmono     SMALLINT NOT NULL DEFAULT 0 CHECK (sitr_ind_gibscbsmono IN (0, 1)),
    sitr_ind_gred            SMALLINT NOT NULL DEFAULT 0 CHECK (sitr_ind_gred IN (0, 1)),
    sitr_ind_gdif            SMALLINT NOT NULL DEFAULT 0 CHECK (sitr_ind_gdif IN (0, 1)),
    sitr_ind_gtransfcred     SMALLINT NOT NULL DEFAULT 0 CHECK (sitr_ind_gtransfcred IN (0, 1)),
    sitr_ind_gcredpresibszfm SMALLINT NOT NULL DEFAULT 0 CHECK (sitr_ind_gcredpresibszfm IN (0, 1)),
    sitr_ind_gajustecompet   SMALLINT NOT NULL DEFAULT 0 CHECK (sitr_ind_gajustecompet IN (0, 1)),
    PRIMARY KEY (release_id, sitr_id)
);

CREATE TABLE IF NOT EXISTS rtc_reference.tomador_especifico (
    release_id           BIGINT NOT NULL REFERENCES rtc_reference.reference_releases(release_id),
    tmes_id              INTEGER NOT NULL,
    tmes_nome            TEXT NOT NULL,
    tmes_inicio_vigencia DATE NOT NULL,
    tmes_fim_vigencia    DATE CHECK (tmes_fim_vigencia IS NULL OR tmes_fim_vigencia >= tmes_inicio_vigencia),
    PRIMARY KEY (release_id, tmes_id)
);

CREATE TABLE IF NOT EXISTS rtc_reference.anexo (
    release_id           BIGINT NOT NULL REFERENCES rtc_reference.reference_releases(release_id),
    anxo_id              INTEGER NOT NULL,
    anxo_numero          TEXT,
    anxo_descricao       TEXT,
    anxo_numero_item     TEXT,
    anxo_texto_item      TEXT,
    anxo_inicio_vigencia DATE NOT NULL,
    anxo_fim_vigencia    DATE CHECK (anxo_fim_vigencia IS NULL OR anxo_fim_vigencia >= anxo_inicio_vigencia),
    PRIMARY KEY (release_id, anxo_id)
);

CREATE TABLE IF NOT EXISTS rtc_reference.ncm (
    release_id          BIGINT NOT NULL REFERENCES rtc_reference.reference_releases(release_id),
    ncm_cd              TEXT NOT NULL,
    ncm_descricao       TEXT NOT NULL,
    ncm_inicio_vigencia DATE NOT NULL,
    ncm_fim_vigencia    DATE CHECK (ncm_fim_vigencia IS NULL OR ncm_fim_vigencia >= ncm_inicio_vigencia),
    PRIMARY KEY (release_id, ncm_cd)
);

CREATE TABLE IF NOT EXISTS rtc_reference.fundamentacao_legal (
    release_id                BIGINT NOT NULL REFERENCES rtc_reference.reference_releases(release_id),
    fdlg_id                   INTEGER NOT NULL,
    fdlg_texto                TEXT NOT NULL,
    fdlg_texto_curto          TEXT NOT NULL,
    fdlg_referencia_normativa TEXT NOT NULL,
    fdlg_inicio_vigencia      DATE NOT NULL,
    fdlg_fim_vigencia         DATE CHECK (fdlg_fim_vigencia IS NULL OR fdlg_fim_vigencia >= fdlg_inicio_vigencia),
    PRIMARY KEY (release_id, fdlg_id)
);

CREATE TABLE IF NOT EXISTS rtc_reference.tratamento_tributario (
    release_id                             BIGINT NOT NULL REFERENCES rtc_reference.reference_releases(release_id),
    trtr_id                                INTEGER NOT NULL,
    trtr_descricao                         TEXT NOT NULL,
    trtr_expressao_aliquota                TEXT,
    trtr_expressao_aliquota_efetiva        TEXT,
    trtr_expressao_base_calculo            TEXT NOT NULL,
    trtr_expressao_tributo_calculado       TEXT NOT NULL,
    trtr_expressao_tributo_devido          TEXT NOT NULL,
    trtr_expressao_percentual_diferimento  TEXT,
    trtr_expressao_valor_diferimento       TEXT,
    trtr_in_incompativel_com_suspensao     SMALLINT NOT NULL CHECK (trtr_in_incompativel_com_suspensao IN (0, 1)),
    trtr_in_exige_grupo_desoneracao        SMALLINT NOT NULL CHECK (trtr_in_exige_grupo_desoneracao IN (0, 1)),
    trtr_in_possui_percentual_reducao      SMALLINT NOT NULL CHECK (trtr_in_possui_percentual_reducao IN (0, 1)),
    trtr_in_possui_ajuste                  SMALLINT NOT NULL CHECK (trtr_in_possui_ajuste IN (0, 1)),
    trtr_in_possui_redutor                 SMALLINT NOT NULL CHECK (trtr_in_possui_redutor IN (0, 1)),
    trtr_inicio_vigencia                   DATE NOT NULL,
    trtr_fim_vigencia                      DATE CHECK (trtr_fim_vigencia IS NULL OR trtr_fim_vigencia >= trtr_inicio_vigencia),
    trtr_in_possui_monofasia               SMALLINT NOT NULL DEFAULT 0 CHECK (trtr_in_possui_monofasia IN (0, 1)),
    PRIMARY KEY (release_id, trtr_id)
);

CREATE TABLE IF NOT EXISTS rtc_reference.grupo_dfe (
    release_id           BIGINT NOT NULL REFERENCES rtc_reference.reference_releases(release_id),
    grdf_id              INTEGER NOT NULL,
    grdf_descricao       TEXT NOT NULL,
    grdf_inicio_vigencia DATE NOT NULL,
    grdf_fim_vigencia    DATE CHECK (grdf_fim_vigencia IS NULL OR grdf_fim_vigencia >= grdf_inicio_vigencia),
    PRIMARY KEY (release_id, grdf_id)
);

CREATE TABLE IF NOT EXISTS rtc_reference.uf (
    release_id BIGINT NOT NULL REFERENCES rtc_reference.reference_releases(release_id),
    uf_cd      INTEGER NOT NULL,
    uf_nome    TEXT NOT NULL,
    uf_sigla   TEXT NOT NULL,
    PRIMARY KEY (release_id, uf_cd)
);

CREATE TABLE IF NOT EXISTS rtc_reference.versao_base_dado (
    release_id            BIGINT NOT NULL REFERENCES rtc_reference.reference_releases(release_id),
    vrbd_id               INTEGER NOT NULL,
    vrbd_data             TIMESTAMPTZ NOT NULL,
    vrbd_data_raw         TEXT NOT NULL,
    vrbd_descricao        TEXT NOT NULL,
    vrbd_versao_base_dado TEXT,
    PRIMARY KEY (release_id, vrbd_id)
);

-- =============================================================================
-- 3. Nível 2 — Tabelas dependentes do Nível 1 (FKs compostas com release_id)
-- =============================================================================

CREATE TABLE IF NOT EXISTS rtc_reference.tributo_situacao_tributaria (
    release_id           BIGINT NOT NULL REFERENCES rtc_reference.reference_releases(release_id),
    trst_id              INTEGER NOT NULL,
    trst_sitr_id         INTEGER NOT NULL,
    trst_tbto_id         INTEGER NOT NULL,
    trst_inicio_vigencia DATE NOT NULL,
    trst_fim_vigencia    DATE CHECK (trst_fim_vigencia IS NULL OR trst_fim_vigencia >= trst_inicio_vigencia),
    PRIMARY KEY (release_id, trst_id),
    FOREIGN KEY (release_id, trst_sitr_id) REFERENCES rtc_reference.situacao_tributaria(release_id, sitr_id),
    FOREIGN KEY (release_id, trst_tbto_id) REFERENCES rtc_reference.tributo(release_id, tbto_id)
);

-- IMPORTANTE: cltr_cd NÃO é UNIQUE (códigos de IS colidem com IBS/CBS). PK é (release_id, cltr_id).
CREATE TABLE IF NOT EXISTS rtc_reference.classificacao_tributaria (
    release_id                                   BIGINT NOT NULL REFERENCES rtc_reference.reference_releases(release_id),
    cltr_id                                      INTEGER NOT NULL,
    cltr_cd                                      TEXT NOT NULL,
    cltr_descricao                               TEXT NOT NULL,
    cltr_memoria_calculo                         TEXT NOT NULL,
    cltr_in_apropriacao_creditos_adquirentes_cbs SMALLINT,
    cltr_in_apropriacao_creditos_adquirentes_ibs SMALLINT,
    cltr_in_credito_presumido_fornecedor         SMALLINT,
    cltr_in_credito_presumido_adquirente         SMALLINT,
    cltr_sitr_id                                 INTEGER NOT NULL,
    cltr_tmes_id                                 INTEGER,
    cltr_tipo_aliquota                           TEXT NOT NULL DEFAULT 'Padrão',
    cltr_credito_operacao_antecedente            TEXT,
    cltr_nomenclatura                            TEXT,
    cltr_inicio_vigencia                         DATE NOT NULL,
    cltr_fim_vigencia                            DATE CHECK (cltr_fim_vigencia IS NULL OR cltr_fim_vigencia >= cltr_inicio_vigencia),
    cltr_ind_gcredpresoper                       SMALLINT NOT NULL DEFAULT 0 CHECK (cltr_ind_gcredpresoper IN (0, 1)),
    cltr_ind_gmonopadrao                         SMALLINT NOT NULL DEFAULT 0 CHECK (cltr_ind_gmonopadrao IN (0, 1)),
    cltr_ind_gmonoreten                          SMALLINT NOT NULL DEFAULT 0 CHECK (cltr_ind_gmonoreten IN (0, 1)),
    cltr_ind_gmonoret                            SMALLINT NOT NULL DEFAULT 0 CHECK (cltr_ind_gmonoret IN (0, 1)),
    cltr_ind_gmonodif                            SMALLINT NOT NULL DEFAULT 0 CHECK (cltr_ind_gmonodif IN (0, 1)),
    cltr_ind_gestornocred                        SMALLINT NOT NULL DEFAULT 0 CHECK (cltr_ind_gestornocred IN (0, 1)),
    cltr_anexo                                   TEXT,
    cltr_data_atualizacao                        DATE,
    cltr_tprbsn                                  SMALLINT NOT NULL DEFAULT 0 CHECK (cltr_tprbsn IN (0, 1, 2, 3, 4, 5, 9)),
    cltr_ind_gpbiodiferenca                      SMALLINT NOT NULL DEFAULT 0 CHECK (cltr_ind_gpbiodiferenca IN (0, 1)),
    cltr_tpdoacao                                SMALLINT NOT NULL DEFAULT 0 CHECK (cltr_tpdoacao IN (0, 1, 2)),
    PRIMARY KEY (release_id, cltr_id),
    FOREIGN KEY (release_id, cltr_sitr_id) REFERENCES rtc_reference.situacao_tributaria(release_id, sitr_id),
    FOREIGN KEY (release_id, cltr_tmes_id) REFERENCES rtc_reference.tomador_especifico(release_id, tmes_id)
);

CREATE TABLE IF NOT EXISTS rtc_reference.tipo_dfe (
    release_id                           BIGINT NOT NULL REFERENCES rtc_reference.reference_releases(release_id),
    tpdf_id                              INTEGER NOT NULL,
    tpdf_sigla                           TEXT NOT NULL,
    tpdf_descricao                       TEXT NOT NULL,
    tpdf_inicio_vigencia                 DATE NOT NULL,
    tpdf_fim_vigencia                    DATE CHECK (tpdf_fim_vigencia IS NULL OR tpdf_fim_vigencia >= tpdf_inicio_vigencia),
    tpdf_grdf_id                         INTEGER NOT NULL DEFAULT 1,
    tpdf_tipo                            INTEGER NOT NULL DEFAULT 0,
    tpdf_b_permite_ncm_zero              BOOLEAN NOT NULL DEFAULT FALSE,
    tpdf_b_possui_tratamento_calculadora BOOLEAN NOT NULL DEFAULT TRUE,
    PRIMARY KEY (release_id, tpdf_id),
    FOREIGN KEY (release_id, tpdf_grdf_id) REFERENCES rtc_reference.grupo_dfe(release_id, grdf_id)
);

CREATE TABLE IF NOT EXISTS rtc_reference.aliquota_referencia (
    release_id           BIGINT NOT NULL REFERENCES rtc_reference.reference_releases(release_id),
    alre_id              INTEGER NOT NULL,
    alre_valor           NUMERIC(10, 4) NOT NULL,
    alre_inicio_vigencia DATE NOT NULL,
    alre_fim_vigencia    DATE CHECK (alre_fim_vigencia IS NULL OR alre_fim_vigencia >= alre_inicio_vigencia),
    alre_tbto_id         INTEGER NOT NULL,
    PRIMARY KEY (release_id, alre_id),
    FOREIGN KEY (release_id, alre_tbto_id) REFERENCES rtc_reference.tributo(release_id, tbto_id)
);

CREATE TABLE IF NOT EXISTS rtc_reference.municipio (
    release_id           BIGINT NOT NULL REFERENCES rtc_reference.reference_releases(release_id),
    muni_cd              INTEGER NOT NULL,
    muni_uf_cd           INTEGER NOT NULL,
    muni_nome            TEXT NOT NULL,
    muni_inicio_vigencia DATE NOT NULL,
    muni_fim_vigencia    DATE CHECK (muni_fim_vigencia IS NULL OR muni_fim_vigencia >= muni_inicio_vigencia),
    PRIMARY KEY (release_id, muni_cd),
    FOREIGN KEY (release_id, muni_uf_cd) REFERENCES rtc_reference.uf(release_id, uf_cd)
);

-- =============================================================================
-- 4. Nível 3 — Tabelas dependentes do Nível 2
-- =============================================================================

CREATE TABLE IF NOT EXISTS rtc_reference.ncm_aplicavel (
    release_id           BIGINT NOT NULL REFERENCES rtc_reference.reference_releases(release_id),
    ncma_id              INTEGER NOT NULL,
    ncma_ncm_cd          TEXT NOT NULL,
    ncma_cltr_id         INTEGER NOT NULL,
    ncma_anxo_id         INTEGER,
    ncma_inicio_vigencia DATE NOT NULL,
    ncma_fim_vigencia    DATE CHECK (ncma_fim_vigencia IS NULL OR ncma_fim_vigencia >= ncma_inicio_vigencia),
    PRIMARY KEY (release_id, ncma_id),
    FOREIGN KEY (release_id, ncma_cltr_id) REFERENCES rtc_reference.classificacao_tributaria(release_id, cltr_id),
    FOREIGN KEY (release_id, ncma_anxo_id) REFERENCES rtc_reference.anexo(release_id, anxo_id)
);

CREATE TABLE IF NOT EXISTS rtc_reference.fundamentacao_classificacao (
    release_id           BIGINT NOT NULL REFERENCES rtc_reference.reference_releases(release_id),
    fdcl_id              INTEGER NOT NULL,
    fdcl_cltr_id         INTEGER NOT NULL,
    fdcl_fdlg_id         INTEGER NOT NULL,
    fdcl_inicio_vigencia DATE NOT NULL,
    fdcl_fim_vigencia    DATE CHECK (fdcl_fim_vigencia IS NULL OR fdcl_fim_vigencia >= fdcl_inicio_vigencia),
    PRIMARY KEY (release_id, fdcl_id),
    FOREIGN KEY (release_id, fdcl_cltr_id) REFERENCES rtc_reference.classificacao_tributaria(release_id, cltr_id),
    FOREIGN KEY (release_id, fdcl_fdlg_id) REFERENCES rtc_reference.fundamentacao_legal(release_id, fdlg_id)
);

CREATE TABLE IF NOT EXISTS rtc_reference.tratamento_classificacao (
    release_id           BIGINT NOT NULL REFERENCES rtc_reference.reference_releases(release_id),
    trcl_id              INTEGER NOT NULL,
    trcl_cltr_id         INTEGER NOT NULL,
    trcl_trtr_id         INTEGER NOT NULL,
    trcl_inicio_vigencia DATE NOT NULL,
    trcl_fim_vigencia    DATE CHECK (trcl_fim_vigencia IS NULL OR trcl_fim_vigencia >= trcl_inicio_vigencia),
    PRIMARY KEY (release_id, trcl_id),
    FOREIGN KEY (release_id, trcl_cltr_id) REFERENCES rtc_reference.classificacao_tributaria(release_id, cltr_id),
    FOREIGN KEY (release_id, trcl_trtr_id) REFERENCES rtc_reference.tratamento_tributario(release_id, trtr_id)
);

CREATE TABLE IF NOT EXISTS rtc_reference.percentual_reducao (
    release_id           BIGINT NOT NULL REFERENCES rtc_reference.reference_releases(release_id),
    pere_id              INTEGER NOT NULL,
    pere_cltr_id         INTEGER NOT NULL,
    pere_tbto_id         INTEGER NOT NULL,
    pere_valor           NUMERIC(10, 4) NOT NULL,
    pere_inicio_vigencia DATE NOT NULL,
    pere_fim_vigencia    DATE CHECK (pere_fim_vigencia IS NULL OR pere_fim_vigencia >= pere_inicio_vigencia),
    PRIMARY KEY (release_id, pere_id),
    FOREIGN KEY (release_id, pere_cltr_id) REFERENCES rtc_reference.classificacao_tributaria(release_id, cltr_id),
    FOREIGN KEY (release_id, pere_tbto_id) REFERENCES rtc_reference.tributo(release_id, tbto_id)
);

CREATE TABLE IF NOT EXISTS rtc_reference.tipo_dfe_classificacao (
    release_id           BIGINT NOT NULL REFERENCES rtc_reference.reference_releases(release_id),
    tdcl_id              INTEGER NOT NULL,
    tdcl_cltr_id         INTEGER NOT NULL,
    tdcl_tpdf_id         INTEGER NOT NULL,
    tdcl_inicio_vigencia DATE NOT NULL,
    tdcl_fim_vigencia    DATE CHECK (tdcl_fim_vigencia IS NULL OR tdcl_fim_vigencia >= tdcl_inicio_vigencia),
    PRIMARY KEY (release_id, tdcl_id),
    FOREIGN KEY (release_id, tdcl_cltr_id) REFERENCES rtc_reference.classificacao_tributaria(release_id, cltr_id),
    FOREIGN KEY (release_id, tdcl_tpdf_id) REFERENCES rtc_reference.tipo_dfe(release_id, tpdf_id)
);

CREATE TABLE IF NOT EXISTS rtc_reference.aliquota_ad_valorem (
    release_id           BIGINT NOT NULL REFERENCES rtc_reference.reference_releases(release_id),
    aadv_id              INTEGER NOT NULL,
    aadv_valor           NUMERIC(10, 4),
    aadv_tbto_id         INTEGER NOT NULL,
    aadv_inicio_vigencia DATE NOT NULL,
    aadv_fim_vigencia    DATE CHECK (aadv_fim_vigencia IS NULL OR aadv_fim_vigencia >= aadv_inicio_vigencia),
    aadv_cltr_id         INTEGER,
    PRIMARY KEY (release_id, aadv_id),
    FOREIGN KEY (release_id, aadv_tbto_id) REFERENCES rtc_reference.tributo(release_id, tbto_id),
    FOREIGN KEY (release_id, aadv_cltr_id) REFERENCES rtc_reference.classificacao_tributaria(release_id, cltr_id)
);

-- =============================================================================
-- 5. Nível 4 — Tabelas dependentes do Nível 3
-- =============================================================================

CREATE TABLE IF NOT EXISTS rtc_reference.excecao_ncm_aplicavel (
    release_id           BIGINT NOT NULL REFERENCES rtc_reference.reference_releases(release_id),
    encm_id              INTEGER NOT NULL,
    encm_ncm_cd          TEXT NOT NULL,
    encm_ncma_id         INTEGER NOT NULL,
    encm_inicio_vigencia DATE NOT NULL,
    encm_fim_vigencia    DATE CHECK (encm_fim_vigencia IS NULL OR encm_fim_vigencia >= encm_inicio_vigencia),
    PRIMARY KEY (release_id, encm_id),
    FOREIGN KEY (release_id, encm_ncma_id) REFERENCES rtc_reference.ncm_aplicavel(release_id, ncma_id)
);

-- =============================================================================
-- 6. Índices compostos por release_id, vigência e prefixo NCM
-- =============================================================================

CREATE INDEX IF NOT EXISTS idx_ncm_rel_vigencia ON rtc_reference.ncm (release_id, ncm_inicio_vigencia, ncm_fim_vigencia);
CREATE INDEX IF NOT EXISTS idx_ncm_aplicavel_rel_pattern ON rtc_reference.ncm_aplicavel (release_id, ncma_ncm_cd text_pattern_ops);
CREATE INDEX IF NOT EXISTS idx_ncm_aplicavel_rel_cltr ON rtc_reference.ncm_aplicavel (release_id, ncma_cltr_id);
CREATE INDEX IF NOT EXISTS idx_ncm_aplicavel_rel_vigencia ON rtc_reference.ncm_aplicavel (release_id, ncma_inicio_vigencia, ncma_fim_vigencia);
CREATE INDEX IF NOT EXISTS idx_excecao_ncm_rel_pattern ON rtc_reference.excecao_ncm_aplicavel (release_id, encm_ncm_cd text_pattern_ops);
CREATE INDEX IF NOT EXISTS idx_excecao_ncm_rel_ncma ON rtc_reference.excecao_ncm_aplicavel (release_id, encm_ncma_id);
CREATE INDEX IF NOT EXISTS idx_cltr_rel_cd ON rtc_reference.classificacao_tributaria (release_id, cltr_cd);
CREATE INDEX IF NOT EXISTS idx_cltr_rel_sitr ON rtc_reference.classificacao_tributaria (release_id, cltr_sitr_id);
CREATE INDEX IF NOT EXISTS idx_cltr_rel_vigencia ON rtc_reference.classificacao_tributaria (release_id, cltr_inicio_vigencia, cltr_fim_vigencia);
CREATE INDEX IF NOT EXISTS idx_trst_rel_sitr_tbto ON rtc_reference.tributo_situacao_tributaria (release_id, trst_sitr_id, trst_tbto_id);
CREATE INDEX IF NOT EXISTS idx_fdcl_rel_cltr ON rtc_reference.fundamentacao_classificacao (release_id, fdcl_cltr_id);
CREATE INDEX IF NOT EXISTS idx_trcl_rel_cltr ON rtc_reference.tratamento_classificacao (release_id, trcl_cltr_id);
CREATE INDEX IF NOT EXISTS idx_pere_rel_cltr_tbto ON rtc_reference.percentual_reducao (release_id, pere_cltr_id, pere_tbto_id);
CREATE INDEX IF NOT EXISTS idx_tdcl_rel_cltr_tpdf ON rtc_reference.tipo_dfe_classificacao (release_id, tdcl_cltr_id, tdcl_tpdf_id);
CREATE INDEX IF NOT EXISTS idx_aadv_rel_tbto_cltr ON rtc_reference.aliquota_ad_valorem (release_id, aadv_tbto_id, aadv_cltr_id);
CREATE INDEX IF NOT EXISTS idx_municipio_rel_uf ON rtc_reference.municipio (release_id, muni_uf_cd);

-- =============================================================================
-- 7. Grants mínimos (somente leitura para authenticated; sem acesso para anon)
-- =============================================================================
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
        REVOKE ALL ON SCHEMA rtc_reference FROM anon;
        REVOKE ALL ON ALL TABLES IN SCHEMA rtc_reference FROM anon;
    END IF;

    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
        GRANT USAGE ON SCHEMA rtc_reference TO authenticated;
        GRANT SELECT ON ALL TABLES IN SCHEMA rtc_reference TO authenticated;
        REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON ALL TABLES IN SCHEMA rtc_reference FROM authenticated;
    END IF;
END $$;
