-- =============================================================================
-- PROPOSTA — NÃO APLICADA — AGUARDANDO APROVAÇÃO
-- =============================================================================
-- Etapa 6.1 (Revisão 3 — Final) — Correções Pontuais do Modelo Operacional
-- Destino futuro (SOMENTE após aprovação explícita):
--   supabase/migrations/<TIMESTAMP>_operational_model_hardening_6_1.sql
--
-- Pré-condição de provisionamento de role de backend:
--   A role técnica dedicada `rtc_backend_mvp` (NOLOGIN/menor privilégio, sem
--   SUPERUSER e sem BYPASSRLS, nunca utilizada no navegador) ainda NÃO existe
--   no PostgreSQL local. Os GRANTs a `rtc_backend_mvp` abaixo são aplicados
--   condicionalmente via IF EXISTS e devem ser executados após (ou junto ao)
--   provisionamento controlado da role em ambiente local/servidor.
--
-- Escopo estrito e garantias:
--   - Atua EXCLUSIVAMENTE no schema rtc_app.
--   - NÃO altera as 4 migrations anteriores (000100 a 000400).
--   - NÃO altera rtc_reference, rtc_staging, auth, public ou outros schemas.
--   - NÃO modifica o controle/limite de visitantes (visitor_*).
--   - NÃO executa DROP TABLE, TRUNCATE ou DELETE em dados existentes.
--   - NÃO executa UPDATE em massa nos registros existentes.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. Função genérica de atualização automática de updated_at (UTC)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION rtc_app.set_updated_at_utc()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at := NOW();
    RETURN NEW;
END;
$$;

REVOKE ALL ON FUNCTION rtc_app.set_updated_at_utc() FROM PUBLIC;

DROP TRIGGER IF EXISTS trg_organizations_set_updated_at ON rtc_app.organizations;
CREATE TRIGGER trg_organizations_set_updated_at
    BEFORE UPDATE ON rtc_app.organizations
    FOR EACH ROW
    EXECUTE FUNCTION rtc_app.set_updated_at_utc();

DROP TRIGGER IF EXISTS trg_products_set_updated_at ON rtc_app.products;
CREATE TRIGGER trg_products_set_updated_at
    BEFORE UPDATE ON rtc_app.products
    FOR EACH ROW
    EXECUTE FUNCTION rtc_app.set_updated_at_utc();

DROP TRIGGER IF EXISTS trg_analysis_usage_daily_set_updated_at ON rtc_app.analysis_usage_daily;
CREATE TRIGGER trg_analysis_usage_daily_set_updated_at
    BEFORE UPDATE ON rtc_app.analysis_usage_daily
    FOR EACH ROW
    EXECUTE FUNCTION rtc_app.set_updated_at_utc();

-- -----------------------------------------------------------------------------
-- 2. Suporte a Excel (.xlsx) e CSV (.csv) + Integridade de importações
--    Constraint real verificada no catálogo: rtc_app.imports_file_ext_check
--    Pré-condição verificada: 0 linhas / 0 duplicidades em rtc_app.import_rows
-- -----------------------------------------------------------------------------
ALTER TABLE rtc_app.imports
    DROP CONSTRAINT IF EXISTS imports_file_ext_check;

ALTER TABLE rtc_app.imports
    ADD CONSTRAINT imports_file_ext_check
    CHECK (file_ext IN ('xlsx', 'csv'));

ALTER TABLE rtc_app.import_rows
    ADD CONSTRAINT uq_import_rows_import_row_number
    UNIQUE (import_id, row_number);

-- -----------------------------------------------------------------------------
-- 3. Normalização de produtos (unidade de medida, exclusão lógica e finalidade)
--    Constraint real verificada: rtc_app.products_finalidade_produto_check
--    Sem UPDATE em massa: aceita valores canônicos do motor (UPPER) e mantém
--    compatibilidade retroativa com literais legados em minúsculas.
-- -----------------------------------------------------------------------------
ALTER TABLE rtc_app.products
    ADD COLUMN IF NOT EXISTS unidade_medida_normalizada TEXT;

ALTER TABLE rtc_app.products
    ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE;

ALTER TABLE rtc_app.products
    ADD CONSTRAINT uq_products_tenant_id_id UNIQUE (tenant_id, id);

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

-- Normalizador estrito: converte apenas valores canônicos e legados conhecidos;
-- rejeita explicitamente qualquer valor desconhecido (ERRCODE 22023).
CREATE OR REPLACE FUNCTION rtc_app.normalize_finalidade_produto(p_raw TEXT)
RETURNS TEXT
LANGUAGE plpgsql
IMMUTABLE
AS $$
DECLARE
    v_clean TEXT;
