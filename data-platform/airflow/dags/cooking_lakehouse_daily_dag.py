"""Daily Lakehouse ETL DAG: Redis -> Redpanda -> Bronze -> Silver -> Gold dbt -> Drift Check."""

from __future__ import annotations

from datetime import datetime, timedelta

DAG_SPEC = {
    "dag_id": "cooking_lakehouse_daily",
    "schedule": "0 16 * * *",  # 23:00 Asia/Ho_Chi_Minh (UTC+7)
    "catchup": False,
    "max_active_runs": 1,
    "tags": ["cooking", "lakehouse", "phase2"],
    "tasks": [
        {
            "task_id": "drain_redis_to_kafka",
            "command": "python -m ingestion.redis_to_kafka --once",
        },
        {
            "task_id": "write_kafka_to_bronze",
            "command": "python -m ingestion.kafka_to_bronze --once --batch-timeout-sec 10",
        },
        {
            "task_id": "capture_context_snapshots",
            "command": "python -m ingestion.context_snapshots --date {{ ds }}",
        },
        {
            "task_id": "run_pyspark_silver",
            "command": "python -m spark.bronze_to_silver --date {{ ds }}",
        },
        {
            "task_id": "run_dbt_gold_build",
            "command": "dbt build --project-dir /opt/airflow/dbt --profiles-dir /opt/airflow/dbt",
        },
        {
            "task_id": "run_drift_check",
            "command": "python -m ml.drift_monitor --days 180",
        },
    ],
    "edges": [
        ("drain_redis_to_kafka", "write_kafka_to_bronze"),
        ("write_kafka_to_bronze", "capture_context_snapshots"),
        ("capture_context_snapshots", "run_pyspark_silver"),
        ("run_pyspark_silver", "run_dbt_gold_build"),
        ("run_dbt_gold_build", "run_drift_check"),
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
        default_args={"retries": 2, "retry_delay": timedelta(minutes=2)},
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
