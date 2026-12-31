import sys
from pathlib import Path

from sqlalchemy import create_engine, text

DATA_PLATFORM_ROOT = Path(__file__).resolve().parents[1]
if str(DATA_PLATFORM_ROOT) not in sys.path:
    sys.path.insert(0, str(DATA_PLATFORM_ROOT))

from spark.silver_repo import SilverRepository, normalize_weather_bucket  # noqa: E402


def test_normalize_weather_bucket():
    assert normalize_weather_bucket("hot_weather") == "hot"
    assert normalize_weather_bucket("hot") == "hot"
    assert normalize_weather_bucket("rainy_cold") == "rainy_cool"
    assert normalize_weather_bucket("rainy_cool") == "rainy_cool"
    assert normalize_weather_bucket("rain") == "rainy_cool"
    assert normalize_weather_bucket("mild") == "mild"
    assert normalize_weather_bucket(None) == "mild"
    assert normalize_weather_bucket("") == "mild"


def test_silver_repository_idempotent_events_and_session_isolation(tmp_path: Path):
    eng = create_engine(f"sqlite:///{(tmp_path / 'silver.db').as_posix()}", future=True)
    repo = SilverRepository(engine=eng)

    events = [
        {
            "event_id": "ev-s-fam-1",
            "household_id": "family_main",
            "member_id": "member_anh",
            "session_id": "sess-1",
            "meal_session_id": "meal-2026-12-31-dinner",
            "event_type": "vote_cast",
            "device_os": "ios",
            "model_variant": "champion_v1",
            "schema_version": "1.0",
            "event_ts_vn": "2026-12-31T15:35:00+07:00",
            "event_date": "2026-12-31",
            "event_hour": 15,
            "meal_slot_inferred": "dinner",
            "dwell_ms": 2400,
            "session_dwell_ms": 2400,
            "scroll_depth_pct": 80.0,
            "menu_id": "combo_1",
            "weather_bucket": "hot_weather",
            "is_vegetarian_day": False,
            "payload": {"menu_id": "combo_1", "dwell_ms": 2400},
        },
        {
            "event_id": "ev-s-sim-1",
            "household_id": "sim_benchmark",
            "member_id": "sim_m1",
            "session_id": "sess-1",
            "meal_session_id": "meal-2026-12-31-dinner",
            "event_type": "wheel_spin",
            "device_os": "android",
            "model_variant": "champion_v1",
            "schema_version": "1.0",
            "event_ts_vn": "2026-12-31T15:36:00+07:00",
            "event_date": "2026-12-31",
            "event_hour": 15,
            "meal_slot_inferred": "dinner",
            "dwell_ms": 0,
            "session_dwell_ms": 0,
            "weather_bucket": "rainy_cold",
            "is_vegetarian_day": False,
            "payload": {},
        },
    ]

    first = repo.upsert_silver_events(events)
    assert first == {"inserted": 2, "skipped": 0}

    second = repo.upsert_silver_events(events)
    assert second == {"inserted": 0, "skipped": 2}

    sessions = [
        {
            "household_id": "family_main",
            "session_id": "sess-1",
            "member_id": "member_anh",
            "event_date": "2026-12-31",
            "device_os": "ios",
            "event_count": 1,
            "session_dwell_ms": 2400,
            "max_scroll_pct": 80.0,
            "had_vote": True,
            "had_wheel_spin": False,
            "weather_bucket": "hot_weather",
            "first_event_ts_vn": "2026-12-31T15:35:00+07:00",
            "last_event_ts_vn": "2026-12-31T15:35:00+07:00",
        },
        {
            "household_id": "sim_benchmark",
            "session_id": "sess-1",
            "member_id": "sim_m1",
            "event_date": "2026-12-31",
            "device_os": "android",
            "event_count": 1,
            "session_dwell_ms": 0,
            "max_scroll_pct": None,
            "had_vote": False,
            "had_wheel_spin": True,
            "weather_bucket": "rainy_cold",
            "first_event_ts_vn": "2026-12-31T15:36:00+07:00",
            "last_event_ts_vn": "2026-12-31T15:36:00+07:00",
        },
    ]
    assert repo.upsert_session_metrics(sessions) == 2

    # Update family_main session metric only; sim_benchmark must remain untouched
    updated_family = [{**sessions[0], "event_count": 3, "session_dwell_ms": 5000}]
    assert repo.upsert_session_metrics(updated_family) == 1

    with eng.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT household_id, event_count, session_dwell_ms, weather_bucket "
                "FROM silver_session_metrics ORDER BY household_id"
            )
        ).fetchall()
    assert rows == [
        ("family_main", 3, 5000, "hot"),
        ("sim_benchmark", 1, 0, "rainy_cool"),
    ]
