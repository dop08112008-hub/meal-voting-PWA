CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS staging;

CREATE TABLE IF NOT EXISTS raw.bridge_dedup_events (
    event_id VARCHAR(64) PRIMARY KEY,
    household_id VARCHAR(64) NOT NULL,
    redis_msg_id VARCHAR(64),
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS staging.mobile_events (
    event_id VARCHAR(64) PRIMARY KEY,
    household_id VARCHAR(64) NOT NULL,
    member_id VARCHAR(64),
    session_id VARCHAR(80) NOT NULL,
    meal_session_id VARCHAR(80),
    event_type VARCHAR(48) NOT NULL,
    device_os VARCHAR(24) NOT NULL,
    model_variant VARCHAR(48) NOT NULL,
    schema_version VARCHAR(16) NOT NULL,
    client_ts TIMESTAMPTZ NOT NULL,
    event_date DATE NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_staging_mobile_events_household_date
    ON staging.mobile_events (household_id, event_date);

CREATE INDEX IF NOT EXISTS idx_staging_mobile_events_meal_session
    ON staging.mobile_events (meal_session_id);

CREATE TABLE IF NOT EXISTS raw.dlq_audit_log (
    id BIGSERIAL PRIMARY KEY,
    redis_msg_id VARCHAR(64),
    raw_payload TEXT NOT NULL,
    error_reason TEXT NOT NULL,
    failed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
