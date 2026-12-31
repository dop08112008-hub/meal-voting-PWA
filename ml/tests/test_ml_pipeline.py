import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ml.cloud_sync import ModelPointerStore, guard_meal_state_write, sync_model_artifact  # noqa: E402
from ml.drift_monitor import analyze_drift  # noqa: E402
from ml.eval_metrics import evaluate_rankings, mrr, ndcg_at_k, passes_promotion_gate, recall_at_k  # noqa: E402
from ml.feature_store import OfflineFeatureStore, build_feature_rows  # noqa: E402
from ml.simulator import simulate_household  # noqa: E402
from ml.train_challenger import train_and_evaluate  # noqa: E402


def test_simulator_refuses_family_main_and_generates_sim_benchmark():
    with pytest.raises(ValueError, match="sim_benchmark"):
        simulate_household(days=30, household_id="family_main")

    ds = simulate_household(days=180, seed=42)
    assert ds["household_id"] == "sim_benchmark"
    assert ds["summary"]["total_sessions"] == 360
    assert ds["summary"]["total_events"] == 360
    assert all(s["household_id"] == "sim_benchmark" for s in ds["sessions"])
    assert all(e["household_id"] == "sim_benchmark" for e in ds["touch_events"])


def test_causal_feature_store_round_trip(tmp_path: Path):
    ds = simulate_household(days=20, seed=7)
    rows = build_feature_rows(ds["sessions"])
    assert len(rows) > 0
    # First session must only see prior Laplace smoothing (0 impressions)
    first_session_id = ds["sessions"][0]["meal_session_id"]
    first_rows = [r for r in rows if r["meal_session_id"] == first_session_id]
    assert all(r["hist_ctr"] == 0.25 and r["past_override_penalty"] == 0.0 for r in first_rows)

    store = OfflineFeatureStore(tmp_path / "features")
    saved = store.write_snapshot("sim_features_v1", rows)
    loaded = store.read_snapshot(saved)
    assert len(loaded) == len(rows)


def test_eval_metrics_and_promotion_gate():
    assert recall_at_k(["a", "b", "c", "d"], "c", k=3) == 1.0
    assert recall_at_k(["a", "b", "c", "d"], "d", k=3) == 0.0
    assert ndcg_at_k(["target", "x", "y"], "target", k=3) == 1.0
    assert mrr(["x", "target", "y"], "target") == 0.5

    metrics = evaluate_rankings([(["a", "b", "c"], "b"), (["a", "b", "c"], "a")])
    assert metrics["eval_sessions"] == 2
    assert metrics["recall_at_3"] == 1.0

    ok, _ = passes_promotion_gate(
        {"ndcg_at_3": 0.60, "recall_at_3": 0.80},
        {"ndcg_at_3": 0.65, "recall_at_3": 0.82},
    )
    assert ok is True

    fail, reason = passes_promotion_gate(
        {"ndcg_at_3": 0.60, "recall_at_3": 0.80},
        {"ndcg_at_3": 0.65, "recall_at_3": 0.75},
    )
    assert fail is False
    assert "Recall@3" in reason


def test_train_challenger_end_to_end():
    ds = simulate_household(days=180, seed=42)
    artifact = train_and_evaluate(ds["sessions"], model_version="2.0.0")
    assert artifact["model_name"] == "meal_ranker"
    assert artifact["model_version"] == "2.0.0"
    assert artifact["challenger_metrics"]["eval_sessions"] == 90
    assert "recall_at_3" in artifact["challenger_metrics"]
    assert "ndcg_at_3" in artifact["challenger_metrics"]
    assert artifact["validation_passed"] is True


def test_drift_monitor_detects_drift_and_stays_ok_when_stationary():
    drifted = simulate_household(days=360, seed=42, stationary=False)
    res_drift = analyze_drift(drifted["sessions"])
    assert res_drift["drift_detected"] is True
    assert res_drift["recommended_action"] == "retrain"

    stationary = simulate_household(days=360, seed=42, stationary=True)
    res_ok = analyze_drift(stationary["sessions"])
    assert res_ok["drift_detected"] is False
    assert res_ok["recommended_action"] == "ok"


def test_cloud_sync_ownership_and_version_gating(tmp_path: Path):
    eng = create_engine(f"sqlite:///{(tmp_path / 'registry.db').as_posix()}", future=True)
    store = ModelPointerStore(engine=eng)

    # Reject unvalidated artifact
    bad = {"model_name": "meal_ranker", "model_version": "2.0.0", "validation_passed": False}
    assert sync_model_artifact(store, bad, target_stage="shadow")["synced"] is False

    # Safe progression: shadow -> canary -> champion
    v2 = {
        "model_name": "meal_ranker",
        "model_version": "2.0.0",
        "validation_passed": True,
        "challenger_metrics": {"ndcg_at_3": 0.72},
    }
    assert sync_model_artifact(store, v2, target_stage="champion")["synced"] is False
    assert sync_model_artifact(store, v2, target_stage="shadow")["synced"] is True
    assert sync_model_artifact(store, v2, target_stage="canary")["synced"] is True
    assert sync_model_artifact(store, v2, target_stage="champion")["synced"] is True
    assert store.get_active("meal_ranker", "champion")["version"] == "2.0.0"

    # Reject older/equal version
    v19 = {**v2, "model_version": "1.9.0"}
    assert sync_model_artifact(store, v19, target_stage="shadow")["synced"] is False
    assert sync_model_artifact(store, v2, target_stage="shadow")["synced"] is False

    # Guard live meal state against stale & cross-household writes
    current = {
        "household_id": "family_main",
        "meal_session_id": "meal-2026-12-31-dinner",
        "updated_at": "2026-12-31T15:40:00+07:00",
    }
    stale = {**current, "updated_at": "2026-12-31T15:30:00+07:00"}
    cross_hh = {**current, "household_id": "sim_benchmark", "updated_at": "2026-12-31T15:50:00+07:00"}
    newer = {**current, "updated_at": "2026-12-31T15:50:00+07:00"}

    assert guard_meal_state_write(current, stale)[0] is False
    assert guard_meal_state_write(current, cross_hh)[0] is False
    assert guard_meal_state_write(current, newer)[0] is True
