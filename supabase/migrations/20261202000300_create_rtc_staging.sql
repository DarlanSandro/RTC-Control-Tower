-- =============================================================================
-- Migration 20261202000300: Schema rtc_staging (Área Temporária Privada)
-- Migrado de: database/migrations/003_create_rtc_staging.sql
-- SHA-256 original: 69C9524B742EC89D90C9C270323B4BDFE407A8E0F4997C468C722958CFA6F654
-- ATENÇÃO: NUNCA EXPOR rtc_staging NA DATA API DO SUPABASE.
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS rtc_staging;

REVOKE ALL ON SCHEMA rtc_staging FROM PUBLIC;

CREATE TABLE IF NOT EXISTS rtc_staging.import_raw_rows (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id   UUID NOT NULL,
    import_id   UUID NOT NULL,
    row_number  INTEGER NOT NULL,
    raw_data    JSONB NOT NULL,
    expires_at  TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '24 hours'),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_staging_import_raw_expires
    ON rtc_staging.import_raw_rows (expires_at);

CREATE INDEX IF NOT EXISTS idx_staging_import_raw_tenant_import
    ON rtc_staging.import_raw_rows (tenant_id, import_id);

CREATE TABLE IF NOT EXISTS rtc_staging.reference_load_batches (
    batch_id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_tag         TEXT NOT NULL,
    source_commit_sha  CHAR(40) NOT NULL,
    sqlite_sha256      CHAR(64) NOT NULL,
    status             TEXT NOT NULL CHECK (status IN ('validating', 'ready', 'promoted', 'aborted')),
    expected_counts    JSONB NOT NULL,
    validated_counts   JSONB,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at        TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS rtc_staging.reference_validation_errors (
    error_id       BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    batch_id       BIGINT NOT NULL REFERENCES rtc_staging.reference_load_batches(batch_id) ON DELETE CASCADE,
    table_name     TEXT NOT NULL,
    record_key     TEXT,
    error_message  TEXT NOT NULL,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
        REVOKE ALL ON SCHEMA rtc_staging FROM anon;
        REVOKE ALL ON ALL TABLES IN SCHEMA rtc_staging FROM anon;
    END IF;

    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
        REVOKE ALL ON SCHEMA rtc_staging FROM authenticated;
        REVOKE ALL ON ALL TABLES IN SCHEMA rtc_staging FROM authenticated;
    END IF;
END $$;