BEGIN
    IF p_raw IS NULL OR BTRIM(p_raw) = '' THEN
        RETURN NULL;
    END IF;

    v_clean := UPPER(BTRIM(p_raw));

    CASE v_clean
        WHEN 'ALIMENTACAO_HUMANA', 'ALIMENTAÇÃO_HUMANA' THEN
            RETURN 'ALIMENTACAO_HUMANA';
        WHEN 'ALIMENTACAO_ANIMAL', 'ALIMENTAÇÃO_ANIMAL' THEN
            RETURN 'ALIMENTACAO_ANIMAL';
        WHEN 'USO_INDUSTRIAL' THEN
            RETURN 'USO_INDUSTRIAL';
        WHEN 'OUTRA' THEN
            RETURN 'OUTRA';
        WHEN 'NAO_INFORMADO', 'NAO_INFORMADA', 'NÃO_INFORMADO', 'NÃO_INFORMADA' THEN
            RETURN 'NAO_INFORMADO';
        ELSE
            RAISE EXCEPTION 'Valor inválido para finalidade_produto: "%". Valores aceitos: ALIMENTACAO_HUMANA, ALIMENTACAO_ANIMAL, USO_INDUSTRIAL, OUTRA, NAO_INFORMADO.', p_raw
                USING ERRCODE = '22023';
    END CASE;
END;
$$;

REVOKE ALL ON FUNCTION rtc_app.normalize_finalidade_produto(TEXT) FROM PUBLIC;

-- -----------------------------------------------------------------------------
-- 4. Histórico cadastral de produtos (rtc_app.product_versions — append-only)
--    - FK composta (tenant_id, product_id) com ON DELETE RESTRICT.
--    - FK composta em analysis_products (tenant_id, product_id, product_version_id).
--    - Snapshot inicial não destrutivo (v1) para os 34 produtos existentes.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS rtc_app.product_versions (
    id                         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id                  UUID NOT NULL REFERENCES rtc_app.organizations(id) ON DELETE RESTRICT,
    product_id                 UUID NOT NULL,
    version_number             INTEGER NOT NULL CHECK (version_number > 0),
    establishment_id           UUID REFERENCES rtc_app.establishments(id),
    cod_produto_original       TEXT NOT NULL,
    descricao_original         TEXT NOT NULL,
    descricao_normalizada      TEXT,
    ncm_original               TEXT,
    ncm_normalizado            TEXT,
    cest_original              TEXT,
    gtin_ean_original          TEXT,
    unidade_medida_original    TEXT,
    unidade_medida_normalizada TEXT,
    categoria                  TEXT,
    marca                      TEXT,
    origem_produto             TEXT,
    finalidade_produto         TEXT,
    is_active                  BOOLEAN NOT NULL DEFAULT TRUE,
    change_source              TEXT NOT NULL DEFAULT 'product_write'
                               CHECK (change_source IN ('import', 'manual_update', 'pendency_answer', 'product_write', 'system_migration')),
    changed_by                 UUID,
    created_at                 TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_product_versions_prod_ver UNIQUE (product_id, version_number),
    CONSTRAINT uq_product_versions_tenant_prod_id UNIQUE (tenant_id, product_id, id),
    CONSTRAINT fk_product_versions_tenant_product
        FOREIGN KEY (tenant_id, product_id)
        REFERENCES rtc_app.products (tenant_id, id)
        ON DELETE RESTRICT
);

-- Snapshot inicial não destrutivo (v1) para produtos já existentes (34 no banco local)
INSERT INTO rtc_app.product_versions (
    tenant_id, product_id, version_number, establishment_id,
    cod_produto_original, descricao_original, descricao_normalizada,
    ncm_original, ncm_normalizado, cest_original, gtin_ean_original,
    unidade_medida_original, unidade_medida_normalizada,
    categoria, marca, origem_produto, finalidade_produto,
    is_active, change_source, changed_by
)
SELECT
    p.tenant_id, p.id, 1, p.establishment_id,
    p.cod_produto_original, p.descricao_original, p.descricao_normalizada,
    p.ncm_original, p.ncm_normalizado, p.cest_original, p.gtin_ean_original,
    p.unidade_medida_original, p.unidade_medida_normalizada,
    p.categoria, p.marca, p.origem_produto, p.finalidade_produto,
    p.is_active, 'system_migration', NULL
FROM rtc_app.products p
WHERE NOT EXISTS (
    SELECT 1 FROM rtc_app.product_versions pv WHERE pv.product_id = p.id
);

-- Pré-condição verificada no banco local: rtc_app.analysis_products possui 0 linhas.
ALTER TABLE rtc_app.analysis_products
    ADD COLUMN IF NOT EXISTS product_version_id UUID NOT NULL;

ALTER TABLE rtc_app.analysis_products
    ADD CONSTRAINT fk_analysis_products_tenant_prod_ver
    FOREIGN KEY (tenant_id, product_id, product_version_id)
    REFERENCES rtc_app.product_versions (tenant_id, product_id, id)
    ON DELETE RESTRICT;

