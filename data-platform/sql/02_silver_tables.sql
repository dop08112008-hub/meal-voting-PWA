CREATE SCHEMA IF NOT EXISTS silver;

CREATE TABLE IF NOT EXISTS silver.mobile_events (
    event_id VARCHAR(64) PRIMARY KEY,
    household_id VARCHAR(64) NOT NULL,
    member_id VARCHAR(64),
    session_id VARCHAR(80) NOT NULL,
    meal_session_id VARCHAR(80),
    event_type VARCHAR(48) NOT NULL,
    device_os VARCHAR(24) NOT NULL,
    model_variant VARCHAR(48) NOT NULL,
    schema_version VARCHAR(16) NOT NULL,
    event_ts_vn TIMESTAMPTZ NOT NULL,
    event_date DATE NOT NULL,
    event_hour SMALLINT NOT NULL,
    meal_slot_inferred VARCHAR(16) NOT NULL,
    dwell_ms BIGINT NOT NULL DEFAULT 0,
    session_dwell_ms BIGINT NOT NULL DEFAULT 0,
    scroll_depth_pct DOUBLE PRECISION,
    menu_id VARCHAR(64),
    weather_bucket VARCHAR(24) NOT NULL DEFAULT 'mild',
    is_vegetarian_day BOOLEAN NOT NULL DEFAULT FALSE,
    lunar_day SMALLINT,
    lunar_month SMALLINT,
    holiday_name VARCHAR(120),
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    processed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_silver_mobile_events_household_date
    ON silver.mobile_events (household_id, event_date);

CREATE INDEX IF NOT EXISTS idx_silver_mobile_events_household_session
    ON silver.mobile_events (household_id, session_id);

CREATE TABLE IF NOT EXISTS silver.session_metrics (
    household_id VARCHAR(64) NOT NULL,
    session_id VARCHAR(80) NOT NULL,
    member_id VARCHAR(64),
    event_date DATE NOT NULL,
    device_os VARCHAR(24),
    event_count INTEGER NOT NULL,
    session_dwell_ms BIGINT NOT NULL DEFAULT 0,
    max_scroll_pct DOUBLE PRECISION,
    had_vote BOOLEAN NOT NULL DEFAULT FALSE,
    had_wheel_spin BOOLEAN NOT NULL DEFAULT FALSE,
    weather_bucket VARCHAR(24) NOT NULL DEFAULT 'mild',
    first_event_ts_vn TIMESTAMPTZ NOT NULL,
    last_event_ts_vn TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (household_id, session_id)
);
