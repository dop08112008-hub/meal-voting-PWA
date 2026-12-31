"""Section 5.4 two-way sync ownership, version gating, and conflict protection."""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

_STAGE_ORDER = ("shadow", "canary", "champion")


def parse_semver(version: str) -> tuple[int, ...]:
    cleaned = version.strip().lstrip("vV")
    parts = re.split(r"[.\-+]", cleaned)
    nums: list[int] = []
    for p in parts[:3]:
        if not p.isdigit():
            raise ValueError(f"Invalid semantic version: '{version}'")
        nums.append(int(p))
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums)


def _parse_iso_dt(value: str | datetime) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def guard_meal_state_write(
    current_row: dict[str, Any] | None,
    incoming_row: dict[str, Any],
) -> tuple[bool, str]:
    """Protect Cloud Postgres live meal state from stale or cross-household overwrites."""
    incoming_hh = incoming_row.get("household_id")
    if incoming_hh not in {"family_main", "sim_benchmark"}:
        return False, f"Rejected disallowed household_id: {incoming_hh}"

    if current_row is None:
        return True, "Accepted new meal state record"

    if current_row.get("household_id") != incoming_hh:
        return False, "Rejected cross-household overwrite"
    if current_row.get("meal_session_id") != incoming_row.get("meal_session_id"):
        return False, "Rejected mismatched meal_session_id"

    cur_ts = _parse_iso_dt(current_row["updated_at"])
    inc_ts = _parse_iso_dt(incoming_row["updated_at"])
    if inc_ts <= cur_ts:
        return False, f"Rejected stale update ({inc_ts.isoformat()} <= {cur_ts.isoformat()})"
    return True, "Accepted newer meal state update"


class ModelPointerStore:
    """Stores active model pointers in model_registry (PostgreSQL or SQLite)."""

    def __init__(self, database_url: str | None = None, engine: Engine | None = None) -> None:
        if engine is not None:
            self.engine = engine
        elif database_url:
            connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
            self.engine = create_engine(database_url, connect_args=connect_args, pool_pre_ping=True, future=True)
        else:
            raise ValueError("Either database_url or engine must be provided.")
        self._is_postgres = self.engine.dialect.name == "postgresql"
        self._ensure_schema()

    def _ensure_schema(self) -> None:
        with self.engine.begin() as conn:
            if self._is_postgres:
                conn.execute(
                    text(
                        """
                        CREATE TABLE IF NOT EXISTS model_registry (
                            id SERIAL PRIMARY KEY,
                            model_name VARCHAR(80) NOT NULL,
                            version VARCHAR(32) NOT NULL,
                            stage VARCHAR(24) NOT NULL,
                            metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
                            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                        )
                        """
                    )
                )
            else:
                conn.execute(
                    text(
                        """
                        CREATE TABLE IF NOT EXISTS model_registry (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            model_name VARCHAR(80) NOT NULL,
                            version VARCHAR(32) NOT NULL,
                            stage VARCHAR(24) NOT NULL,
                            metrics TEXT NOT NULL DEFAULT '{}',
                            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                        )
                        """
                    )
                )

    def get_active(self, model_name: str, stage: str = "champion") -> dict[str, Any] | None:
        with self.engine.connect() as conn:
            row = conn.execute(
                text(
                    """
                    SELECT model_name, version, stage, metrics
                    FROM model_registry
                    WHERE model_name = :model_name AND stage = :stage
                    ORDER BY id DESC
                    LIMIT 1
                    """
                ),
                {"model_name": model_name, "stage": stage},
            ).mappings().first()
            return dict(row) if row else None

    def set_pointer(self, model_name: str, version: str, stage: str, metrics: dict[str, Any]) -> None:
        metrics_expr = "CAST(:metrics AS jsonb)" if self._is_postgres else ":metrics"
        with self.engine.begin() as conn:
            # Archive previous pointer in the same stage before inserting the new active record
            conn.execute(
                text(
                    """
                    UPDATE model_registry
                    SET stage = 'archived'
                    WHERE model_name = :model_name AND stage = :stage
                    """
                ),
                {"model_name": model_name, "stage": stage},
            )
            conn.execute(
                text(
                    f"""
                    INSERT INTO model_registry (model_name, version, stage, metrics)
                    VALUES (:model_name, :version, :stage, {metrics_expr})
                    """
                ),
                {
                    "model_name": model_name,
                    "version": version,
                    "stage": stage,
                    "metrics": json.dumps(metrics, ensure_ascii=False),
                },
            )


def sync_model_artifact(
    store: ModelPointerStore,
    artifact: dict[str, Any],
    target_stage: str = "shadow",
    allow_direct_promote: bool = False,
) -> dict[str, Any]:
    if target_stage not in _STAGE_ORDER:
        return {"synced": False, "reason": f"Invalid target_stage: {target_stage}"}

    if not artifact.get("validation_passed", False):
        return {"synced": False, "reason": "Artifact failed validation gate"}

    model_name = artifact["model_name"]
    new_version = artifact["model_version"]
    new_ver_tuple = parse_semver(new_version)

    # Never allow downgrading or re-syncing the same/older champion version
    current_champ = store.get_active(model_name, stage="champion")
    if current_champ and new_ver_tuple <= parse_semver(current_champ["version"]):
        return {
            "synced": False,
            "reason": f"model_version {new_version} is not newer than champion {current_champ['version']}",
        }

    # Check safe stage progression: shadow -> canary -> champion
    if target_stage == "canary":
        shadow = store.get_active(model_name, stage="shadow")
        if (not shadow or shadow["version"] != new_version) and not allow_direct_promote:
            return {"synced": False, "reason": f"Version {new_version} must pass shadow before canary"}
    elif target_stage == "champion":
        canary = store.get_active(model_name, stage="canary")
        if (not canary or canary["version"] != new_version) and not allow_direct_promote:
            return {"synced": False, "reason": f"Version {new_version} must pass canary before champion"}

    store.set_pointer(
        model_name=model_name,
        version=new_version,
        stage=target_stage,
        metrics=artifact.get("challenger_metrics", {}),
    )
    return {
        "synced": True,
        "model_name": model_name,
        "version": new_version,
        "stage": target_stage,
        "reason": f"Pointer updated to {new_version} ({target_stage})",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate & sync ML artifact pointer safely.")
    parser.add_argument("--artifact", required=True)
    parser.add_argument("--stage", default="shadow", choices=_STAGE_ORDER)
    parser.add_argument("--db-url", default="sqlite:///./ml_registry_dev.db")
    args = parser.parse_args()

    artifact = json.loads(Path(args.artifact).read_text(encoding="utf-8"))
    store = ModelPointerStore(database_url=args.db_url)
    print(json.dumps(sync_model_artifact(store, artifact, target_stage=args.stage), indent=2))


if __name__ == "__main__":
    main()
