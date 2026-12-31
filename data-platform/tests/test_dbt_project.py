from pathlib import Path

DBT_ROOT = Path(__file__).resolve().parents[1] / "dbt"

EXPECTED_DIMENSIONS = [
    "dim_member.sql",
    "dim_dish.sql",
    "dim_menu_combo.sql",
    "dim_date_lunar.sql",
    "dim_weather.sql",
]

EXPECTED_FACTS = [
    "fact_touch_event.sql",
    "fact_meal_checkin.sql",
    "fact_menu_vote.sql",
    "fact_meal_outcome.sql",
    "fact_rec_serving_log.sql",
]

EXPECTED_SINGULAR_TESTS = [
    "assert_household_isolation.sql",
    "assert_silver_to_gold_event_parity.sql",
]


def test_dbt_core_files_exist():
    for rel in (
        "dbt_project.yml",
        "profiles.yml",
        "Dockerfile",
        "macros/generate_schema_name.sql",
        "models/staging/sources.yml",
        "models/staging/stg_mobile_events.sql",
        "models/marts/schema.yml",
    ):
        assert (DBT_ROOT / rel).is_file(), f"Missing dbt file: {rel}"


def test_all_gold_dimensions_and_facts_present():
    for name in EXPECTED_DIMENSIONS:
        path = DBT_ROOT / "models" / "marts" / "dimensions" / name
        assert path.is_file(), f"Missing dimension model: {name}"
        assert path.read_text(encoding="utf-8").strip()

    for name in EXPECTED_FACTS:
        path = DBT_ROOT / "models" / "marts" / "facts" / name
        assert path.is_file(), f"Missing fact model: {name}"
        assert path.read_text(encoding="utf-8").strip()


def test_isolation_and_parity_tests_and_schema_coverage():
    for name in EXPECTED_SINGULAR_TESTS:
        path = DBT_ROOT / "tests" / name
        assert path.is_file(), f"Missing singular test: {name}"
        content = path.read_text(encoding="utf-8")
        assert "family_main" in content and "sim_benchmark" in content

    schema_text = (DBT_ROOT / "models" / "marts" / "schema.yml").read_text(encoding="utf-8")
    for model_name in [p.removesuffix(".sql") for p in EXPECTED_DIMENSIONS + EXPECTED_FACTS]:
        assert f"name: {model_name}" in schema_text, f"Model {model_name} missing from schema.yml"
    assert "relationships:" in schema_text
    assert "accepted_values:" in schema_text
