"""Ranking evaluation metrics and Challenger promotion gate."""

from __future__ import annotations

import math


def recall_at_k(ranked_ids: list[str], target_id: str, k: int = 3) -> float:
    return 1.0 if target_id in ranked_ids[:k] else 0.0


def ndcg_at_k(ranked_ids: list[str], target_id: str, k: int = 3) -> float:
    for idx, item_id in enumerate(ranked_ids[:k]):
        if item_id == target_id:
            return 1.0 / math.log2(idx + 2)
    return 0.0


def mrr(ranked_ids: list[str], target_id: str) -> float:
    for idx, item_id in enumerate(ranked_ids):
        if item_id == target_id:
            return 1.0 / (idx + 1)
    return 0.0


def evaluate_rankings(records: list[tuple[list[str], str]]) -> dict[str, float]:
    """Compute Recall@3, NDCG@3, and MRR across (ranked_ids, winning_menu_id) pairs."""
    if not records:
        return {"eval_sessions": 0, "recall_at_3": 0.0, "ndcg_at_3": 0.0, "mrr": 0.0}

    n = len(records)
    return {
        "eval_sessions": n,
        "recall_at_3": round(sum(recall_at_k(r, t, k=3) for r, t in records) / n, 4),
        "ndcg_at_3": round(sum(ndcg_at_k(r, t, k=3) for r, t in records) / n, 4),
        "mrr": round(sum(mrr(r, t) for r, t in records) / n, 4),
    }


def passes_promotion_gate(
    champion: dict[str, float],
    challenger: dict[str, float],
    min_ndcg_lift: float = 0.01,
    max_recall_drop: float = 0.0,
) -> tuple[bool, str]:
    ndcg_lift = challenger.get("ndcg_at_3", 0.0) - champion.get("ndcg_at_3", 0.0)
    recall_delta = challenger.get("recall_at_3", 0.0) - champion.get("recall_at_3", 0.0)

    if recall_delta < -max_recall_drop:
        return False, f"Recall@3 regressed ({recall_delta:+.4f} < -{max_recall_drop:.4f})"
    if ndcg_lift < min_ndcg_lift:
        return False, f"NDCG@3 lift below gate ({ndcg_lift:+.4f} < +{min_ndcg_lift:.4f})"
    return True, f"Passed gate (NDCG@3 {ndcg_lift:+.4f}, Recall@3 {recall_delta:+.4f})"
