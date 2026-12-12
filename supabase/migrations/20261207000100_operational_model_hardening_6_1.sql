-- =============================================================================
-- Migration 20261207000100: Etapa 6.1 — Endurecimento Enxuto do Modelo rtc_app
-- =============================================================================
-- Escopo pragmático aprovado para destravar o MVP (Etapa 7+):
--   1. Suporte a .xlsx e .csv em rtc_app.imports + UNIQUE(import_id, row_number).
--   2. Normalização em rtc_app.products (unidade_medida_normalizada + finalidade
--      canônica UPPER com retrocompatibilidade) sem UPDATE em massa.
--   3. Reprodutibilidade histórica via rtc_app.analysis_products.product_snapshot (JSONB).
--   4. Cota empresarial GLOBAL por (user_id, usage_date) com limite fixo = 3 e
--      fuso fixo = 'America/Bahia' (timestamps UTC), bloqueio FOR UPDATE e
--      idempotência estrita (sem role NOLOGIN nem autoestorno para authenticated).
--   5. Refinamento de RLS e Grants: remove todas as 52 policies antigas (public)
--      e recria TO authenticated com segregação viewer / analyst / admin,
--      append-only em approvals/evidences e sem DELETE em tabelas históricas.
--   6. 6 índices secundários essenciais em rtc_app.
--
-- Garantias:
--   - Atua EXCLUSIVAMENTE em rtc_app.
--   - NÃO altera migrations 000100..000400, rtc_reference, rtc_staging, auth ou visitor_*.
--   - NÃO executa DROP TABLE, TRUNCATE, DELETE ou UPDATE em massa.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. Suporte a Excel (.xlsx) e CSV (.csv) + Unicidade de linhas importadas
-- -----------------------------------------------------------------------------
ALTER TABLE rtc_app.imports
    DROP CONSTRAINT IF EXISTS imports_file_ext_check;

ALTER TABLE rtc_app.imports
    ADD CONSTRAINT imports_file_ext_check
    CHECK (file_ext IN ('xlsx', 'csv'));

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'uq_import_rows_import_row_number'
          AND connamespace = 'rtc_app'::regnamespace
    ) THEN
        ALTER TABLE rtc_app.import_rows
            ADD CONSTRAINT uq_import_rows_import_row_number
            UNIQUE (import_id, row_number);
    END IF;
END $$;

-- -----------------------------------------------------------------------------
-- 2. Produtos: unidade normalizada, exclusão lógica e finalidade compatível
-- -----------------------------------------------------------------------------
ALTER TABLE rtc_app.products
    ADD COLUMN IF NOT EXISTS unidade_medida_normalizada TEXT;

ALTER TABLE rtc_app.products
    ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE;

ALTER TABLE rtc_app.products
    DROP CONSTRAINT IF EXISTS products_finalidade_produto_check;

ALTER TABLE rtc_app.products
    ADD CONSTRAINT products_finalidade_produto_check
    CHECK (
        finalidade_produto IS NULL OR finalidade_produto IN (
            'ALIMENTACAO_HUMANA', 'ALIMENTACAO_ANIMAL', 'USO_INDUSTRIAL', 'OUTRA', 'NAO_INFORMADO',
            'alimentacao_humana', 'alimentacao_animal', 'uso_industrial', 'outra', 'nao_informada'
        )
    );

-- -----------------------------------------------------------------------------
-- 3. Reprodutibilidade histórica em analysis_products (snapshot cadastral JSONB)
-- -----------------------------------------------------------------------------
ALTER TABLE rtc_app.analysis_products
    ADD COLUMN IF NOT EXISTS product_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb;

-- -----------------------------------------------------------------------------
-- 4. Cota empresarial GLOBAL (3 análises confirmadas/usuário/dia, America/Bahia)
--    Separada do controle de visitantes (visitor_* permanece intocado).
-- -----------------------------------------------------------------------------
ALTER TABLE rtc_app.analysis_usage_daily
    ALTER COLUMN tenant_id DROP NOT NULL;

