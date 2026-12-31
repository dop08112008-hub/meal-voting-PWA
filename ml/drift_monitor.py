"""Data & concept drift monitor (PSI + Cook Override Rate + optional Evidently AI)."""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from pathlib import Path
from typing import Any

from ml.simulator import simulate_household

_EPS = 1e-4


def compute_psi(expected: list[float], actual: list[float], bins: int = 5) -> float:
    """Population Stability Index (PSI) between reference and current numeric samples."""
    if not expected or not actual:
        return 0.0

    sorted_exp = sorted(expected)
    edges = [sorted_exp[0]]
    for i in range(1, bins):
        idx = min(len(sorted_exp) - 1, int(len(sorted_exp) * i / bins))
        edges.append(sorted_exp[idx])
    edges.append(sorted_exp[-1])
    # Ensure strictly increasing cut points when distribution is tight
    unique_edges = [edges[0]]
    for val in edges[1:]:
        if val > unique_edges[-1]:
            unique_edges.append(val)
    if len(unique_edges) < 2:
        return 0.0

    def _bucket_idx(x: float) -> int:
        for i in range(len(unique_edges) - 1):
            if x <= unique_edges[i + 1]:
                return i
        return len(unique_edges) - 2

    n_buckets = len(unique_edges) - 1
    exp_counts = [0] * n_buckets
    act_counts = [0] * n_buckets
    for x in expected:
        exp_counts[_bucket_idx(x)] += 1
    for x in actual:
        act_counts[_bucket_idx(x)] += 1

    psi = 0.0
    for i in range(n_buckets):
        p = max(exp_counts[i] / len(expected), _EPS)
        q = max(act_counts[i] / len(actual), _EPS)
        psi += (q - p) * math.log(q / p)
    return round(psi, 4)


def compute_categorical_psi(expected: list[str], actual: list[str]) -> float:
    if not expected or not actual:
        return 0.0
    categories = sorted(set(expected) | set(actual))
    exp_c = Counter(expected)
    act_c = Counter(actual)
    psi = 0.0
    for cat in categories:
        p = max(exp_c[cat] / len(expected), _EPS)
        q = max(act_c[cat] / len(actual), _EPS)
        psi += (q - p) * math.log(q / p)
    return round(psi, 4)


def analyze_drift(
    sessions: list[dict[str, Any]],
    psi_threshold: float = 0.2,
    override_delta_threshold: float = 0.08,
) -> dict[str, Any]:
    ordered = sorted(sessions, key=lambda s: (s["meal_date"], 0 if s["meal_slot"] == "lunch" else 1))
    ref_end = max(1, int(len(ordered) * 0.5))
    cur_start = max(ref_end, int(len(ordered) * 0.7))
    ref = ordered[:ref_end]
    cur = ordered[cur_start:]

    temp_psi = compute_psi([float(s["temp_c"]) for s in ref], [float(s["temp_c"]) for s in cur])
    weather_psi = compute_categorical_psi(
        [str(s["weather_bucket"]) for s in ref],
        [str(s["weather_bucket"]) for s in cur],
    )
    ref_override = sum(1 for s in ref if s.get("is_cook_override")) / max(len(ref), 1)
    cur_override = sum(1 for s in cur if s.get("is_cook_override")) / max(len(cur), 1)
    override_delta = round(cur_override - ref_override, 4)

    reasons: list[str] = []
    if temp_psi >= psi_threshold:
        reasons.append(f"temp_c PSI={temp_psi} >= {psi_threshold}")
    if weather_psi >= psi_threshold:
        reasons.append(f"weather_bucket PSI={weather_psi} >= {psi_threshold}")
    if override_delta >= override_delta_threshold:
        reasons.append(f"cook_override_rate delta={override_delta:+.4f} >= {override_delta_threshold}")

    drift_detected = len(reasons) > 0
    return {
        "ref_sessions": len(ref),
        "cur_sessions": len(cur),
        "temp_c_psi": temp_psi,
        "weather_bucket_psi": weather_psi,
        "ref_override_rate": round(ref_override, 4),
        "cur_override_rate": round(cur_override, 4),
        "override_rate_delta": override_delta,
        "drift_detected": drift_detected,
        "recommended_action": "retrain" if drift_detected else "ok",
        "reasons": reasons,
    }


def export_evidently_report(sessions: list[dict[str, Any]], output_html: str | Path) -> bool:
    """Optionally export an HTML Evidently report if evidently + pandas are installed."""
    try:
        import pandas as pd  # type: ignore
        from evidently.metric_preset import DataDriftPreset  # type: ignore
        from evidently.report import Report  # type: ignore

        ordered = sorted(sessions, key=lambda s: (s["meal_date"], 0 if s["meal_slot"] == "lunch" else 1))
        df = pd.DataFrame(
            [
                {
                    "temp_c": s["temp_c"],
                    "rain_mm": s["rain_mm"],
                    "weather_bucket": s["weather_bucket"],
                    "is_cook_override": int(bool(s["is_cook_override"])),
                }
                for s in ordered
            ]
        )
        mid = len(df) // 2
        report = Report(metrics=[DataDriftPreset()])
        report.run(reference_data=df.iloc[:mid], current_data=df.iloc[mid:])
        out = Path(output_html)
        out.parent.mkdir(parents=True, exist_ok=True)
        report.save_html(str(out))
        return True
    except ImportError:
        return False


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze weather & cook override drift.")
    parser.add_argument("--days", type=int, default=180)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--stationary", action="store_true")
    args = parser.parse_args()

    dataset = simulate_household(days=args.days, seed=args.seed, stationary=args.stationary)
    print(json.dumps(analyze_drift(dataset["sessions"]), indent=2))


if __name__ == "__main__":
    main()
