"""Triggered ML Retrain DAG: Feature Store -> Challenger Train/Eval Gate -> Safe Cloud Sync."""

from __future__ import annotations

from datetime import datetime, timedelta

DAG_SPEC = {
    "dag_id": "cooking_ml_retrain",
    "schedule": None,  # Triggered by drift monitor or manual dispatch
    "catchup": False,
    "max_active_runs": 1,
    "tags": ["cooking", "mlops", "phase3"],
    "tasks": [
        {
            "task_id": "build_feature_store",
            "command": "python -m ml.simulator --days 180 --out /tmp/sim_benchmark.json",
        },
        {
            "task_id": "train_and_evaluate_challenger",
            "command": "python -m ml.train_challenger --days 180 --seed 42 --out /tmp/challenger_artifact.json",
        },
        {
            "task_id": "shadow_canary_cloud_sync",
            "command": "python -m ml.cloud_sync --artifact /tmp/challenger_artifact.json --stage shadow",
        },
    ],
    "edges": [
        ("build_feature_store", "train_and_evaluate_challenger"),
        ("train_and_evaluate_challenger", "shadow_canary_cloud_sync"),
    ],
}

try:
    from airflow import DAG
    from airflow.operators.bash import BashOperator

    with DAG(
        dag_id=DAG_SPEC["dag_id"],
        start_date=datetime(2026, 12, 1),
        schedule=DAG_SPEC["schedule"],
        catchup=DAG_SPEC["catchup"],
        max_active_runs=DAG_SPEC["max_active_runs"],
        default_args={"retries": 1, "retry_delay": timedelta(minutes=5)},
        tags=DAG_SPEC["tags"],
    ) as dag:
        operators = {
            spec["task_id"]: BashOperator(
                task_id=spec["task_id"],
                bash_command=spec["command"],
            )
            for spec in DAG_SPEC["tasks"]
        }
        for upstream, downstream in DAG_SPEC["edges"]:
            operators[upstream] >> operators[downstream]
except ImportError:
    dag = None