ALTER TABLE rtc_app.analysis_usage_daily
    DROP CONSTRAINT IF EXISTS analysis_usage_daily_tenant_id_user_id_usage_date_key;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'uq_analysis_usage_daily_user_date'
          AND connamespace = 'rtc_app'::regnamespace
    ) THEN
        ALTER TABLE rtc_app.analysis_usage_daily
            ADD CONSTRAINT uq_analysis_usage_daily_user_date
            UNIQUE (user_id, usage_date);
    END IF;
END $$;

ALTER TABLE rtc_app.analysis_usage_daily
    DROP CONSTRAINT IF EXISTS analysis_usage_daily_daily_limit_check;

ALTER TABLE rtc_app.analysis_usage_daily
    ADD CONSTRAINT analysis_usage_daily_daily_limit_check
    CHECK (daily_limit = 3);

ALTER TABLE rtc_app.analysis_usage_daily
    DROP CONSTRAINT IF EXISTS analysis_usage_daily_confirmed_count_check;

ALTER TABLE rtc_app.analysis_usage_daily
    ADD CONSTRAINT analysis_usage_daily_confirmed_count_check
    CHECK (confirmed_count >= 0 AND confirmed_count <= daily_limit);

CREATE TABLE IF NOT EXISTS rtc_app.analysis_quota_events (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id       UUID NOT NULL REFERENCES rtc_app.organizations(id) ON DELETE CASCADE,
    user_id         UUID NOT NULL,
    usage_date      DATE NOT NULL, -- calculado em America/Bahia
    idempotency_key TEXT NOT NULL,
    analysis_run_id UUID NOT NULL REFERENCES rtc_app.analysis_runs(id) ON DELETE RESTRICT,
    event_type      TEXT NOT NULL CHECK (event_type IN ('consume', 'refund')),
    decision        TEXT NOT NULL CHECK (decision IN ('allowed', 'blocked_limit', 'refunded')),
    reason          TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(), -- UTC
    CONSTRAINT uq_analysis_quota_events_idem
        UNIQUE (user_id, usage_date, idempotency_key, event_type)
);

-- Função auxiliar de papéis por tenant (rejeita anônimos e tenants/membros inativos)
CREATE OR REPLACE FUNCTION rtc_app.current_user_tenant_ids_by_roles(p_roles TEXT[])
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
      AND o.is_active = TRUE
      AND m.role = ANY(p_roles);
$$;

REVOKE ALL ON FUNCTION rtc_app.current_user_tenant_ids_by_roles(TEXT[]) FROM PUBLIC;