CREATE OR REPLACE FUNCTION rtc_app.capture_product_version()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = rtc_app, pg_temp
AS $$
DECLARE
    v_next_version INTEGER;
    v_source       TEXT;
    v_changed      BOOLEAN;
BEGIN
    IF TG_OP = 'UPDATE' THEN
        v_changed := (
            OLD.establishment_id IS DISTINCT FROM NEW.establishment_id OR
            OLD.cod_produto_original IS DISTINCT FROM NEW.cod_produto_original OR
            OLD.descricao_original IS DISTINCT FROM NEW.descricao_original OR
            OLD.descricao_normalizada IS DISTINCT FROM NEW.descricao_normalizada OR
            OLD.ncm_original IS DISTINCT FROM NEW.ncm_original OR
            OLD.ncm_normalizado IS DISTINCT FROM NEW.ncm_normalizado OR
            OLD.cest_original IS DISTINCT FROM NEW.cest_original OR
            OLD.gtin_ean_original IS DISTINCT FROM NEW.gtin_ean_original OR
            OLD.unidade_medida_original IS DISTINCT FROM NEW.unidade_medida_original OR
            OLD.unidade_medida_normalizada IS DISTINCT FROM NEW.unidade_medida_normalizada OR
            OLD.categoria IS DISTINCT FROM NEW.categoria OR
            OLD.marca IS DISTINCT FROM NEW.marca OR
            OLD.origem_produto IS DISTINCT FROM NEW.origem_produto OR
            OLD.finalidade_produto IS DISTINCT FROM NEW.finalidade_produto OR
            OLD.is_active IS DISTINCT FROM NEW.is_active
        );
        IF NOT v_changed THEN
            RETURN NEW;
        END IF;
    END IF;

    PERFORM 1 FROM rtc_app.products WHERE id = NEW.id FOR UPDATE;

    SELECT COALESCE(MAX(version_number), 0) + 1
    INTO v_next_version
    FROM rtc_app.product_versions
    WHERE product_id = NEW.id;

    v_source := COALESCE(NULLIF(current_setting('rtc.change_source', TRUE), ''), 'product_write');
    IF v_source NOT IN ('import', 'manual_update', 'pendency_answer', 'product_write', 'system_migration') THEN
        v_source := 'product_write';
    END IF;

    INSERT INTO rtc_app.product_versions (
        tenant_id, product_id, version_number, establishment_id,
        cod_produto_original, descricao_original, descricao_normalizada,
        ncm_original, ncm_normalizado, cest_original, gtin_ean_original,
        unidade_medida_original, unidade_medida_normalizada,
        categoria, marca, origem_produto, finalidade_produto,
        is_active, change_source, changed_by
    ) VALUES (
        NEW.tenant_id, NEW.id, v_next_version, NEW.establishment_id,
        NEW.cod_produto_original, NEW.descricao_original, NEW.descricao_normalizada,
        NEW.ncm_original, NEW.ncm_normalizado, NEW.cest_original, NEW.gtin_ean_original,
        NEW.unidade_medida_original, NEW.unidade_medida_normalizada,
        NEW.categoria, NEW.marca, NEW.origem_produto, NEW.finalidade_produto,
        NEW.is_active, v_source, auth.uid()
    );

    RETURN NEW;
END;
$$;

REVOKE ALL ON FUNCTION rtc_app.capture_product_version() FROM PUBLIC;

DROP TRIGGER IF EXISTS trg_products_capture_version ON rtc_app.products;
CREATE TRIGGER trg_products_capture_version
    AFTER INSERT OR UPDATE ON rtc_app.products
    FOR EACH ROW
    EXECUTE FUNCTION rtc_app.capture_product_version();

-- -----------------------------------------------------------------------------
-- 5. Proteção de status e transições confiáveis em rtc_app.analysis_runs
--    Colunas reais verificadas: id, tenant_id, import_id, triggered_by,
--    idempotency_key, reference_release_id, reference_date, status, ai_enabled,
--    ai_model, calculator_enabled, summary_metrics, started_at, finished_at.
--    - authenticated NÃO pode atualizar `status` (UPDATE restrito por coluna).
--    - Transições de estado ocorrem EXCLUSIVAMENTE via
--      rtc_app.transition_analysis_run_status(...) concedida a rtc_backend_mvp.
-- -----------------------------------------------------------------------------
ALTER TABLE rtc_app.analysis_runs
    ADD COLUMN IF NOT EXISTS failure_code TEXT;

ALTER TABLE rtc_app.analysis_runs
    ADD COLUMN IF NOT EXISTS failure_recorded_at TIMESTAMPTZ;

ALTER TABLE rtc_app.analysis_runs
    ADD COLUMN IF NOT EXISTS failure_verified_by_backend BOOLEAN NOT NULL DEFAULT FALSE;

