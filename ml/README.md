# ML & RecSys Loop — Phase 3 (`ml/`)

Self-contained Recommender System & MLOps pipeline for **Hôm Nay Ăn Gì?**, strictly isolated from live household data (`sim_benchmark` only for simulation/benchmarking).

## Modules

- **`simulator.py`** — 6–12 month `sim_benchmark` household simulator using the real 80 Vietnamese dishes, with seasonal weather shift and member taste drift.
- **`feature_store.py`** — Strictly causal candidate feature builder (`OfflineFeatureStore` Parquet/JSONL + `OnlineFeatureStore` Redis namespaced by `household_id`).
- **`eval_metrics.py`** — `Recall@3`, `NDCG@3`, `MRR`, and promotion gate (`passes_promotion_gate`).
- **`train_challenger.py`** — Time-ordered 75/25 hold-out trainer (LightGBM when installed, deterministic L2 Logistic Regression fallback) emitting versioned `ModelArtifact` dicts.
- **`drift_monitor.py`** — Numeric/categorical PSI (`temp_c`, `weather_bucket`) + `cook_override_rate` delta detector, plus optional Evidently AI report export.
- **`cloud_sync.py`** — Enforces Section 5.4 two-way sync ownership rules: model pointers advance only when validated and newer semver through `shadow` → `canary` → `champion`; live meal state rejects stale or cross-household writes.

## Quick Commands

```powershell
# Generate 180 days of synthetic sim_benchmark sessions
python -m ml.simulator --days 180 --seed 42 --out ml/artifacts/sim_benchmark.json

# Train & evaluate Challenger vs Champion v1
python -m ml.train_challenger --days 180 --seed 42 --out ml/artifacts/challenger_artifact.json

# Run drift check
python -m ml.drift_monitor --days 180

# Run Phase 3 unit tests
pytest ml/tests -v
```
