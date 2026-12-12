-- =============================================================================
-- Migration 20261202000400: Controle Atômico de Visitantes (MVP Público)
-- Suporta:
--   1. Alternativa B (Recomendada): Sessão temporária assinada pelo backend +
--      visitor_usage_daily atômico (até 2 análises/dia em America/Bahia).
--   2. Validação comparativa de Alternativa A (anônimo com autorização explícita
--      e segregada em rtc_app.anon_visitor_registry, sem acesso a dados empresariais).
-- =============================================================================

-- 1. Sessões temporárias de visitante controladas pelo backend (Alternativa B)
CREATE TABLE IF NOT EXISTS rtc_app.visitor_sessions (
    session_id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    visitor_key_hash   CHAR(64) NOT NULL,
    turnstile_verified BOOLEAN NOT NULL DEFAULT FALSE,
    issued_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at         TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '24 hours'),
    revoked_at         TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_visitor_sessions_expires
    ON rtc_app.visitor_sessions (expires_at);

-- 2. Controle diário atômico de utilização (2 análises/visitante/dia em America/Bahia)
CREATE TABLE IF NOT EXISTS rtc_app.visitor_usage_daily (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    visitor_key_hash CHAR(64) NOT NULL,
    usage_date       DATE NOT NULL, -- calculado em America/Bahia
    confirmed_count  INTEGER NOT NULL DEFAULT 0 CHECK (confirmed_count >= 0),
    daily_limit      INTEGER NOT NULL DEFAULT 2 CHECK (daily_limit > 0),
    blocked_attempts INTEGER NOT NULL DEFAULT 0 CHECK (blocked_attempts >= 0),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_visitor_usage_daily_key_date UNIQUE (visitor_key_hash, usage_date)
);

CREATE TABLE IF NOT EXISTS rtc_app.visitor_quota_events (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    visitor_key_hash CHAR(64) NOT NULL,
    usage_date       DATE NOT NULL,
    idempotency_key  TEXT NOT NULL,
    decision         TEXT NOT NULL CHECK (decision IN ('allowed', 'blocked_limit', 'idempotent_replay')),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_visitor_quota_events_idem UNIQUE (visitor_key_hash, usage_date, idempotency_key)
);

-- Função atômica com lock de linha (FOR UPDATE) para impedir ultrapassagem sob concorrência
CREATE OR REPLACE FUNCTION rtc_app.consume_visitor_daily_quota(
    p_visitor_key_hash CHAR(64),
    p_idempotency_key  TEXT,
    p_daily_limit      INTEGER DEFAULT 2,
    p_timezone         TEXT DEFAULT 'America/Bahia'
)
RETURNS TABLE (
    allowed          BOOLEAN,
    decision         TEXT,
    usage_date       DATE,
    confirmed_count  INTEGER,
    daily_limit      INTEGER,
    blocked_attempts INTEGER
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = rtc_app, pg_temp
AS $$
#variable_conflict use_column
DECLARE
    v_usage_date DATE := (NOW() AT TIME ZONE p_timezone)::DATE;
    v_row        rtc_app.visitor_usage_daily%ROWTYPE;
    v_existing   TEXT;
BEGIN
    -- Garante existência da linha do dia sem race condition
    INSERT INTO rtc_app.visitor_usage_daily (visitor_key_hash, usage_date, confirmed_count, daily_limit, blocked_attempts)
    VALUES (p_visitor_key_hash, v_usage_date, 0, p_daily_limit, 0)
    ON CONFLICT ON CONSTRAINT uq_visitor_usage_daily_key_date DO NOTHING;

    -- Lock exclusivo na linha do visitante/dia: serializa requisições simultâneas
    SELECT *
    INTO v_row
    FROM rtc_app.visitor_usage_daily u
    WHERE u.visitor_key_hash = p_visitor_key_hash
      AND u.usage_date = v_usage_date
    FOR UPDATE;

    -- Verifica idempotência da mesma requisição
    SELECT e.decision
    INTO v_existing
    FROM rtc_app.visitor_quota_events e
    WHERE e.visitor_key_hash = p_visitor_key_hash
      AND e.usage_date = v_usage_date
      AND e.idempotency_key = p_idempotency_key;

    IF v_existing IS NOT NULL THEN
        RETURN QUERY SELECT
            (v_existing = 'allowed'),
            'idempotent_replay'::TEXT,
            v_usage_date,
            v_row.confirmed_count,
            v_row.daily_limit,
            v_row.blocked_attempts;
        RETURN;
    END IF;

    IF v_row.confirmed_count >= v_row.daily_limit THEN
        UPDATE rtc_app.visitor_usage_daily u
        SET blocked_attempts = u.blocked_attempts + 1,
            updated_at = NOW()
        WHERE u.id = v_row.id
        RETURNING * INTO v_row;

        INSERT INTO rtc_app.visitor_quota_events (visitor_key_hash, usage_date, idempotency_key, decision)
        VALUES (p_visitor_key_hash, v_usage_date, p_idempotency_key, 'blocked_limit')
        ON CONFLICT DO NOTHING;

        RETURN QUERY SELECT
            FALSE,
            'blocked_limit'::TEXT,
            v_usage_date,
            v_row.confirmed_count,
            v_row.daily_limit,
            v_row.blocked_attempts;
        RETURN;
    END IF;

    UPDATE rtc_app.visitor_usage_daily u
    SET confirmed_count = u.confirmed_count + 1,
        updated_at = NOW()
    WHERE u.id = v_row.id
    RETURNING * INTO v_row;

    INSERT INTO rtc_app.visitor_quota_events (visitor_key_hash, usage_date, idempotency_key, decision)
    VALUES (p_visitor_key_hash, v_usage_date, p_idempotency_key, 'allowed');

    RETURN QUERY SELECT
        TRUE,
        'allowed'::TEXT,
        v_usage_date,
        v_row.confirmed_count,
        v_row.daily_limit,
        v_row.blocked_attempts;
END;
$$;

-- 3. Registro segregado para testes da Alternativa A (usuário anônimo com autorização explícita)
CREATE TABLE IF NOT EXISTS rtc_app.anon_visitor_registry (
    user_id        UUID PRIMARY KEY,
    origin_app     TEXT NOT NULL DEFAULT 'rtc_control_tower',
    quota_allowed  BOOLEAN NOT NULL DEFAULT TRUE,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at     TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '24 hours')
);

