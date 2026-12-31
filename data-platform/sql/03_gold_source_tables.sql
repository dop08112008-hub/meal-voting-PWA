CREATE SCHEMA IF NOT EXISTS raw;

CREATE TABLE IF NOT EXISTS raw.app_members (
    member_id VARCHAR(64) NOT NULL,
    household_id VARCHAR(64) NOT NULL,
    name VARCHAR(80) NOT NULL,
    role_label VARCHAR(40),
    is_default_cook BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (household_id, member_id)
);

CREATE TABLE IF NOT EXISTS raw.app_dishes (
    dish_id VARCHAR(64) NOT NULL,
    household_id VARCHAR(64) NOT NULL,
    name VARCHAR(140) NOT NULL,
    category VARCHAR(24) NOT NULL,
    prep_minutes INTEGER NOT NULL DEFAULT 25,
    is_vegetarian BOOLEAN NOT NULL DEFAULT FALSE,
    spicy_level INTEGER NOT NULL DEFAULT 0,
    is_custom BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (household_id, dish_id)
);

CREATE TABLE IF NOT EXISTS raw.app_meal_sessions (
    meal_session_id VARCHAR(80) PRIMARY KEY,
    household_id VARCHAR(64) NOT NULL,
    meal_date DATE NOT NULL,
    meal_slot VARCHAR(16) NOT NULL,
    status VARCHAR(24) NOT NULL,
    cook_member_id VARCHAR(64),
    final_menu_id VARCHAR(64),
    final_menu_title VARCHAR(200),
    confirmation_mode VARCHAR(32),
    confirmed_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS raw.app_meal_checkins (
    meal_session_id VARCHAR(80) NOT NULL,
    household_id VARCHAR(64) NOT NULL,
    member_id VARCHAR(64) NOT NULL,
    status VARCHAR(24) NOT NULL,
    eta_time VARCHAR(16),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (meal_session_id, member_id)
);

CREATE TABLE IF NOT EXISTS raw.app_menu_votes (
    meal_session_id VARCHAR(80) NOT NULL,
    household_id VARCHAR(64) NOT NULL,
    member_id VARCHAR(64) NOT NULL,
    menu_id VARCHAR(64) NOT NULL,
    menu_title VARCHAR(200),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (meal_session_id, member_id)
);
