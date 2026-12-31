import json
from typing import Protocol

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from ingestion.schemas import MobileEventV1


class DedupStore(Protocol):
    def claim_event(self, event_id: str, household_id: str, redis_msg_id: str) -> bool: ...
    def release_event(self, event_id: str) -> None: ...


class SqlDedupStore:
    """Persistent consumer-side event_id dedup store supporting PostgreSQL and SQLite."""

    def __init__(self, database_url: str | None = None, engine: Engine | None = None) -> None:
        if engine is not None:
            self.engine = engine
        elif database_url:
            connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
            self.engine = create_engine(database_url, connect_args=connect_args, pool_pre_ping=True, future=True)
        else:
            raise ValueError("Either database_url or engine must be provided.")
        self._is_postgres = self.engine.dialect.name == "postgresql"
        self._table = "raw.bridge_dedup_events" if self._is_postgres else "bridge_dedup_events"
        self._ensure_schema()

    def _ensure_schema(self) -> None:
        with self.engine.begin() as conn:
            if self._is_postgres:
                conn.execute(text("CREATE SCHEMA IF NOT EXISTS raw"))
            conn.execute(
                text(
                    f"""
                    CREATE TABLE IF NOT EXISTS {self._table} (
                        event_id VARCHAR(64) PRIMARY KEY,
                        household_id VARCHAR(64) NOT NULL,
                        redis_msg_id VARCHAR(64),
                        ingested_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
            )

    def claim_event(self, event_id: str, household_id: str, redis_msg_id: str) -> bool:
        with self.engine.begin() as conn:
            res = conn.execute(
                text(
                    f"""
                    INSERT INTO {self._table} (event_id, household_id, redis_msg_id)
                    VALUES (:event_id, :household_id, :redis_msg_id)
                    ON CONFLICT (event_id) DO NOTHING
                    """
                ),
                {
                    "event_id": event_id,
                    "household_id": household_id,
                    "redis_msg_id": redis_msg_id,
                },
            )
            return (res.rowcount or 0) == 1

    def release_event(self, event_id: str) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                text(f"DELETE FROM {self._table} WHERE event_id = :event_id"),
                {"event_id": event_id},
            )


class StagingEventRepository:
    """Idempotent batch upsert of MobileEventV1 rows into DWH staging (UNIQUE event_id)."""

    def __init__(self, database_url: str | None = None, engine: Engine | None = None) -> None:
        if engine is not None:
            self.engine = engine
        elif database_url:
            connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
            self.engine = create_engine(database_url, connect_args=connect_args, pool_pre_ping=True, future=True)
        else:
            raise ValueError("Either database_url or engine must be provided.")
        self._is_postgres = self.engine.dialect.name == "postgresql"
        self._table = "staging.mobile_events" if self._is_postgres else "staging_mobile_events"
        self._ensure_schema()

    def _ensure_schema(self) -> None:
        payload_type = "JSONB" if self._is_postgres else "TEXT"
        with self.engine.begin() as conn:
            if self._is_postgres:
                conn.execute(text("CREATE SCHEMA IF NOT EXISTS staging"))
            conn.execute(
                text(
                    f"""
                    CREATE TABLE IF NOT EXISTS {self._table} (
                        event_id VARCHAR(64) PRIMARY KEY,
                        household_id VARCHAR(64) NOT NULL,
                        member_id VARCHAR(64),
                        session_id VARCHAR(80) NOT NULL,
                        meal_session_id VARCHAR(80),
                        event_type VARCHAR(48) NOT NULL,
                        device_os VARCHAR(24) NOT NULL,
                        model_variant VARCHAR(48) NOT NULL,
                        schema_version VARCHAR(16) NOT NULL,
                        client_ts VARCHAR(48) NOT NULL,
                        event_date VARCHAR(10) NOT NULL,
                        payload {payload_type} NOT NULL,
                        ingested_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
            )

    def upsert_events(self, events: list[MobileEventV1]) -> dict[str, int]:
        if not events:
            return {"inserted": 0, "skipped": 0}

        inserted = 0
        skipped = 0
        payload_expr = "CAST(:payload AS jsonb)" if self._is_postgres else ":payload"
        stmt = text(
            f"""
            INSERT INTO {self._table} (
                event_id, household_id, member_id, session_id, meal_session_id,
                event_type, device_os, model_variant, schema_version,
                client_ts, event_date, payload
            )
            VALUES (
                :event_id, :household_id, :member_id, :session_id, :meal_session_id,
                :event_type, :device_os, :model_variant, :schema_version,
                :client_ts, :event_date, {payload_expr}
            )
            ON CONFLICT (event_id) DO NOTHING
            """
        )

        with self.engine.begin() as conn:
            for ev in events:
                res = conn.execute(
                    stmt,
                    {
                        "event_id": ev.event_id,
                        "household_id": ev.household_id,
                        "member_id": ev.member_id,
                        "session_id": ev.session_id,
                        "meal_session_id": ev.meal_session_id,
                        "event_type": ev.event_type,
                        "device_os": ev.device_os,
                        "model_variant": ev.model_variant,
                        "schema_version": ev.schema_version,
                        "client_ts": ev.client_ts,
                        "event_date": ev.event_date_vn(),
                        "payload": json.dumps(ev.payload, ensure_ascii=False),
                    },
                )
                if (res.rowcount or 0) == 1:
                    inserted += 1
                else:
                    skipped += 1

        return {"inserted": inserted, "skipped": skipped}
