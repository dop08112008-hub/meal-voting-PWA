"""Causal Offline (Parquet/JSONL) and Online (Redis) Feature Store for Phase 3 RecSys."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

FEATURE_NAMES = (
    "weather_match",
    "lunar_veg_match",
    "recency_score",
    "member_sim",
    "prep_fit",
    "hist_ctr",
    "avg_dwell_norm",
    "past_override_penalty",
)


def build_feature_rows(sessions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build candidate-level features strictly causally (history strictly before current session)."""
    ordered = sorted(sessions, key=lambda s: (s["meal_date"], 0 if s["meal_slot"] == "lunch" else 1))
    rows: list[dict[str, Any]] = []

    impressions: dict[tuple[str, str], int] = defaultdict(int)
    clicks: dict[tuple[str, str], int] = defaultdict(int)
    dwell_sum: dict[tuple[str, str], float] = defaultdict(float)
    overrides: dict[tuple[str, str], int] = defaultdict(int)

    for sess in ordered:
        hh = sess["household_id"]
        winner = sess["winning_menu_id"]

        for cand in sess["candidates"]:
            dish_id = cand["dish_id"]
            key = (hh, dish_id)
            imp = impressions[key]
            # Laplace-smoothed historical CTR & normalized dwell from strictly prior sessions
            hist_ctr = (clicks[key] + 1.0) / (imp + 4.0)
            avg_dwell_norm = min(1.0, (dwell_sum[key] / imp) / 5000.0) if imp > 0 else 0.35
            past_override_penalty = overrides[key] / (imp + 3.0)

            rows.append(
                {
                    "household_id": hh,
                    "meal_session_id": sess["meal_session_id"],
                    "meal_date": sess["meal_date"],
                    "meal_slot": sess["meal_slot"],
                    "menu_id": cand["menu_id"],
                    "dish_id": dish_id,
                    "weather_bucket": sess["weather_bucket"],
                    "champion_score": float(cand["champion_score"]),
                    "label": 1 if cand["menu_id"] == winner else 0,
                    "weather_match": float(cand["weather_match"]),
                    "lunar_veg_match": float(cand["lunar_veg_match"]),
                    "recency_score": float(cand["recency_score"]),
                    "member_sim": float(cand["member_sim"]),
                    "prep_fit": float(cand["prep_fit"]),
                    "hist_ctr": round(hist_ctr, 4),
                    "avg_dwell_norm": round(avg_dwell_norm, 4),
                    "past_override_penalty": round(past_override_penalty, 4),
                }
            )

        # Update historical counters strictly AFTER generating this session's feature rows
        for cand in sess["candidates"]:
            key = (hh, cand["dish_id"])
            impressions[key] += 1
            if cand.get("clicked"):
                clicks[key] += 1
            dwell_sum[key] += float(cand.get("dwell_ms", 0))
            if sess.get("is_cook_override") and cand["menu_id"] == sess.get("champion_top1_id"):
                overrides[key] += 1

    return rows


class OfflineFeatureStore:
    """Writes/reads feature snapshots locally as Parquet (if pyarrow available) or JSONL."""

    def __init__(self, root_dir: str | Path) -> None:
        self.root_dir = Path(root_dir)
        self.root_dir.mkdir(parents=True, exist_ok=True)

    def write_snapshot(self, name: str, rows: list[dict[str, Any]]) -> Path:
        try:
            import pyarrow as pa
            import pyarrow.parquet as pq

            path = self.root_dir / f"{name}.parquet"
            pq.write_table(pa.Table.from_pylist(rows), path, compression="snappy")
            return path
        except ImportError:
            path = self.root_dir / f"{name}.jsonl"
            with path.open("w", encoding="utf-8") as f:
                for row in rows:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
            return path

    def read_snapshot(self, path: str | Path) -> list[dict[str, Any]]:
        target = Path(path)
        if target.suffix == ".parquet":
            import pyarrow.parquet as pq

            return pq.read_table(target).to_pylist()
        with target.open("r", encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]


class OnlineFeatureStore:
    """Redis-backed online dish feature store strictly namespaced by household_id."""

    def __init__(self, redis_client: Any, ttl_seconds: int = 86400 * 7) -> None:
        self.redis = redis_client
        self.ttl_seconds = ttl_seconds

    @staticmethod
    def _key(household_id: str, dish_id: str) -> str:
        return f"feature:dish:{household_id}:{dish_id}"

    def upsert_dish_features(self, household_id: str, dish_id: str, features: dict[str, Any]) -> str:
        key = self._key(household_id, dish_id)
        self.redis.set(key, json.dumps(features, ensure_ascii=False), ex=self.ttl_seconds)
        return key

    def get_dish_features(self, household_id: str, dish_id: str) -> dict[str, Any] | None:
        raw = self.redis.get(self._key(household_id, dish_id))
        if raw is None:
            return None
        return json.loads(raw.decode("utf-8") if isinstance(raw, bytes) else raw)
