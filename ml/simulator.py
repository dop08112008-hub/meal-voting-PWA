"""6-12 month household simulator (strictly restricted to household_id='sim_benchmark')."""

from __future__ import annotations

import argparse
import json
import random
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

VN_TZ = timezone(timedelta(hours=7))
ALLOWED_SIM_HOUSEHOLD = "sim_benchmark"

_FALLBACK_DISHES = [
    {"id": f"dish_{i:03d}", "name": f"Dish {i}", "category": ["man", "canh", "xao", "don"][i % 4],
     "tags": ["hot_weather" if i % 3 == 0 else "rainy_cold" if i % 3 == 1 else "all_weather"],
     "prep_minutes": 20 + (i % 4) * 10, "is_vegetarian": (i % 8 == 0), "spicy_level": i % 4}
    for i in range(1, 25)
]


def load_dish_catalog() -> list[dict[str, Any]]:
    """Reuse the real 80 Vietnamese dishes from apps/api when available."""
    repo_root = Path(__file__).resolve().parents[1]
    api_root = repo_root / "apps" / "api"
    if api_root.exists() and str(api_root) not in sys.path:
        sys.path.insert(0, str(api_root))
    try:
        from app.data.vietnamese_dishes import VIETNAMESE_DISHES

        dishes = []
        for idx, item in enumerate(VIETNAMESE_DISHES, start=1):
            d = dict(item)
            d.setdefault("id", f"dish_{idx:03d}")
            dishes.append(d)
        return dishes
    except Exception:
        return list(_FALLBACK_DISHES)


def _weather_for_day(day_idx: int, total_days: int, rng: random.Random, stationary: bool) -> dict[str, Any]:
    progress = day_idx / max(total_days - 1, 1)
    if stationary:
        temp_c = rng.gauss(30.5, 1.8)
        rain_prob = 0.25
    else:
        # Seasonal shift: hot/dry first half -> cooler/rainy second half
        temp_c = rng.gauss(33.2 if progress < 0.5 else 25.4, 1.6)
        rain_prob = 0.12 if progress < 0.5 else 0.62

    rain_mm = round(rng.uniform(1.0, 12.0), 1) if rng.random() < rain_prob else 0.0
    if rain_mm >= 0.5 or temp_c <= 26.0:
        bucket = "rainy_cool"
    elif temp_c >= 31.5:
        bucket = "hot"
    else:
        bucket = "mild"
    return {
        "temp_c": round(temp_c, 1),
        "rain_mm": rain_mm,
        "weather_bucket": bucket,
    }


def _dish_weather_fit(dish: dict[str, Any], weather_bucket: str) -> float:
    tags = set(dish.get("tags") or [])
    if weather_bucket == "hot" and "hot_weather" in tags:
        return 1.0
    if weather_bucket == "rainy_cool" and "rainy_cold" in tags:
        return 1.0
    if "all_weather" in tags:
        return 0.65
    return 0.25


