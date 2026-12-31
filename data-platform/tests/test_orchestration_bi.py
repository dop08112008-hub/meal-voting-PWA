import importlib.util
from pathlib import Path

DATA_PLATFORM_ROOT = Path(__file__).resolve().parents[1]
DAGS_DIR = DATA_PLATFORM_ROOT / "airflow" / "dags"
METABASE_SQL = DATA_PLATFORM_ROOT / "metabase" / "queries.sql"


def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_airflow_daily_lakehouse_dag_spec():
    mod = _load_module(DAGS_DIR / "cooking_lakehouse_daily_dag.py", "cooking_lakehouse_daily_dag")
    dag_spec = mod.DAG_SPEC
    assert dag_spec["dag_id"] == "cooking_lakehouse_daily"
    assert dag_spec["catchup"] is False
    assert dag_spec["max_active_runs"] == 1
    task_ids = [t["task_id"] for t in dag_spec["tasks"]]
    assert task_ids == [
        "drain_redis_to_kafka",
        "write_kafka_to_bronze",
        "capture_context_snapshots",
        "run_pyspark_silver",
        "run_dbt_gold_build",
        "run_drift_check",
    ]
    assert len(dag_spec["edges"]) == len(task_ids) - 1


def test_airflow_ml_retrain_dag_spec():
    mod = _load_module(DAGS_DIR / "cooking_ml_retrain_dag.py", "cooking_ml_retrain_dag")
    dag_spec = mod.DAG_SPEC
    assert dag_spec["dag_id"] == "cooking_ml_retrain"
    assert dag_spec["schedule"] is None
    task_ids = [t["task_id"] for t in dag_spec["tasks"]]
    assert task_ids == [
        "build_feature_store",
        "train_and_evaluate_challenger",
        "shadow_canary_cloud_sync",
    ]
    assert dag_spec["edges"] == [
        ("build_feature_store", "train_and_evaluate_challenger"),
        ("train_and_evaluate_challenger", "shadow_canary_cloud_sync"),
    ]


def test_metabase_queries_cover_gold_tables_with_household_isolation():
    assert METABASE_SQL.is_file()
    sql = METABASE_SQL.read_text(encoding="utf-8")
    for table in (
        "gold.fact_meal_checkin",
        "gold.fact_touch_event",
        "gold.dim_weather",
        "gold.dim_date_lunar",
        "gold.fact_meal_outcome",
        "gold.fact_rec_serving_log",
    ):
        assert table in sql, f"Missing table {table} in Metabase BI queries"
    assert sql.count("household_id IN ('family_main', 'sim_benchmark')") >= 4