CREATE OR REPLACE FUNCTION rtc_app.transition_analysis_run_status(
    p_analysis_run_id UUID,
    p_new_status      TEXT,
    p_summary_metrics JSONB DEFAULT NULL,
    p_failure_code    TEXT DEFAULT NULL
)
RETURNS TABLE (
    analysis_run_id             UUID,
    old_status                  TEXT,
    new_status                  TEXT,
    finished_at                 TIMESTAMPTZ,
    failure_verified_by_backend BOOLEAN
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = rtc_app, pg_temp
AS $$
#variable_conflict use_column
DECLARE
    v_run        rtc_app.analysis_runs%ROWTYPE;
    v_valid_move BOOLEAN := FALSE;
    v_fin_at     TIMESTAMPTZ;
    v_fail_flag  BOOLEAN := FALSE;
    v_fail_at    TIMESTAMPTZ := NULL;
    v_fail_code  TEXT := NULL;
BEGIN
    IF p_analysis_run_id IS NULL THEN
        RAISE EXCEPTION 'analysis_run_id obrigatório para transição de status.' USING ERRCODE = '22023';
    END IF;

    IF p_new_status IS NULL OR p_new_status NOT IN ('running', 'completed', 'failed') THEN
        RAISE EXCEPTION 'Status de destino inválido: "%".', COALESCE(p_new_status, '<NULL>') USING ERRCODE = '22023';
    END IF;

    SELECT *
    INTO v_run
    FROM rtc_app.analysis_runs ar
    WHERE ar.id = p_analysis_run_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Análise % não encontrada.', p_analysis_run_id USING ERRCODE = 'P0002';
    END IF;

    -- Máquina de estados estrita: apenas transições válidas do fluxo de execução
    IF v_run.status = 'queued' AND p_new_status IN ('running', 'failed') THEN
        v_valid_move := TRUE;
    ELSIF v_run.status = 'running' AND p_new_status IN ('completed', 'failed') THEN
        v_valid_move := TRUE;
    END IF;

    IF NOT v_valid_move THEN
        RAISE EXCEPTION 'Transição de status proibida para análise %: "%" -> "%".',
            p_analysis_run_id, COALESCE(v_run.status, '<NULL>'), p_new_status
            USING ERRCODE = '22023';
    END IF;

    IF p_new_status = 'completed' THEN
        v_fin_at := NOW();
    ELSIF p_new_status = 'failed' THEN
        v_fin_at := NOW();
        v_fail_flag := TRUE;
        v_fail_at := NOW();
        v_fail_code := COALESCE(NULLIF(BTRIM(p_failure_code), ''), 'technical_failure');
    ELSE
        v_fin_at := v_run.finished_at;
    END IF;

    UPDATE rtc_app.analysis_runs ar
    SET status                      = p_new_status,
        summary_metrics             = COALESCE(p_summary_metrics, ar.summary_metrics),
        finished_at                 = v_fin_at,
        failure_code                = COALESCE(v_fail_code, ar.failure_code),
        failure_recorded_at         = COALESCE(v_fail_at, ar.failure_recorded_at),
        failure_verified_by_backend = CASE WHEN p_new_status = 'failed' THEN TRUE ELSE ar.failure_verified_by_backend END
    WHERE ar.id = p_analysis_run_id;

    INSERT INTO rtc_app.audit_events (tenant_id, actor_id, event_type, metadata)
    VALUES (
        v_run.tenant_id,
        v_run.triggered_by,
        'analysis_run_status_changed',
        jsonb_build_object(
            'analysis_run_id', p_analysis_run_id,
            'old_status', v_run.status,
            'new_status', p_new_status,
            'failure_code', v_fail_code,
            'failure_verified_by_backend', v_fail_flag
        )
    );

    RETURN QUERY SELECT
        p_analysis_run_id,
        v_run.status,
        p_new_status,
        v_fin_at,
        v_fail_flag;
END;
$$;

REVOKE ALL ON FUNCTION rtc_app.transition_analysis_run_status(UUID, TEXT, JSONB, TEXT) FROM PUBLIC;

-- -----------------------------------------------------------------------------
-- 6. Controle atômico de cota empresarial GLOBAL por (user_id, usage_date)
--    - Limite fixo = 3 e fuso fixo = 'America/Bahia' (timestamps em UTC).
--    - p_analysis_run_id OBRIGATÓRIO (sem DEFAULT NULL).
--    - Idempotência estrita valida (tenant_id, analysis_run_id) correspondentes.
--    - Estorno exclusivo para rtc_backend_mvp, exigindo status = 'failed' E
--      failure_verified_by_backend = TRUE (comparação segura contra NULL).
--    - Controle de visitantes (visitor_*) permanece 100% intocado.
-- -----------------------------------------------------------------------------
ALTER TABLE rtc_app.analysis_usage_daily
    ALTER COLUMN tenant_id DROP NOT NULL;

ALTER TABLE rtc_app.analysis_usage_daily
    DROP CONSTRAINT IF EXISTS analysis_usage_daily_tenant_id_user_id_usage_date_key;

ALTER TABLE rtc_app.analysis_usage_daily
    ADD CONSTRAINT uq_analysis_usage_daily_user_date
    UNIQUE (user_id, usage_date);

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
    decision        TEXT NOT NULL CHECK (decision IN ('allowed', 'blocked_limit', 'refunded', 'refund_noop')),
    reason          TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(), -- UTC
    CONSTRAINT uq_analysis_quota_events_idem
        UNIQUE (user_id, usage_date, idempotency_key, event_type)
);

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