-- Consumo atômico global: 3/usuário/dia em America/Bahia, FOR UPDATE, idempotência estrita
CREATE OR REPLACE FUNCTION rtc_app.consume_pilot_daily_quota(
    p_tenant_id       UUID,
    p_idempotency_key TEXT,
    p_analysis_run_id UUID
)
RETURNS TABLE (
    allowed         BOOLEAN,
    decision        TEXT,
    usage_date      DATE,
    confirmed_count INTEGER,
    daily_limit     INTEGER
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = rtc_app, pg_temp
AS $$
#variable_conflict use_column
DECLARE
    c_daily_limit CONSTANT INTEGER := 3;
    c_timezone    CONSTANT TEXT    := 'America/Bahia';
    v_uid         UUID := auth.uid();
    v_is_anon     BOOLEAN := COALESCE((auth.jwt() ->> 'is_anonymous')::boolean, FALSE);
    v_authorized  BOOLEAN;
    v_run         rtc_app.analysis_runs%ROWTYPE;
    v_usage_date  DATE := (NOW() AT TIME ZONE c_timezone)::DATE;
    v_row         rtc_app.analysis_usage_daily%ROWTYPE;
    v_existing_ev rtc_app.analysis_quota_events%ROWTYPE;
BEGIN
    IF v_uid IS NULL OR v_is_anon THEN
        RAISE EXCEPTION 'Acesso negado: requer usuário autenticado não anônimo.' USING ERRCODE = '42501';
    END IF;

    IF p_tenant_id IS NULL OR p_analysis_run_id IS NULL OR p_idempotency_key IS NULL OR BTRIM(p_idempotency_key) = '' THEN
        RAISE EXCEPTION 'tenant_id, idempotency_key e analysis_run_id são obrigatórios.' USING ERRCODE = '22023';
    END IF;

    -- Somente admin ou analyst ativo do tenant informado pode consumir cota (viewer bloqueado)
    SELECT EXISTS (
        SELECT 1
        FROM rtc_app.organization_members m
        JOIN rtc_app.organizations o ON o.id = m.tenant_id
        WHERE m.tenant_id = p_tenant_id
          AND m.user_id = v_uid
          AND m.is_active = TRUE
          AND o.is_active = TRUE
          AND m.role IN ('admin', 'analyst')
    ) INTO v_authorized;

    IF NOT v_authorized THEN
        RAISE EXCEPTION 'Acesso negado: usuário sem permissão operacional ativa no tenant informado.' USING ERRCODE = '42501';
    END IF;

    -- Valida existência e titularidade da execução de análise
    SELECT *
    INTO v_run
    FROM rtc_app.analysis_runs ar
    WHERE ar.id = p_analysis_run_id
      AND ar.tenant_id = p_tenant_id
      AND ar.triggered_by = v_uid;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'analysis_run_id inválido ou não pertence ao tenant/usuário autenticado.' USING ERRCODE = '42501';
    END IF;

    -- Garante linha global do usuário na data operacional (America/Bahia)
    INSERT INTO rtc_app.analysis_usage_daily (tenant_id, user_id, usage_date, confirmed_count, daily_limit)
    VALUES (p_tenant_id, v_uid, v_usage_date, 0, c_daily_limit)
    ON CONFLICT ON CONSTRAINT uq_analysis_usage_daily_user_date DO NOTHING;

    -- Lock exclusivo por (user_id, usage_date): serializa concorrência mesmo entre tenants distintos
    SELECT *
    INTO v_row
    FROM rtc_app.analysis_usage_daily u
    WHERE u.user_id = v_uid
      AND u.usage_date = v_usage_date
    FOR UPDATE;

    -- Idempotência estrita: exige mesmo tenant_id e mesmo analysis_run_id
    SELECT *
    INTO v_existing_ev
    FROM rtc_app.analysis_quota_events e
    WHERE e.user_id = v_uid
      AND e.usage_date = v_usage_date
      AND e.idempotency_key = p_idempotency_key
      AND e.event_type = 'consume';

    IF FOUND THEN
        IF v_existing_ev.tenant_id IS DISTINCT FROM p_tenant_id
           OR v_existing_ev.analysis_run_id IS DISTINCT FROM p_analysis_run_id THEN
            RAISE EXCEPTION 'Chave de idempotência "%" já utilizada para outro tenant ou outra análise.', p_idempotency_key
                USING ERRCODE = '23505';
        END IF;

        RETURN QUERY SELECT
            (v_existing_ev.decision = 'allowed'),
            'idempotent_replay'::TEXT,
            v_usage_date,
            v_row.confirmed_count,
            v_row.daily_limit;
        RETURN;
    END IF;

    IF v_run.status IS DISTINCT FROM 'queued' THEN
        RAISE EXCEPTION 'Consumo negado: análise % está em status "%" (exigido "queued").',
            p_analysis_run_id, COALESCE(v_run.status, '<NULL>')
            USING ERRCODE = '22023';
    END IF;

    IF v_row.confirmed_count >= c_daily_limit THEN
        INSERT INTO rtc_app.analysis_quota_events (
            tenant_id, user_id, usage_date, idempotency_key, analysis_run_id, event_type, decision, reason
        ) VALUES (
            p_tenant_id, v_uid, v_usage_date, p_idempotency_key, p_analysis_run_id,
            'consume', 'blocked_limit', 'Limite diário global de 3 análises por usuário atingido'
        )
        ON CONFLICT DO NOTHING;

        RETURN QUERY SELECT
            FALSE,
            'blocked_limit'::TEXT,
            v_usage_date,
            v_row.confirmed_count,
            v_row.daily_limit;
        RETURN;
    END IF;

    UPDATE rtc_app.analysis_usage_daily u
    SET confirmed_count = u.confirmed_count + 1,
        tenant_id = p_tenant_id,
        updated_at = NOW()
    WHERE u.id = v_row.id
    RETURNING * INTO v_row;

    INSERT INTO rtc_app.analysis_quota_events (
        tenant_id, user_id, usage_date, idempotency_key, analysis_run_id, event_type, decision, reason
    ) VALUES (
        p_tenant_id, v_uid, v_usage_date, p_idempotency_key, p_analysis_run_id,
        'consume', 'allowed', 'Análise confirmada iniciada'
    );

    RETURN QUERY SELECT
        TRUE,
        'allowed'::TEXT,
        v_usage_date,
        v_row.confirmed_count,
        v_row.daily_limit;
END;
$$;

REVOKE ALL ON FUNCTION rtc_app.consume_pilot_daily_quota(UUID, TEXT, UUID) FROM PUBLIC;

-- -----------------------------------------------------------------------------
-- 5. Refinamento de RLS e Grants em rtc_app (segregação viewer / analyst / admin)
--    Remove TODAS as 52 policies operacionais antigas e recria TO authenticated.
-- -----------------------------------------------------------------------------
ALTER TABLE rtc_app.analysis_quota_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE rtc_app.analysis_quota_events FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS organizations_tenant_select ON rtc_app.organizations;
DROP POLICY IF EXISTS organizations_tenant_update ON rtc_app.organizations;
DROP POLICY IF EXISTS members_tenant_select ON rtc_app.organization_members;
DROP POLICY IF EXISTS members_tenant_insert ON rtc_app.organization_members;
DROP POLICY IF EXISTS members_tenant_update ON rtc_app.organization_members;
DROP POLICY IF EXISTS usage_daily_tenant_select ON rtc_app.analysis_usage_daily;
DROP POLICY IF EXISTS usage_daily_self_select ON rtc_app.analysis_usage_daily;
DROP POLICY IF EXISTS analysis_quota_events_self_select ON rtc_app.analysis_quota_events;
DROP POLICY IF EXISTS audit_events_tenant_select ON rtc_app.audit_events;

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
        EXECUTE format('DROP POLICY IF EXISTS %I ON rtc_app.%I', tbl || '_tenant_select', tbl);
        EXECUTE format('DROP POLICY IF EXISTS %I ON rtc_app.%I', tbl || '_tenant_insert', tbl);
        EXECUTE format('DROP POLICY IF EXISTS %I ON rtc_app.%I', tbl || '_tenant_update', tbl);
        EXECUTE format('DROP POLICY IF EXISTS %I ON rtc_app.%I', tbl || '_tenant_delete', tbl);
    END LOOP;
END $$;

-- organizations: SELECT (todos os membros); UPDATE (apenas admin)
CREATE POLICY organizations_tenant_select ON rtc_app.organizations
    FOR SELECT TO authenticated
    USING (id IN (SELECT rtc_app.current_user_tenant_ids()));

CREATE POLICY organizations_tenant_update ON rtc_app.organizations
    FOR UPDATE TO authenticated
    USING (id IN (SELECT rtc_app.current_user_tenant_ids_by_roles(ARRAY['admin'])))
    WITH CHECK (id IN (SELECT rtc_app.current_user_tenant_ids_by_roles(ARRAY['admin'])));

-- organization_members: SELECT (todos); INSERT/UPDATE (apenas admin; sem DELETE)
CREATE POLICY members_tenant_select ON rtc_app.organization_members
    FOR SELECT TO authenticated
    USING (tenant_id IN (SELECT rtc_app.current_user_tenant_ids()));

CREATE POLICY members_tenant_insert ON rtc_app.organization_members
    FOR INSERT TO authenticated
    WITH CHECK (tenant_id IN (SELECT rtc_app.current_user_tenant_ids_by_roles(ARRAY['admin'])));

CREATE POLICY members_tenant_update ON rtc_app.organization_members
    FOR UPDATE TO authenticated
    USING (tenant_id IN (SELECT rtc_app.current_user_tenant_ids_by_roles(ARRAY['admin'])))
    WITH CHECK (tenant_id IN (SELECT rtc_app.current_user_tenant_ids_by_roles(ARRAY['admin'])));

-- establishments: SELECT (todos); INSERT/UPDATE (apenas admin; sem DELETE)
CREATE POLICY establishments_tenant_select ON rtc_app.establishments
    FOR SELECT TO authenticated
    USING (tenant_id IN (SELECT rtc_app.current_user_tenant_ids()));

CREATE POLICY establishments_tenant_insert ON rtc_app.establishments
    FOR INSERT TO authenticated
    WITH CHECK (tenant_id IN (SELECT rtc_app.current_user_tenant_ids_by_roles(ARRAY['admin'])));

CREATE POLICY establishments_tenant_update ON rtc_app.establishments
    FOR UPDATE TO authenticated
    USING (tenant_id IN (SELECT rtc_app.current_user_tenant_ids_by_roles(ARRAY['admin'])))
    WITH CHECK (tenant_id IN (SELECT rtc_app.current_user_tenant_ids_by_roles(ARRAY['admin'])));

-- product_attributes: SELECT (todos); INSERT/UPDATE (admin, analyst); DELETE (apenas admin)
CREATE POLICY product_attributes_tenant_select ON rtc_app.product_attributes
    FOR SELECT TO authenticated
    USING (tenant_id IN (SELECT rtc_app.current_user_tenant_ids()));

CREATE POLICY product_attributes_tenant_insert ON rtc_app.product_attributes
    FOR INSERT TO authenticated
    WITH CHECK (tenant_id IN (SELECT rtc_app.current_user_tenant_ids_by_roles(ARRAY['admin', 'analyst'])));

CREATE POLICY product_attributes_tenant_update ON rtc_app.product_attributes
    FOR UPDATE TO authenticated
    USING (tenant_id IN (SELECT rtc_app.current_user_tenant_ids_by_roles(ARRAY['admin', 'analyst'])))
    WITH CHECK (tenant_id IN (SELECT rtc_app.current_user_tenant_ids_by_roles(ARRAY['admin', 'analyst'])));

CREATE POLICY product_attributes_tenant_delete ON rtc_app.product_attributes
    FOR DELETE TO authenticated
    USING (tenant_id IN (SELECT rtc_app.current_user_tenant_ids_by_roles(ARRAY['admin'])));

-- Tabelas de trabalho operacional: SELECT (todos); INSERT/UPDATE (admin, analyst); SEM DELETE
DO $$
DECLARE
    tbl TEXT;
BEGIN
    FOREACH tbl IN ARRAY ARRAY[
        'products', 'imports', 'import_rows', 'analysis_runs',
        'analysis_products', 'analysis_operations', 'pendencies', 'exports'
    ]
    LOOP
        EXECUTE format(
            'CREATE POLICY %I ON rtc_app.%I FOR SELECT TO authenticated USING (tenant_id IN (SELECT rtc_app.current_user_tenant_ids()))',
            tbl || '_tenant_select', tbl
        );
        EXECUTE format(
            'CREATE POLICY %I ON rtc_app.%I FOR INSERT TO authenticated WITH CHECK (tenant_id IN (SELECT rtc_app.current_user_tenant_ids_by_roles(ARRAY[''admin'', ''analyst''])))',
            tbl || '_tenant_insert', tbl
        );
        EXECUTE format(
            'CREATE POLICY %I ON rtc_app.%I FOR UPDATE TO authenticated USING (tenant_id IN (SELECT rtc_app.current_user_tenant_ids_by_roles(ARRAY[''admin'', ''analyst'']))) WITH CHECK (tenant_id IN (SELECT rtc_app.current_user_tenant_ids_by_roles(ARRAY[''admin'', ''analyst''])))',
            tbl || '_tenant_update', tbl
        );
    END LOOP;
END $$;

-- approvals e evidences: IMUTÁVEIS (append-only)
DO $$
DECLARE
    tbl TEXT;
BEGIN
    FOREACH tbl IN ARRAY ARRAY['approvals', 'evidences']
    LOOP
        EXECUTE format(
            'CREATE POLICY %I ON rtc_app.%I FOR SELECT TO authenticated USING (tenant_id IN (SELECT rtc_app.current_user_tenant_ids()))',
            tbl || '_tenant_select', tbl
        );
        EXECUTE format(
            'CREATE POLICY %I ON rtc_app.%I FOR INSERT TO authenticated WITH CHECK (tenant_id IN (SELECT rtc_app.current_user_tenant_ids_by_roles(ARRAY[''admin'', ''analyst''])))',
            tbl || '_tenant_insert', tbl
        );
    END LOOP;
END $$;

-- Cotas e auditoria: somente leitura filtrada
CREATE POLICY usage_daily_self_select ON rtc_app.analysis_usage_daily
    FOR SELECT TO authenticated
    USING (
        user_id = auth.uid()
        AND rtc_app.is_active_rtc_user()
    );

CREATE POLICY analysis_quota_events_self_select ON rtc_app.analysis_quota_events
    FOR SELECT TO authenticated
    USING (
        user_id = auth.uid()
        AND tenant_id IN (SELECT rtc_app.current_user_tenant_ids())
    );

CREATE POLICY audit_events_tenant_select ON rtc_app.audit_events
    FOR SELECT TO authenticated
    USING (tenant_id IN (SELECT rtc_app.current_user_tenant_ids()));

-- Grants mínimos alinhados à matriz
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
        REVOKE ALL ON rtc_app.analysis_quota_events FROM anon;
        REVOKE ALL ON FUNCTION rtc_app.current_user_tenant_ids_by_roles(TEXT[]) FROM anon;
        REVOKE ALL ON FUNCTION rtc_app.consume_pilot_daily_quota(UUID, TEXT, UUID) FROM anon;
    END IF;

    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
        REVOKE INSERT, DELETE ON rtc_app.organizations FROM authenticated;
        REVOKE DELETE ON rtc_app.organization_members FROM authenticated;
        GRANT UPDATE ON rtc_app.organizations TO authenticated;
        GRANT INSERT, UPDATE ON rtc_app.organization_members TO authenticated;

        REVOKE DELETE ON
            rtc_app.establishments,
            rtc_app.products,
            rtc_app.imports,
            rtc_app.import_rows,
            rtc_app.analysis_runs,
            rtc_app.analysis_products,
            rtc_app.analysis_operations,
            rtc_app.pendencies,
            rtc_app.exports
        FROM authenticated;

        REVOKE UPDATE, DELETE ON
            rtc_app.approvals,
            rtc_app.evidences
        FROM authenticated;

        REVOKE INSERT, UPDATE, DELETE ON
            rtc_app.analysis_usage_daily,
            rtc_app.analysis_quota_events,
            rtc_app.audit_events
        FROM authenticated;

        GRANT SELECT ON rtc_app.analysis_quota_events TO authenticated;
        GRANT EXECUTE ON FUNCTION rtc_app.current_user_tenant_ids_by_roles(TEXT[]) TO authenticated;
        GRANT EXECUTE ON FUNCTION rtc_app.consume_pilot_daily_quota(UUID, TEXT, UUID) TO authenticated;
    END IF;
END $$;

-- -----------------------------------------------------------------------------
-- 6. 6 Índices secundários essenciais para o MVP (Etapa 7+)
-- -----------------------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_products_tenant_ncm
    ON rtc_app.products (tenant_id, ncm_normalizado);

CREATE INDEX IF NOT EXISTS idx_imports_tenant_created
    ON rtc_app.imports (tenant_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_import_rows_tenant_import
    ON rtc_app.import_rows (tenant_id, import_id);

CREATE INDEX IF NOT EXISTS idx_analysis_runs_tenant_started
    ON rtc_app.analysis_runs (tenant_id, started_at DESC);

CREATE INDEX IF NOT EXISTS idx_analysis_products_run
    ON rtc_app.analysis_products (analysis_run_id);

CREATE INDEX IF NOT EXISTS idx_pendencies_run_status
    ON rtc_app.pendencies (analysis_run_id, status);