def simulate_household(
    days: int = 180,
    seed: int = 42,
    household_id: str = ALLOWED_SIM_HOUSEHOLD,
    drift_start_day: int | None = None,
    stationary: bool = False,
) -> dict[str, Any]:
    if household_id != ALLOWED_SIM_HOUSEHOLD:
        raise ValueError(
            f"Simulator is strictly isolated to '{ALLOWED_SIM_HOUSEHOLD}'; refused '{household_id}'."
        )
    if days < 10:
        raise ValueError("days must be >= 10")

    rng = random.Random(seed)
    dishes = load_dish_catalog()
    members = ["sim_ba", "sim_me", "sim_anh", "sim_em"]
    start_date = date(2026, 1, 1)
    effective_drift_day = (days // 2) if drift_start_day is None else drift_start_day

    sessions: list[dict[str, Any]] = []
    touch_events: list[dict[str, Any]] = []
    dish_last_seen_idx: dict[str, int] = {}
    session_idx = 0

    for day_idx in range(days):
        meal_date = (start_date + timedelta(days=day_idx)).isoformat()
        is_drifted = (not stationary) and (day_idx >= effective_drift_day)
        is_veg_day = (day_idx % 15 == 0)
        weather = _weather_for_day(day_idx, days, rng, stationary=stationary)

        for slot in ("lunch", "dinner"):
            session_idx += 1
            meal_session_id = f"meal-{meal_date}-{slot}"
            candidates_pool = rng.sample(dishes, k=min(6, len(dishes)))
            candidates: list[dict[str, Any]] = []
            true_utilities: list[float] = []

            for pos, dish in enumerate(candidates_pool):
                dish_id = dish["id"]
                last_idx = dish_last_seen_idx.get(dish_id, -99)
                gap = session_idx - last_idx
                recency_score = min(1.0, gap / 12.0)
                weather_match = _dish_weather_fit(dish, weather["weather_bucket"])
                lunar_veg_match = 1.0 if (is_veg_day and dish.get("is_vegetarian")) else (0.5 if not is_veg_day else 0.0)
                prep_fit = max(0.0, min(1.0, 1.0 - (int(dish.get("prep_minutes", 25)) - 15) / 60.0))
                member_sim = round(rng.uniform(0.35, 0.9), 3)

                # Champion v1 score intentionally ignores drifted preference & underweights prep_fit / veg match
                champion_score = round(
                    0.40 * weather_match + 0.30 * recency_score + 0.25 * member_sim + 0.05 * lunar_veg_match,
                    4,
                )

                # True household utility shifts after drift_start_day (prefers quick, spicy/warm, veg on lunar days)
                spicy_norm = min(1.0, float(dish.get("spicy_level", 0)) / 3.0)
                if not is_drifted:
                    utility = (
                        1.4 * weather_match
                        + 1.0 * recency_score
                        + 0.7 * member_sim
                        + 0.8 * lunar_veg_match
                        + 0.9 * prep_fit
                        + rng.gauss(0.0, 0.22)
                    )
                else:
                    utility = (
                        0.8 * weather_match
                        + 0.9 * recency_score
                        + 0.4 * member_sim
                        + 2.2 * lunar_veg_match
                        + 2.4 * prep_fit
                        + 1.2 * spicy_norm
                        + rng.gauss(0.0, 0.20)
                    )

                candidates.append(
                    {
                        "menu_id": dish_id,
                        "dish_id": dish_id,
                        "rank_position": pos + 1,
                        "weather_match": round(weather_match, 3),
                        "lunar_veg_match": round(lunar_veg_match, 3),
                        "recency_score": round(recency_score, 3),
                        "member_sim": member_sim,
                        "prep_fit": round(prep_fit, 3),
                        "champion_score": champion_score,
                    }
                )
                true_utilities.append(utility)

            best_idx = max(range(len(candidates)), key=lambda i: true_utilities[i])
            winning_menu_id = candidates[best_idx]["menu_id"]

            champ_ranked = sorted(candidates, key=lambda c: c["champion_score"], reverse=True)
            champ_top1 = champ_ranked[0]["menu_id"]
            is_override = (winning_menu_id != champ_top1) and (rng.random() < (0.72 if is_drifted else 0.35))
            confirmation_mode = "cook_override" if is_override else "accepted_suggestion"
            dish_last_seen_idx[winning_menu_id] = session_idx

            # Record synthetic dwell & click engagement matching candidate utility
            for i, cand in enumerate(candidates):
                is_winner = cand["menu_id"] == winning_menu_id
                cand["dwell_ms"] = int(rng.uniform(2500, 5200) if is_winner else rng.uniform(500, 2100))
                cand["clicked"] = bool(is_winner or rng.random() < 0.18)

            base_hour = 9 if slot == "lunch" else 15
            ts_str = datetime(
                int(meal_date[:4]), int(meal_date[5:7]), int(meal_date[8:10]),
                base_hour, 35, 0, tzinfo=VN_TZ,
            ).isoformat()

            sessions.append(
                {
                    "household_id": household_id,
                    "meal_session_id": meal_session_id,
                    "meal_date": meal_date,
                    "meal_slot": slot,
                    "day_idx": day_idx,
                    "is_drifted": is_drifted,
                    "is_vegetarian_day": is_veg_day,
                    "temp_c": weather["temp_c"],
                    "rain_mm": weather["rain_mm"],
                    "weather_bucket": weather["weather_bucket"],
                    "candidates": candidates,
                    "winning_menu_id": winning_menu_id,
                    "champion_top1_id": champ_top1,
                    "confirmation_mode": confirmation_mode,
                    "is_cook_override": is_override,
                    "updated_at": ts_str,
                }
            )

            # Emit compact representative mobile touch events matching MobileEventV1
            voter = rng.choice(members)
            touch_events.append(
                {
                    "event_id": str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{seed}:{meal_session_id}:vote")),
                    "household_id": household_id,
                    "member_id": voter,
                    "session_id": f"sim-sess-{day_idx}-{slot}",
                    "meal_session_id": meal_session_id,
                    "event_type": "vote_cast",
                    "device_os": "ios" if day_idx % 2 == 0 else "android",
                    "model_variant": "champion_v1",
                    "schema_version": "1.0",
                    "client_ts": ts_str,
                    "payload": {"menu_id": winning_menu_id, "dwell_ms": candidates[best_idx]["dwell_ms"]},
                }
            )

    override_rate = sum(1 for s in sessions if s["is_cook_override"]) / len(sessions)
    return {
        "household_id": household_id,
        "days": days,
        "seed": seed,
        "drift_start_day": None if stationary else effective_drift_day,
        "sessions": sessions,
        "touch_events": touch_events,
        "summary": {
            "total_sessions": len(sessions),
            "total_events": len(touch_events),
            "cook_override_rate": round(override_rate, 4),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic sim_benchmark household dataset.")
    parser.add_argument("--days", type=int, default=180)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", help="Optional JSON output file path.")
    args = parser.parse_args()

    dataset = simulate_household(days=args.days, seed=args.seed)
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(dataset, ensure_ascii=False), encoding="utf-8")
        print(f"Wrote {out_path} ({dataset['summary']})")
    else:
        print(json.dumps(dataset["summary"], indent=2))


if __name__ == "__main__":
    main()