-- Consumo atômico: p_analysis_run_id OBRIGATÓRIO; limite = 3 e fuso = America/Bahia fixos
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

    IF p_tenant_id IS NULL THEN
        RAISE EXCEPTION 'tenant_id obrigatório para consumo de cota.' USING ERRCODE = '22023';
    END IF;

    IF p_idempotency_key IS NULL OR BTRIM(p_idempotency_key) = '' THEN
        RAISE EXCEPTION 'idempotency_key obrigatória para controle de cota.' USING ERRCODE = '22023';
    END IF;

    IF p_analysis_run_id IS NULL THEN
        RAISE EXCEPTION 'analysis_run_id obrigatório para consumo de cota.' USING ERRCODE = '22023';
    END IF;

    -- Somente admin ou analyst ativo do tenant informado pode consumir cota (viewer não)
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

    -- Idempotência estrita: verifica correspondência exata de tenant_id e analysis_run_id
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

    -- Novo consumo exige que a análise esteja no estado inicial permitido ('queued')
    IF v_run.status IS DISTINCT FROM 'queued' THEN
        RAISE EXCEPTION 'Consumo de cota negado: análise % está em status "%" (exigido "queued").',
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

-- Estorno seguro por falha técnica comprovada (EXCLUSIVO para rtc_backend_mvp;
-- SEM GRANT EXECUTE para PUBLIC, anon ou authenticated)
CREATE OR REPLACE FUNCTION rtc_app.refund_pilot_daily_quota_on_failure(
    p_analysis_run_id UUID,
    p_reason          TEXT DEFAULT 'technical_failure'
)
RETURNS TABLE (
    refunded        BOOLEAN,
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
    v_run           rtc_app.analysis_runs%ROWTYPE;
    v_consume_ev    rtc_app.analysis_quota_events%ROWTYPE;
    v_refund_exists BOOLEAN;
    v_row           rtc_app.analysis_usage_daily%ROWTYPE;
BEGIN
    IF p_analysis_run_id IS NULL THEN
        RAISE EXCEPTION 'analysis_run_id obrigatório para estorno.' USING ERRCODE = '22023';
    END IF;

    -- 1. Comparação segura contra NULL + comprovação de falha registrada pelo fluxo confiável
    SELECT *
    INTO v_run
    FROM rtc_app.analysis_runs ar
    WHERE ar.id = p_analysis_run_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Análise % não localizada para estorno.', p_analysis_run_id USING ERRCODE = 'P0002';
    END IF;

    IF v_run.status IS DISTINCT FROM 'failed' THEN
        RAISE EXCEPTION 'Estorno negado: análise % possui status "%" (exigido "failed").',
            p_analysis_run_id, COALESCE(v_run.status, '<NULL>')
            USING ERRCODE = '42501';
    END IF;

    IF v_run.failure_verified_by_backend IS DISTINCT FROM TRUE THEN
        RAISE EXCEPTION 'Estorno negado: falha da análise % não foi registrada pelo fluxo confiável do backend.',
            p_analysis_run_id
            USING ERRCODE = '42501';
    END IF;

    -- 2. Localiza o evento de consumo aprovado vinculado a esta análise
    SELECT *
    INTO v_consume_ev
    FROM rtc_app.analysis_quota_events e
    WHERE e.analysis_run_id = p_analysis_run_id
      AND e.tenant_id = v_run.tenant_id
      AND e.user_id = v_run.triggered_by
      AND e.event_type = 'consume'
      AND e.decision = 'allowed'
    ORDER BY e.created_at DESC
    LIMIT 1;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Nenhum consumo de cota aprovado encontrado para analysis_run_id=%.', p_analysis_run_id
            USING ERRCODE = 'P0002';
    END IF;

    -- 3. Lock exclusivo na linha global de uso do usuário na data do consumo
    SELECT *
    INTO v_row
    FROM rtc_app.analysis_usage_daily u
    WHERE u.user_id = v_consume_ev.user_id
      AND u.usage_date = v_consume_ev.usage_date
    FOR UPDATE;

    -- 4. Idempotência do estorno: nunca estorna duas vezes a mesma análise
    SELECT EXISTS (
        SELECT 1
        FROM rtc_app.analysis_quota_events e
        WHERE e.user_id = v_consume_ev.user_id
          AND e.usage_date = v_consume_ev.usage_date
          AND e.idempotency_key = v_consume_ev.idempotency_key
          AND e.event_type = 'refund'
    ) INTO v_refund_exists;

    IF v_refund_exists THEN
        RETURN QUERY SELECT
            FALSE,
            'idempotent_replay'::TEXT,
            v_consume_ev.usage_date,
            v_row.confirmed_count,
            v_row.daily_limit;
        RETURN;
    END IF;

    UPDATE rtc_app.analysis_usage_daily u
    SET confirmed_count = GREATEST(u.confirmed_count - 1, 0),
        updated_at = NOW()
    WHERE u.id = v_row.id
    RETURNING * INTO v_row;

    INSERT INTO rtc_app.analysis_quota_events (
        tenant_id, user_id, usage_date, idempotency_key, analysis_run_id, event_type, decision, reason
    ) VALUES (
        v_consume_ev.tenant_id, v_consume_ev.user_id, v_consume_ev.usage_date,
        v_consume_ev.idempotency_key, p_analysis_run_id,
        'refund', 'refunded', COALESCE(NULLIF(BTRIM(p_reason), ''), 'technical_failure')
    );

    -- 5. Trilha de auditoria do estorno
    INSERT INTO rtc_app.audit_events (tenant_id, actor_id, event_type, metadata)
    VALUES (
        v_consume_ev.tenant_id,
        v_consume_ev.user_id,
        'pilot_quota_refunded',
        jsonb_build_object(
            'analysis_run_id', p_analysis_run_id,
            'idempotency_key', v_consume_ev.idempotency_key,
            'usage_date', v_consume_ev.usage_date,
            'reason', COALESCE(NULLIF(BTRIM(p_reason), ''), 'technical_failure')
        )
    );

    RETURN QUERY SELECT
        TRUE,
        'refunded'::TEXT,
        v_consume_ev.usage_date,
        v_row.confirmed_count,
        v_row.daily_limit;
END;
$$;

REVOKE ALL ON FUNCTION rtc_app.refund_pilot_daily_quota_on_failure(UUID, TEXT) FROM PUBLIC;

-- -----------------------------------------------------------------------------
-- 7. Refinamento Completo de RLS e Grants em rtc_app
--    - Remove TODAS as 52 policies operacionais antigas (nomes reais verificados).
--    - Recria explicitamente com TO authenticated.
--    - Alinha grants por tabela e por coluna (analysis_runs) à matriz final.
--    - Concede EXECUTE das funções de backend exclusivamente a rtc_backend_mvp.
-- -----------------------------------------------------------------------------
ALTER TABLE rtc_app.product_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE rtc_app.product_versions FORCE ROW LEVEL SECURITY;

ALTER TABLE rtc_app.analysis_quota_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE rtc_app.analysis_quota_events FORCE ROW LEVEL SECURITY;

-- 7.1 Limpeza explícita de todas as 52 policies operacionais antigas
DROP POLICY IF EXISTS organizations_tenant_select ON rtc_app.organizations;
DROP POLICY IF EXISTS organizations_tenant_update ON rtc_app.organizations;

DROP POLICY IF EXISTS members_tenant_select ON rtc_app.organization_members;
DROP POLICY IF EXISTS members_tenant_insert ON rtc_app.organization_members;
DROP POLICY IF EXISTS members_tenant_update ON rtc_app.organization_members;

DROP POLICY IF EXISTS usage_daily_tenant_select ON rtc_app.analysis_usage_daily;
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

-- 7.2 Recriação explícita das policies TO authenticated

-- organizations: SELECT (todos os membros); UPDATE (apenas admin do próprio tenant)
CREATE POLICY organizations_tenant_select ON rtc_app.organizations
    FOR SELECT TO authenticated
    USING (id IN (SELECT rtc_app.current_user_tenant_ids()));

CREATE POLICY organizations_tenant_update ON rtc_app.organizations
    FOR UPDATE TO authenticated
    USING (id IN (SELECT rtc_app.current_user_tenant_ids_by_roles(ARRAY['admin'])))
    WITH CHECK (id IN (SELECT rtc_app.current_user_tenant_ids_by_roles(ARRAY['admin'])));

-- organization_members: SELECT (membros ativos); INSERT/UPDATE (apenas admin; sem DELETE)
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

-- establishments: SELECT (membros ativos); INSERT/UPDATE (apenas admin; sem DELETE)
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

-- products: SELECT (todos); INSERT/UPDATE (admin, analyst); SEM DELETE (exclusão lógica)
CREATE POLICY products_tenant_select ON rtc_app.products
    FOR SELECT TO authenticated
    USING (tenant_id IN (SELECT rtc_app.current_user_tenant_ids()));

CREATE POLICY products_tenant_insert ON rtc_app.products
    FOR INSERT TO authenticated
    WITH CHECK (tenant_id IN (SELECT rtc_app.current_user_tenant_ids_by_roles(ARRAY['admin', 'analyst'])));

CREATE POLICY products_tenant_update ON rtc_app.products
    FOR UPDATE TO authenticated
    USING (tenant_id IN (SELECT rtc_app.current_user_tenant_ids_by_roles(ARRAY['admin', 'analyst'])))
    WITH CHECK (tenant_id IN (SELECT rtc_app.current_user_tenant_ids_by_roles(ARRAY['admin', 'analyst'])));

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

-- analysis_runs: INSERT exige status = 'queued', triggered_by = auth.uid() e failure_verified_by_backend = FALSE;
-- UPDATE restrito por coluna (ai_enabled, ai_model, calculator_enabled) e somente enquanto status = 'queued'
CREATE POLICY analysis_runs_tenant_select ON rtc_app.analysis_runs
    FOR SELECT TO authenticated
    USING (tenant_id IN (SELECT rtc_app.current_user_tenant_ids()));

CREATE POLICY analysis_runs_tenant_insert ON rtc_app.analysis_runs
    FOR INSERT TO authenticated
    WITH CHECK (
        tenant_id IN (SELECT rtc_app.current_user_tenant_ids_by_roles(ARRAY['admin', 'analyst']))
        AND triggered_by = auth.uid()
        AND status = 'queued'
        AND failure_verified_by_backend = FALSE
    );

CREATE POLICY analysis_runs_tenant_update ON rtc_app.analysis_runs
    FOR UPDATE TO authenticated
    USING (
        tenant_id IN (SELECT rtc_app.current_user_tenant_ids_by_roles(ARRAY['admin', 'analyst']))
        AND status = 'queued'
    )
    WITH CHECK (
        tenant_id IN (SELECT rtc_app.current_user_tenant_ids_by_roles(ARRAY['admin', 'analyst']))
        AND status = 'queued'
        AND failure_verified_by_backend = FALSE
    );

-- Demais tabelas de fluxo operacional (imports, import_rows, analysis_products,
-- analysis_operations, pendencies, exports):
-- SELECT (todos); INSERT/UPDATE (admin, analyst); SEM DELETE
DO $$
DECLARE
    tbl TEXT;
BEGIN
    FOREACH tbl IN ARRAY ARRAY[
        'imports', 'import_rows', 'analysis_products',
        'analysis_operations', 'pendencies', 'exports'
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

-- product_versions: IMUTÁVEL (append-only via trigger) — somente SELECT
CREATE POLICY product_versions_tenant_select ON rtc_app.product_versions
    FOR SELECT TO authenticated
    USING (tenant_id IN (SELECT rtc_app.current_user_tenant_ids()));

-- analysis_usage_daily: leitura apenas da própria cota global (usuário ativo RTC)
CREATE POLICY usage_daily_self_select ON rtc_app.analysis_usage_daily
    FOR SELECT TO authenticated
    USING (
        user_id = auth.uid()
        AND rtc_app.is_active_rtc_user()
    );

-- analysis_quota_events: IMUTÁVEL — leitura apenas dos próprios eventos (isolamento entre usuários)
CREATE POLICY analysis_quota_events_self_select ON rtc_app.analysis_quota_events
    FOR SELECT TO authenticated
    USING (
        user_id = auth.uid()
        AND tenant_id IN (SELECT rtc_app.current_user_tenant_ids())
    );

-- audit_events: somente SELECT para membros ativos do tenant
CREATE POLICY audit_events_tenant_select ON rtc_app.audit_events
    FOR SELECT TO authenticated
    USING (tenant_id IN (SELECT rtc_app.current_user_tenant_ids()));

-- 7.3 Grants mínimos (alinhamento total de tabela, coluna e função)
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
        REVOKE ALL ON rtc_app.product_versions, rtc_app.analysis_quota_events FROM anon;
        REVOKE ALL ON FUNCTION rtc_app.current_user_tenant_ids_by_roles(TEXT[]) FROM anon;
        REVOKE ALL ON FUNCTION rtc_app.consume_pilot_daily_quota(UUID, TEXT, UUID) FROM anon;
        REVOKE ALL ON FUNCTION rtc_app.refund_pilot_daily_quota_on_failure(UUID, TEXT) FROM anon;
        REVOKE ALL ON FUNCTION rtc_app.transition_analysis_run_status(UUID, TEXT, JSONB, TEXT) FROM anon;
        REVOKE ALL ON FUNCTION rtc_app.normalize_finalidade_produto(TEXT) FROM anon;
    END IF;

    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
        -- Alinhamento explícito de organizations e organization_members
        REVOKE INSERT, DELETE ON rtc_app.organizations FROM authenticated;
        REVOKE DELETE ON rtc_app.organization_members FROM authenticated;
        GRANT UPDATE ON rtc_app.organizations TO authenticated;
        GRANT INSERT, UPDATE ON rtc_app.organization_members TO authenticated;

        -- Proteção de analysis_runs: revoga UPDATE geral e DELETE;
        -- concede UPDATE APENAS nas colunas operacionais autorizadas (nunca status!)
        REVOKE UPDATE, DELETE ON rtc_app.analysis_runs FROM authenticated;
        GRANT UPDATE (ai_enabled, ai_model, calculator_enabled) ON rtc_app.analysis_runs TO authenticated;

        -- Revoga DELETE nas demais tabelas históricas/lógicas
        REVOKE DELETE ON
            rtc_app.establishments,
            rtc_app.products,
            rtc_app.imports,
            rtc_app.import_rows,
            rtc_app.analysis_products,
            rtc_app.analysis_operations,
            rtc_app.pendencies,
            rtc_app.exports
        FROM authenticated;

        -- Revoga UPDATE e DELETE em tabelas append-only
        REVOKE UPDATE, DELETE ON
            rtc_app.approvals,
            rtc_app.evidences
        FROM authenticated;

        -- Garante somente SELECT nas tabelas sem escrita direta
        REVOKE INSERT, UPDATE, DELETE ON
            rtc_app.product_versions,
            rtc_app.analysis_usage_daily,
            rtc_app.analysis_quota_events,
            rtc_app.audit_events
        FROM authenticated;

        GRANT SELECT ON
            rtc_app.product_versions,
            rtc_app.analysis_quota_events
        TO authenticated;

        -- Funções de usuário autenticado (NUNCA transition_analysis_run_status nem refund!)
        GRANT EXECUTE ON FUNCTION rtc_app.current_user_tenant_ids_by_roles(TEXT[]) TO authenticated;
        GRANT EXECUTE ON FUNCTION rtc_app.consume_pilot_daily_quota(UUID, TEXT, UUID) TO authenticated;
        GRANT EXECUTE ON FUNCTION rtc_app.normalize_finalidade_produto(TEXT) TO authenticated;
        REVOKE EXECUTE ON FUNCTION rtc_app.transition_analysis_run_status(UUID, TEXT, JSONB, TEXT) FROM authenticated;
        REVOKE EXECUTE ON FUNCTION rtc_app.refund_pilot_daily_quota_on_failure(UUID, TEXT) FROM authenticated;
    END IF;

    -- Concessão explícita e mínima à role dedicada de backend (sem BYPASSRLS),
    -- somente após seu provisionamento controlado
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rtc_backend_mvp') THEN
        GRANT USAGE ON SCHEMA rtc_app TO rtc_backend_mvp;
        GRANT EXECUTE ON FUNCTION rtc_app.transition_analysis_run_status(UUID, TEXT, JSONB, TEXT) TO rtc_backend_mvp;
        GRANT EXECUTE ON FUNCTION rtc_app.refund_pilot_daily_quota_on_failure(UUID, TEXT) TO rtc_backend_mvp;
    END IF;
END $$;

-- -----------------------------------------------------------------------------
-- 8. Índices secundários justificados (verificados sem duplicidade com PK/UNIQUE)
-- -----------------------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_establishments_tenant
    ON rtc_app.establishments (tenant_id);

CREATE INDEX IF NOT EXISTS idx_products_tenant_ncm
    ON rtc_app.products (tenant_id, ncm_normalizado);

CREATE INDEX IF NOT EXISTS idx_products_tenant_establishment
    ON rtc_app.products (tenant_id, establishment_id);

CREATE INDEX IF NOT EXISTS idx_product_versions_tenant_prod_ver
    ON rtc_app.product_versions (tenant_id, product_id, version_number DESC);

CREATE INDEX IF NOT EXISTS idx_imports_tenant_created
    ON rtc_app.imports (tenant_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_import_rows_tenant_import
    ON rtc_app.import_rows (tenant_id, import_id);

CREATE INDEX IF NOT EXISTS idx_analysis_runs_tenant_started
    ON rtc_app.analysis_runs (tenant_id, started_at DESC);

CREATE INDEX IF NOT EXISTS idx_analysis_runs_import
    ON rtc_app.analysis_runs (import_id);

CREATE INDEX IF NOT EXISTS idx_analysis_products_run
    ON rtc_app.analysis_products (analysis_run_id);

CREATE INDEX IF NOT EXISTS idx_analysis_products_tenant_product
    ON rtc_app.analysis_products (tenant_id, product_id);

CREATE INDEX IF NOT EXISTS idx_analysis_products_version
    ON rtc_app.analysis_products (product_version_id);

CREATE INDEX IF NOT EXISTS idx_pendencies_run_status
    ON rtc_app.pendencies (analysis_run_id, status);

CREATE INDEX IF NOT EXISTS idx_evidences_analysis_product
    ON rtc_app.evidences (analysis_product_id);

CREATE INDEX IF NOT EXISTS idx_approvals_analysis_product
    ON rtc_app.approvals (analysis_product_id, decided_at DESC);

CREATE INDEX IF NOT EXISTS idx_audit_events_tenant_created
    ON rtc_app.audit_events (tenant_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_analysis_quota_events_tenant_user_date
    ON rtc_app.analysis_quota_events (tenant_id, user_id, usage_date);
