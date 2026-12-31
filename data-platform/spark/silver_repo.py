"""Idempotent Silver DWH repository (PostgreSQL and SQLite) without PySpark dependency."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine


def normalize_weather_bucket(raw_bucket: str | None) -> str:
    """Normalize weather bucket labels to Silver canonical set: hot | rainy_cool | mild."""
    if not raw_bucket:
        return "mild"
    val = raw_bucket.strip().lower()
    if val in {"hot_weather", "hot"}:
        return "hot"
    if val in {"rainy_cold", "rainy_cool", "rain"}:
        return "rainy_cool"
    return "mild"


class SilverRepository:
    """Idempotent writer for silver.mobile_events and silver.session_metrics."""

    def __init__(self, database_url: str | None = None, engine: Engine | None = None) -> None:
        if engine is not None:
            self.engine = engine
        elif database_url:
            connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
            self.engine = create_engine(database_url, connect_args=connect_args, pool_pre_ping=True, future=True)
        else:
            raise ValueError("Either database_url or engine must be provided.")
        self._is_postgres = self.engine.dialect.name == "postgresql"
        self._events_table = "silver.mobile_events" if self._is_postgres else "silver_mobile_events"
        self._sessions_table = "silver.session_metrics" if self._is_postgres else "silver_session_metrics"
        self._ensure_schema()

    def _ensure_schema(self) -> None:
        with self.engine.begin() as conn:
            if self._is_postgres:
                conn.execute(text("CREATE SCHEMA IF NOT EXISTS silver"))
                conn.execute(
                    text(
                        """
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
                        )
                        """
                    )
                )
                conn.execute(
                    text(
                        """
                        CREATE INDEX IF NOT EXISTS idx_silver_mobile_events_household_date
                            ON silver.mobile_events (household_id, event_date)
                        """
                    )
                )
                conn.execute(
                    text(
                        """
                        CREATE INDEX IF NOT EXISTS idx_silver_mobile_events_household_session
                            ON silver.mobile_events (household_id, session_id)
                        """
                    )
                )
                conn.execute(
                    text(
                        """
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
                        )
                        """
                    )
                )
            else:
                conn.execute(
                    text(
                        """
                        CREATE TABLE IF NOT EXISTS silver_mobile_events (
                            event_id VARCHAR(64) PRIMARY KEY,
                            household_id VARCHAR(64) NOT NULL,
                            member_id VARCHAR(64),
                            session_id VARCHAR(80) NOT NULL,
                            meal_session_id VARCHAR(80),
                            event_type VARCHAR(48) NOT NULL,
                            device_os VARCHAR(24) NOT NULL,
                            model_variant VARCHAR(48) NOT NULL,
                            schema_version VARCHAR(16) NOT NULL,
                            event_ts_vn TEXT NOT NULL,
                            event_date TEXT NOT NULL,
                            event_hour INTEGER NOT NULL,
                            meal_slot_inferred VARCHAR(16) NOT NULL,
                            dwell_ms INTEGER NOT NULL DEFAULT 0,
                            session_dwell_ms INTEGER NOT NULL DEFAULT 0,
                            scroll_depth_pct REAL,
                            menu_id VARCHAR(64),
                            weather_bucket VARCHAR(24) NOT NULL DEFAULT 'mild',
                            is_vegetarian_day INTEGER NOT NULL DEFAULT 0,
                            lunar_day INTEGER,
                            lunar_month INTEGER,
                            holiday_name VARCHAR(120),
                            payload TEXT NOT NULL DEFAULT '{}',
                            processed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                        )
                        """
                    )
                )
                conn.execute(
                    text(
                        """
                        CREATE TABLE IF NOT EXISTS silver_session_metrics (
                            household_id VARCHAR(64) NOT NULL,
                            session_id VARCHAR(80) NOT NULL,
                            member_id VARCHAR(64),
                            event_date TEXT NOT NULL,
                            device_os VARCHAR(24),
                            event_count INTEGER NOT NULL,
                            session_dwell_ms INTEGER NOT NULL DEFAULT 0,
                            max_scroll_pct REAL,
                            had_vote INTEGER NOT NULL DEFAULT 0,
                            had_wheel_spin INTEGER NOT NULL DEFAULT 0,
                            weather_bucket VARCHAR(24) NOT NULL DEFAULT 'mild',
                            first_event_ts_vn TEXT NOT NULL,
                            last_event_ts_vn TEXT NOT NULL,
                            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                            PRIMARY KEY (household_id, session_id)
                        )
                        """
                    )
                )

    def upsert_silver_events(self, rows: list[dict[str, Any]]) -> dict[str, int]:
        if not rows:
            return {"inserted": 0, "skipped": 0}

        inserted = 0
        skipped = 0
        payload_expr = "CAST(:payload AS jsonb)" if self._is_postgres else ":payload"
        stmt = text(
            f"""
            INSERT INTO {self._events_table} (
                event_id, household_id, member_id, session_id, meal_session_id,
                event_type, device_os, model_variant, schema_version,
                event_ts_vn, event_date, event_hour, meal_slot_inferred,
                dwell_ms, session_dwell_ms, scroll_depth_pct, menu_id,
                weather_bucket, is_vegetarian_day, lunar_day, lunar_month,
                holiday_name, payload
            )
            VALUES (
                :event_id, :household_id, :member_id, :session_id, :meal_session_id,
                :event_type, :device_os, :model_variant, :schema_version,
                :event_ts_vn, :event_date, :event_hour, :meal_slot_inferred,
                :dwell_ms, :session_dwell_ms, :scroll_depth_pct, :menu_id,
                :weather_bucket, :is_vegetarian_day, :lunar_day, :lunar_month,
                :holiday_name, {payload_expr}
            )
            ON CONFLICT (event_id) DO NOTHING
            """
        )

        with self.engine.begin() as conn:
            for row in rows:
                payload = row.get("payload")
                payload_json = payload if isinstance(payload, str) else json.dumps(payload or {}, ensure_ascii=False)
                res = conn.execute(
                    stmt,
                    {
                        "event_id": row["event_id"],
                        "household_id": row["household_id"],
                        "member_id": row.get("member_id"),
                        "session_id": row["session_id"],
                        "meal_session_id": row.get("meal_session_id"),
                        "event_type": row["event_type"],
                        "device_os": row.get("device_os", "other"),
                        "model_variant": row.get("model_variant", "champion_v1"),
                        "schema_version": row.get("schema_version", "1.0"),
                        "event_ts_vn": row["event_ts_vn"],
                        "event_date": row["event_date"],
                        "event_hour": int(row["event_hour"]),
                        "meal_slot_inferred": row["meal_slot_inferred"],
                        "dwell_ms": int(row.get("dwell_ms") or 0),
                        "session_dwell_ms": int(row.get("session_dwell_ms") or 0),
                        "scroll_depth_pct": row.get("scroll_depth_pct"),
                        "menu_id": row.get("menu_id"),
                        "weather_bucket": normalize_weather_bucket(row.get("weather_bucket")),
                        "is_vegetarian_day": bool(row.get("is_vegetarian_day", False)),
                        "lunar_day": row.get("lunar_day"),
                        "lunar_month": row.get("lunar_month"),
                        "holiday_name": row.get("holiday_name"),
                        "payload": payload_json,
                    },
                )
                if (res.rowcount or 0) == 1:
                    inserted += 1
                else:
                    skipped += 1

        return {"inserted": inserted, "skipped": skipped}

    def upsert_session_metrics(self, rows: list[dict[str, Any]]) -> int:
        if not rows:
            return 0

        updated_expr = "NOW()" if self._is_postgres else "CURRENT_TIMESTAMP"
        stmt = text(
            f"""
            INSERT INTO {self._sessions_table} (
                household_id, session_id, member_id, event_date, device_os,
                event_count, session_dwell_ms, max_scroll_pct,
                had_vote, had_wheel_spin, weather_bucket,
                first_event_ts_vn, last_event_ts_vn, updated_at
            )
            VALUES (
                :household_id, :session_id, :member_id, :event_date, :device_os,
                :event_count, :session_dwell_ms, :max_scroll_pct,
                :had_vote, :had_wheel_spin, :weather_bucket,
                :first_event_ts_vn, :last_event_ts_vn, {updated_expr}
            )
            ON CONFLICT (household_id, session_id) DO UPDATE SET
                member_id = EXCLUDED.member_id,
                event_date = EXCLUDED.event_date,
                device_os = EXCLUDED.device_os,
                event_count = EXCLUDED.event_count,
                session_dwell_ms = EXCLUDED.session_dwell_ms,
                max_scroll_pct = EXCLUDED.max_scroll_pct,
                had_vote = EXCLUDED.had_vote,
                had_wheel_spin = EXCLUDED.had_wheel_spin,
                weather_bucket = EXCLUDED.weather_bucket,
                first_event_ts_vn = EXCLUDED.first_event_ts_vn,
                last_event_ts_vn = EXCLUDED.last_event_ts_vn,
                updated_at = {updated_expr}
            """
        )

        with self.engine.begin() as conn:
            for row in rows:
                conn.execute(
                    stmt,
                    {
                        "household_id": row["household_id"],
                        "session_id": row["session_id"],
                        "member_id": row.get("member_id"),
                        "event_date": row["event_date"],
                        "device_os": row.get("device_os"),
                        "event_count": int(row["event_count"]),
                        "session_dwell_ms": int(row.get("session_dwell_ms") or 0),
                        "max_scroll_pct": row.get("max_scroll_pct"),
                        "had_vote": bool(row.get("had_vote", False)),
                        "had_wheel_spin": bool(row.get("had_wheel_spin", False)),
                        "weather_bucket": normalize_weather_bucket(row.get("weather_bucket")),
                        "first_event_ts_vn": row["first_event_ts_vn"],
                        "last_event_ts_vn": row["last_event_ts_vn"],
                    },
                )
        return len(rows)