CREATE OR REPLACE FUNCTION rtc_app.consume_own_anon_visitor_quota(
    p_idempotency_key TEXT,
    p_daily_limit     INTEGER DEFAULT 2
)
RETURNS TABLE (
    allowed          BOOLEAN,
    decision         TEXT,
    usage_date       DATE,
    confirmed_count  INTEGER,
    daily_limit      INTEGER,
    blocked_attempts INTEGER
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = rtc_app, pg_temp
AS $$
DECLARE
    v_uid UUID := auth.uid();
    v_is_anon BOOLEAN := COALESCE((auth.jwt() ->> 'is_anonymous')::boolean, FALSE);
    v_authorized BOOLEAN;
    v_key_hash CHAR(64);
BEGIN
    IF v_uid IS NULL OR NOT v_is_anon THEN
        RAISE EXCEPTION 'Acesso negado: requer JWT anônimo válido.' USING ERRCODE = '42501';
    END IF;

    SELECT EXISTS (
        SELECT 1
        FROM rtc_app.anon_visitor_registry r
        WHERE r.user_id = v_uid
          AND r.origin_app = 'rtc_control_tower'
          AND r.quota_allowed = TRUE
          AND r.expires_at > NOW()
    ) INTO v_authorized;

    IF NOT v_authorized THEN
        RAISE EXCEPTION 'Acesso negado: visitante anônimo sem autorização específica no RTC.' USING ERRCODE = '42501';
    END IF;

    v_key_hash := encode(extensions.digest(v_uid::text, 'sha256'), 'hex');
    RETURN QUERY
    SELECT * FROM rtc_app.consume_visitor_daily_quota(v_key_hash, p_idempotency_key, p_daily_limit, 'America/Bahia');
END;
$$;

-- RLS rigorosa nas novas tabelas
ALTER TABLE rtc_app.visitor_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE rtc_app.visitor_sessions FORCE ROW LEVEL SECURITY;

ALTER TABLE rtc_app.visitor_usage_daily ENABLE ROW LEVEL SECURITY;
ALTER TABLE rtc_app.visitor_usage_daily FORCE ROW LEVEL SECURITY;

ALTER TABLE rtc_app.visitor_quota_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE rtc_app.visitor_quota_events FORCE ROW LEVEL SECURITY;

ALTER TABLE rtc_app.anon_visitor_registry ENABLE ROW LEVEL SECURITY;
ALTER TABLE rtc_app.anon_visitor_registry FORCE ROW LEVEL SECURITY;

-- Somente o próprio usuário anônimo registrado pode ler seu registro em anon_visitor_registry
CREATE POLICY anon_visitor_self_select ON rtc_app.anon_visitor_registry
    FOR SELECT USING (
        auth.uid() = user_id
        AND COALESCE((auth.jwt() ->> 'is_anonymous')::boolean, FALSE) = TRUE
    );

-- Revogar acesso direto de PUBLIC/anon/authenticated às tabelas internas de cota
REVOKE ALL ON FUNCTION rtc_app.consume_visitor_daily_quota(CHAR(64), TEXT, INTEGER, TEXT) FROM PUBLIC;
REVOKE ALL ON FUNCTION rtc_app.consume_own_anon_visitor_quota(TEXT, INTEGER) FROM PUBLIC;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
        REVOKE ALL ON
            rtc_app.visitor_sessions,
            rtc_app.visitor_usage_daily,
            rtc_app.visitor_quota_events,
            rtc_app.anon_visitor_registry
        FROM anon;
    END IF;

    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
        REVOKE ALL ON
            rtc_app.visitor_sessions,
            rtc_app.visitor_usage_daily,
            rtc_app.visitor_quota_events
        FROM authenticated;
        GRANT SELECT ON rtc_app.anon_visitor_registry TO authenticated;
        GRANT EXECUTE ON FUNCTION rtc_app.consume_own_anon_visitor_quota(TEXT, INTEGER) TO authenticated;
    END IF;
END $$;
