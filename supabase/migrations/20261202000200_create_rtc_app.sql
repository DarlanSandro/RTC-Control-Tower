-- =============================================================================
-- Migration 20261202000200: Schema rtc_app (Multi-Tenant + Revisão RLS Etapa 3C)
-- Migrado de: database/migrations/002_create_rtc_app.sql
-- SHA-256 original: 344C770B7A0AF28B68112E31F739D85057DE8F7CE5D6BBB2972F5F619749B424
-- Evolução Etapa 3C:
--   - Rejeição explícita de JWT anônimo (is_anonymous = true) em funções empresariais.
--   - Verificação de organizations.is_active = TRUE além de organization_members.is_active.
--   - Revogação explícita de EXECUTE de PUBLIC e anon nas funções SECURITY DEFINER.
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS rtc_app;

REVOKE ALL ON SCHEMA rtc_app FROM PUBLIC;

CREATE TABLE IF NOT EXISTS rtc_app.organizations (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    legal_name    TEXT NOT NULL,
    trade_name    TEXT,
    cnpj          TEXT,
    tax_regime    TEXT NOT NULL CHECK (tax_regime IN ('regime_regular', 'simples_nacional', 'outro')),
    activity_type TEXT,
    is_active     BOOLEAN NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS rtc_app.organization_members (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id  UUID NOT NULL REFERENCES rtc_app.organizations(id) ON DELETE CASCADE,
    user_id    UUID NOT NULL,
    role       TEXT NOT NULL CHECK (role IN ('admin', 'analyst', 'viewer')),
    is_active  BOOLEAN NOT NULL DEFAULT TRUE,
    invited_by UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (tenant_id, user_id)
);

CREATE TABLE IF NOT EXISTS rtc_app.establishments (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id          UUID NOT NULL REFERENCES rtc_app.organizations(id) ON DELETE CASCADE,
    cnpj               TEXT,
    uf_cd              INTEGER,
    municipio_cd       INTEGER,
    establishment_type TEXT CHECK (establishment_type IN ('comercio', 'industria', 'servicos', 'misto')),
    is_active          BOOLEAN NOT NULL DEFAULT TRUE,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS rtc_app.products (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id               UUID NOT NULL REFERENCES rtc_app.organizations(id) ON DELETE CASCADE,
    establishment_id        UUID REFERENCES rtc_app.establishments(id),
    cod_produto_original    TEXT NOT NULL,
    descricao_original      TEXT NOT NULL,
    descricao_normalizada   TEXT,
    ncm_original            TEXT,
    ncm_normalizado         TEXT,
    cest_original           TEXT,
    gtin_ean_original       TEXT,
    unidade_medida_original TEXT,
    categoria               TEXT,
    marca                   TEXT,
    origem_produto          TEXT,
    finalidade_produto      TEXT CHECK (
        finalidade_produto IS NULL OR finalidade_produto IN (
            'alimentacao_humana', 'alimentacao_animal', 'uso_industrial', 'outra', 'nao_informada'
        )
    ),
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (tenant_id, cod_produto_original)
);

CREATE TABLE IF NOT EXISTS rtc_app.product_attributes (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       UUID NOT NULL REFERENCES rtc_app.organizations(id) ON DELETE CASCADE,
    product_id      UUID NOT NULL REFERENCES rtc_app.products(id) ON DELETE CASCADE,
    attribute_key   TEXT NOT NULL,
    attribute_value TEXT NOT NULL,
    source          TEXT NOT NULL CHECK (source IN ('import', 'user_answer', 'ai_suggestion_reviewed')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (tenant_id, product_id, attribute_key)
);

CREATE TABLE IF NOT EXISTS rtc_app.imports (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id        UUID NOT NULL REFERENCES rtc_app.organizations(id) ON DELETE CASCADE,
    uploaded_by      UUID NOT NULL,
    file_name        TEXT NOT NULL,
    file_ext         TEXT NOT NULL CHECK (file_ext IN ('xlsx')),
    file_size_bytes  INTEGER NOT NULL CHECK (file_size_bytes > 0 AND file_size_bytes <= 5242880),
    file_sha256      CHAR(64) NOT NULL,
    template_version TEXT,
    total_rows       INTEGER NOT NULL DEFAULT 0 CHECK (total_rows >= 0 AND total_rows <= 100),
    accepted_rows    INTEGER NOT NULL DEFAULT 0,
    rejected_rows    INTEGER NOT NULL DEFAULT 0,
    status           TEXT NOT NULL CHECK (status IN ('validating', 'preview_ready', 'confirmed', 'rejected', 'failed')),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS rtc_app.import_rows (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id           UUID NOT NULL REFERENCES rtc_app.organizations(id) ON DELETE CASCADE,
    import_id           UUID NOT NULL REFERENCES rtc_app.imports(id) ON DELETE CASCADE,
    row_number          INTEGER NOT NULL,
    product_id          UUID REFERENCES rtc_app.products(id),
    raw_payload         JSONB NOT NULL,
    group_b_payload     JSONB,
    validation_status   TEXT NOT NULL CHECK (validation_status IN ('ok', 'warning', 'error')),
    validation_messages JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS rtc_app.analysis_runs (
    id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id            UUID NOT NULL REFERENCES rtc_app.organizations(id) ON DELETE CASCADE,
    import_id            UUID REFERENCES rtc_app.imports(id),
    triggered_by         UUID NOT NULL,
    idempotency_key      TEXT NOT NULL,
    reference_release_id BIGINT REFERENCES rtc_reference.reference_releases(release_id),
    reference_date       DATE NOT NULL,
    status               TEXT NOT NULL CHECK (status IN ('queued', 'running', 'completed', 'failed')),
    ai_enabled           BOOLEAN NOT NULL DEFAULT FALSE,
    ai_model             TEXT,
    calculator_enabled   BOOLEAN NOT NULL DEFAULT FALSE,
    summary_metrics      JSONB NOT NULL DEFAULT '{}'::jsonb,
    started_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at          TIMESTAMPTZ,
    UNIQUE (tenant_id, idempotency_key)
);

CREATE TABLE IF NOT EXISTS rtc_app.analysis_products (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id               UUID NOT NULL REFERENCES rtc_app.organizations(id) ON DELETE CASCADE,
    analysis_run_id         UUID NOT NULL REFERENCES rtc_app.analysis_runs(id) ON DELETE CASCADE,
    product_id              UUID NOT NULL REFERENCES rtc_app.products(id),
    tributo_analisado       TEXT NOT NULL,
    jurisdicao              TEXT NOT NULL,
    cst_identificado        TEXT,
    cclasstrib_identificado TEXT,
    cltr_id_referencia      INTEGER,
    tratamento_identificado TEXT,
    status_analise          TEXT NOT NULL,
    informacao_faltante     TEXT,
    revisao_humana_status   TEXT NOT NULL DEFAULT 'pendente',
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS rtc_app.analysis_operations (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id           UUID NOT NULL REFERENCES rtc_app.organizations(id) ON DELETE CASCADE,
    analysis_run_id     UUID NOT NULL REFERENCES rtc_app.analysis_runs(id) ON DELETE CASCADE,
    analysis_product_id UUID NOT NULL REFERENCES rtc_app.analysis_products(id) ON DELETE CASCADE,
    operation_params    JSONB NOT NULL,
    calculator_status   TEXT NOT NULL,
    calculator_response JSONB,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS rtc_app.evidences (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id           UUID NOT NULL REFERENCES rtc_app.organizations(id) ON DELETE CASCADE,
    analysis_product_id UUID NOT NULL REFERENCES rtc_app.analysis_products(id) ON DELETE CASCADE,
    source_name         TEXT NOT NULL,
    source_version      TEXT NOT NULL,
    legal_reference     TEXT,
    source_url          TEXT,
    payload             JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS rtc_app.pendencies (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       UUID NOT NULL REFERENCES rtc_app.organizations(id) ON DELETE CASCADE,
    analysis_run_id UUID NOT NULL REFERENCES rtc_app.analysis_runs(id) ON DELETE CASCADE,
    product_id      UUID NOT NULL REFERENCES rtc_app.products(id),
    question_code   TEXT NOT NULL,
    question_text   TEXT NOT NULL,
    reason          TEXT NOT NULL,
    answer_value    TEXT,
    status          TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'answered', 'dismissed')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    answered_at     TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS rtc_app.approvals (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id           UUID NOT NULL REFERENCES rtc_app.organizations(id) ON DELETE CASCADE,
    analysis_product_id UUID NOT NULL REFERENCES rtc_app.analysis_products(id) ON DELETE CASCADE,
    reviewer_id         UUID NOT NULL,
    decision            TEXT NOT NULL CHECK (decision IN ('approved', 'rejected', 'needs_info')),
    notes               TEXT,
    decided_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS rtc_app.exports (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       UUID NOT NULL REFERENCES rtc_app.organizations(id) ON DELETE CASCADE,
    analysis_run_id UUID NOT NULL REFERENCES rtc_app.analysis_runs(id) ON DELETE CASCADE,
    requested_by    UUID NOT NULL,
    file_name       TEXT NOT NULL,
    format          TEXT NOT NULL DEFAULT 'xlsx',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS rtc_app.analysis_usage_daily (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id       UUID NOT NULL REFERENCES rtc_app.organizations(id) ON DELETE CASCADE,
    user_id         UUID NOT NULL,
    usage_date      DATE NOT NULL,
    confirmed_count INTEGER NOT NULL DEFAULT 0 CHECK (confirmed_count >= 0),
    daily_limit     INTEGER NOT NULL DEFAULT 3 CHECK (daily_limit > 0),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (tenant_id, user_id, usage_date)
);

CREATE TABLE IF NOT EXISTS rtc_app.audit_events (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id  UUID REFERENCES rtc_app.organizations(id) ON DELETE SET NULL,
    actor_id   UUID,
    event_type TEXT NOT NULL,
    metadata   JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- =============================================================================
-- Funções auxiliares SECURITY DEFINER (sem recursão, rejeitando is_anonymous)
-- =============================================================================

CREATE OR REPLACE FUNCTION rtc_app.is_anonymous_jwt()
RETURNS BOOLEAN
LANGUAGE SQL
STABLE
AS $$
    SELECT COALESCE((auth.jwt() ->> 'is_anonymous')::boolean, FALSE);
$$;

CREATE OR REPLACE FUNCTION rtc_app.current_user_tenant_ids()
RETURNS SETOF UUID
LANGUAGE SQL
STABLE
SECURITY DEFINER
SET search_path = rtc_app, pg_temp
AS $$
    SELECT m.tenant_id
    FROM rtc_app.organization_members m
    JOIN rtc_app.organizations o ON o.id = m.tenant_id
    WHERE auth.uid() IS NOT NULL
      AND COALESCE((auth.jwt() ->> 'is_anonymous')::boolean, FALSE) = FALSE
      AND m.user_id = auth.uid()
      AND m.is_active = TRUE
      AND o.is_active = TRUE;
$$;

CREATE OR REPLACE FUNCTION rtc_app.is_active_rtc_user()
RETURNS BOOLEAN
LANGUAGE SQL
STABLE
SECURITY DEFINER
SET search_path = rtc_app, pg_temp
AS $$
    SELECT EXISTS (
        SELECT 1
        FROM rtc_app.organization_members m
        JOIN rtc_app.organizations o ON o.id = m.tenant_id
        WHERE auth.uid() IS NOT NULL
          AND COALESCE((auth.jwt() ->> 'is_anonymous')::boolean, FALSE) = FALSE
          AND m.user_id = auth.uid()
          AND m.is_active = TRUE
          AND o.is_active = TRUE
    );
$$;

REVOKE ALL ON FUNCTION rtc_app.is_anonymous_jwt() FROM PUBLIC;
REVOKE ALL ON FUNCTION rtc_app.current_user_tenant_ids() FROM PUBLIC;
REVOKE ALL ON FUNCTION rtc_app.is_active_rtc_user() FROM PUBLIC;

-- Habilitar e forçar RLS em todas as 16 tabelas operacionais
DO $$
DECLARE
    tbl TEXT;
BEGIN
    FOREACH tbl IN ARRAY ARRAY[
        'organizations', 'organization_members', 'establishments', 'products',
        'product_attributes', 'imports', 'import_rows', 'analysis_runs',
        'analysis_products', 'analysis_operations', 'evidences', 'pendencies',
        'approvals', 'exports', 'analysis_usage_daily', 'audit_events'
    ]
    LOOP
        EXECUTE format('ALTER TABLE rtc_app.%I ENABLE ROW LEVEL SECURITY', tbl);
        EXECUTE format('ALTER TABLE rtc_app.%I FORCE ROW LEVEL SECURITY', tbl);
    END LOOP;
END $$;

-- Policies explícitas (SELECT/INSERT/UPDATE/DELETE)
CREATE POLICY organizations_tenant_select ON rtc_app.organizations
    FOR SELECT USING (id IN (SELECT rtc_app.current_user_tenant_ids()));

CREATE POLICY members_tenant_select ON rtc_app.organization_members
    FOR SELECT USING (tenant_id IN (SELECT rtc_app.current_user_tenant_ids()));

CREATE POLICY usage_daily_tenant_select ON rtc_app.analysis_usage_daily
    FOR SELECT USING (tenant_id IN (SELECT rtc_app.current_user_tenant_ids()));

CREATE POLICY audit_events_tenant_select ON rtc_app.audit_events
    FOR SELECT USING (tenant_id IN (SELECT rtc_app.current_user_tenant_ids()));

DO $$
DECLARE
    tbl TEXT;
BEGIN
    FOREACH tbl IN ARRAY ARRAY[
        'establishments', 'products', 'product_attributes', 'imports',
        'import_rows', 'analysis_runs', 'analysis_products', 'analysis_operations',
        'evidences', 'pendencies', 'approvals', 'exports'
    ]
    LOOP
        EXECUTE format(
            'CREATE POLICY %I ON rtc_app.%I FOR SELECT USING (tenant_id IN (SELECT rtc_app.current_user_tenant_ids()))',
            tbl || '_tenant_select', tbl
        );
        EXECUTE format(
            'CREATE POLICY %I ON rtc_app.%I FOR INSERT WITH CHECK (tenant_id IN (SELECT rtc_app.current_user_tenant_ids()))',
            tbl || '_tenant_insert', tbl
        );
        EXECUTE format(
            'CREATE POLICY %I ON rtc_app.%I FOR UPDATE USING (tenant_id IN (SELECT rtc_app.current_user_tenant_ids())) WITH CHECK (tenant_id IN (SELECT rtc_app.current_user_tenant_ids()))',
            tbl || '_tenant_update', tbl
        );
        EXECUTE format(
            'CREATE POLICY %I ON rtc_app.%I FOR DELETE USING (tenant_id IN (SELECT rtc_app.current_user_tenant_ids()))',
            tbl || '_tenant_delete', tbl
        );
    END LOOP;
END $$;

-- Grants mínimos
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
        REVOKE ALL ON SCHEMA rtc_app FROM anon;
        REVOKE ALL ON ALL TABLES IN SCHEMA rtc_app FROM anon;
        REVOKE ALL ON ALL FUNCTIONS IN SCHEMA rtc_app FROM anon;
    END IF;

    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
        GRANT USAGE ON SCHEMA rtc_app TO authenticated;
        GRANT EXECUTE ON FUNCTION rtc_app.is_anonymous_jwt() TO authenticated;
        GRANT EXECUTE ON FUNCTION rtc_app.current_user_tenant_ids() TO authenticated;
        GRANT EXECUTE ON FUNCTION rtc_app.is_active_rtc_user() TO authenticated;

        GRANT SELECT ON
            rtc_app.organizations,
            rtc_app.organization_members,
            rtc_app.analysis_usage_daily,
            rtc_app.audit_events
        TO authenticated;

        GRANT SELECT, INSERT, UPDATE, DELETE ON
            rtc_app.establishments,
            rtc_app.products,
            rtc_app.product_attributes,
            rtc_app.imports,
            rtc_app.import_rows,
            rtc_app.analysis_runs,
            rtc_app.analysis_products,
            rtc_app.analysis_operations,
            rtc_app.evidences,
            rtc_app.pendencies,
            rtc_app.approvals,
            rtc_app.exports
        TO authenticated;
    END IF;
END $$;

-- Defesa em profundidade em rtc_reference (rejeita anônimos e usuários de outros apps)
DO $$
DECLARE
    tbl RECORD;
BEGIN
    FOR tbl IN
        SELECT tablename
        FROM pg_tables
        WHERE schemaname = 'rtc_reference'
    LOOP
        EXECUTE format('ALTER TABLE rtc_reference.%I ENABLE ROW LEVEL SECURITY', tbl.tablename);
        EXECUTE format('ALTER TABLE rtc_reference.%I FORCE ROW LEVEL SECURITY', tbl.tablename);
        EXECUTE format('DROP POLICY IF EXISTS rtc_reference_active_member_read ON rtc_reference.%I', tbl.tablename);
        EXECUTE format(
            'CREATE POLICY rtc_reference_active_member_read ON rtc_reference.%I FOR SELECT USING (rtc_app.is_active_rtc_user())',
            tbl.tablename
        );
    END LOOP;
END $$;
