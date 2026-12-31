"""Time-ordered Challenger ranker trainer & offline evaluation gate vs Champion v1."""

from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ml.eval_metrics import evaluate_rankings, passes_promotion_gate
from ml.feature_store import FEATURE_NAMES, build_feature_rows
from ml.simulator import simulate_household


def _sigmoid(z: float) -> float:
    if z >= 0:
        exp_neg = math.exp(-min(z, 30.0))
        return 1.0 / (1.0 + exp_neg)
    exp_pos = math.exp(max(z, -30.0))
    return exp_pos / (1.0 + exp_pos)


def _standardize_fit(rows: list[dict[str, Any]]) -> tuple[list[float], list[float]]:
    n = max(len(rows), 1)
    means = [sum(float(r[f]) for r in rows) / n for f in FEATURE_NAMES]
    stds = []
    for i, f in enumerate(FEATURE_NAMES):
        var = sum((float(r[f]) - means[i]) ** 2 for r in rows) / n
        stds.append(math.sqrt(var) if var > 1e-8 else 1.0)
    return means, stds


def _transform_row(row: dict[str, Any], means: list[float], stds: list[float]) -> list[float]:
    return [(float(row[f]) - means[i]) / stds[i] for i, f in enumerate(FEATURE_NAMES)]


def _train_logistic_ranker(
    train_rows: list[dict[str, Any]],
    epochs: int = 120,
    lr: float = 0.15,
    l2: float = 0.01,
) -> tuple[list[float], float, list[float], list[float]]:
    means, stds = _standardize_fit(train_rows)
    d = len(FEATURE_NAMES)
    w = [0.0] * d
    b = 0.0
    xs = [_transform_row(r, means, stds) for r in train_rows]
    ys = [float(r["label"]) for r in train_rows]
    n = max(len(train_rows), 1)

    for _ in range(epochs):
        grad_w = [0.0] * d
        grad_b = 0.0
        for x, y in zip(xs, ys):
            pred = _sigmoid(sum(w[j] * x[j] for j in range(d)) + b)
            err = pred - y
            for j in range(d):
                grad_w[j] += err * x[j]
            grad_b += err
        for j in range(d):
            w[j] -= lr * ((grad_w[j] / n) + l2 * w[j])
        b -= lr * (grad_b / n)

    return w, b, means, stds


def _group_by_session(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[row["meal_session_id"]].append(row)
    return dict(grouped)


def train_and_evaluate(
    sessions: list[dict[str, Any]],
    model_version: str = "2.0.0",
    train_ratio: float = 0.75,
    min_ndcg_lift: float = 0.01,
) -> dict[str, Any]:
    ordered = sorted(sessions, key=lambda s: (s["meal_date"], 0 if s["meal_slot"] == "lunch" else 1))
    split_idx = max(1, min(len(ordered) - 1, int(len(ordered) * train_ratio)))
    train_session_ids = {s["meal_session_id"] for s in ordered[:split_idx]}

    all_rows = build_feature_rows(ordered)
    train_rows = [r for r in all_rows if r["meal_session_id"] in train_session_ids]
    test_rows = [r for r in all_rows if r["meal_session_id"] not in train_session_ids]

    backend = "logistic_l2_fallback"
    try:
        import lightgbm as lgb  # type: ignore

        x_train = [[float(r[f]) for f in FEATURE_NAMES] for r in train_rows]
        y_train = [int(r["label"]) for r in train_rows]
        x_test = [[float(r[f]) for f in FEATURE_NAMES] for r in test_rows]
        clf = lgb.LGBMClassifier(
            n_estimators=80,
            learning_rate=0.05,
            num_leaves=15,
            random_state=42,
            verbose=-1,
        )
        clf.fit(x_train, y_train)
        preds = clf.predict_proba(x_test)[:, 1]
        for row, score in zip(test_rows, preds):
            row["_challenger_score"] = float(score)
        weights = {f: float(imp) for f, imp in zip(FEATURE_NAMES, clf.feature_importances_)}
        backend = "lightgbm"
    except ImportError:
        w, b, means, stds = _train_logistic_ranker(train_rows)
        for row in test_rows:
            x = _transform_row(row, means, stds)
            row["_challenger_score"] = _sigmoid(sum(w[j] * x[j] for j in range(len(w))) + b)
        weights = {f: round(w[i], 4) for i, f in enumerate(FEATURE_NAMES)}

    grouped_test = _group_by_session(test_rows)
    champ_records: list[tuple[list[str], str]] = []
    chall_records: list[tuple[list[str], str]] = []
    for _sid, rows in grouped_test.items():
        winners = [r["menu_id"] for r in rows if r["label"] == 1]
        if not winners:
            continue
        target = winners[0]
        champ_ranked = [r["menu_id"] for r in sorted(rows, key=lambda r: r["champion_score"], reverse=True)]
        chall_ranked = [r["menu_id"] for r in sorted(rows, key=lambda r: r["_challenger_score"], reverse=True)]
        champ_records.append((champ_ranked, target))
        chall_records.append((chall_ranked, target))

    champion_metrics = evaluate_rankings(champ_records)
    challenger_metrics = evaluate_rankings(chall_records)
    passed, reason = passes_promotion_gate(
        champion=champion_metrics,
        challenger=challenger_metrics,
        min_ndcg_lift=min_ndcg_lift,
    )

    return {
        "model_name": "meal_ranker",
        "model_version": model_version,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "stage": "shadow" if passed else "archived",
        "backend": backend,
        "validation_passed": passed,
        "gate_reason": reason,
        "champion_metrics": champion_metrics,
        "challenger_metrics": challenger_metrics,
        "feature_names": list(FEATURE_NAMES),
        "weights": weights,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Train and evaluate Challenger ranker on sim_benchmark.")
    parser.add_argument("--days", type=int, default=180)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--version", default="2.0.0")
    parser.add_argument("--out", help="Optional JSON path to save model artifact.")
    args = parser.parse_args()

    dataset = simulate_household(days=args.days, seed=args.seed)
    artifact = train_and_evaluate(dataset["sessions"], model_version=args.version)
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(artifact, indent=2), encoding="utf-8")
    print(json.dumps(artifact, indent=2))


if __name__ == "__main__":
    main()
