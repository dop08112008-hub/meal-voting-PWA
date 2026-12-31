import os
import sys
from pathlib import Path

# Ensure apps/api is importable
API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

# Configure isolated test DB before importing app modules
TEST_DB_PATH = API_ROOT / "test_cooking.db"
if TEST_DB_PATH.exists():
    TEST_DB_PATH.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"
os.environ["REDIS_URL"] = ""
os.environ["FAMILY_PIN"] = "1234"
os.environ["CRON_SECRET"] = "test-cron-secret"
os.environ["HOUSEHOLD_ID"] = "family_main"

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings

get_settings.cache_clear()

from app.main import app  # noqa: E402
from app.services import context as context_svc  # noqa: E402


@pytest.fixture(autouse=True)
def _mock_external_weather_and_push(monkeypatch):
    async def fake_weather(_settings):
        return {
            "city": "TP. Hồ Chí Minh",
            "temp_c": 33.2,
            "humidity": 68,
            "rain_mm": 0.0,
            "weather_code": 1,
            "bucket": "hot_weather",
            "label": "Trời nắng nóng",
            "source": "mock",
        }

    monkeypatch.setattr(context_svc, "fetch_weather_snapshot", fake_weather)
    monkeypatch.setattr("app.services.meal_service.fetch_weather_snapshot", fake_weather)


@pytest.fixture()
def client():
    with TestClient(app) as tc:
        yield tc


def _auth_headers(client: TestClient) -> dict[str, str]:
    res = client.post("/api/v1/auth/verify-pin", json={"pin": "1234"})
    assert res.status_code == 200
    token = res.json()["token"]
    return {"X-Family-Token": token}


def test_health_and_seed_80_dishes(client: TestClient):
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["dish_count"] == 80
    assert data["member_count"] >= 4


def test_pin_auth_and_create_member(client: TestClient):
    bad = client.post("/api/v1/auth/verify-pin", json={"pin": "9999"})
    assert bad.status_code == 401

    ok = client.post("/api/v1/auth/verify-pin", json={"pin": "1234"})
    assert ok.status_code == 200
    body = ok.json()
    assert len(body["members"]) >= 4

    headers = {"X-Family-Token": body["token"]}
    created = client.post(
        "/api/v1/members",
        json={"name": "Bà Nội", "role_label": "Bà", "avatar_emoji": "👵"},
        headers=headers,
    )
    assert created.status_code == 201
    assert created.json()["name"] == "Bà Nội"


def test_dishes_list_and_custom_dish(client: TestClient):
    headers = _auth_headers(client)
    res = client.get("/api/v1/dishes?category=canh", headers=headers)
    assert res.status_code == 200
    assert res.json()["total"] == 18

    created = client.post(
        "/api/v1/dishes",
        json={
            "name": "Canh mướp đắng nhồi chả cá",
            "category": "canh",
            "tags": ["hot_weather", "seafood"],
            "prep_minutes": 25,
            "is_vegetarian": False,
            "spicy_level": 0,
            "description": "Món nhà hay nấu cuối tuần",
            "created_by_member_id": "member_me",
        },
        headers=headers,
    )
    assert created.status_code == 201
    assert created.json()["is_custom"] is True


def test_checkin_vote_propose_and_cook_confirm_with_winner(client: TestClient):
    headers = _auth_headers(client)
    meal = client.get("/api/v1/meals/current?slot=lunch&meal_date=2026-12-03", headers=headers)
    assert meal.status_code == 200
    data = meal.json()
    session_id = data["id"]
    assert data["cook_member_id"] == "member_me"
    assert data["cook"]["name"] == "Mẹ"
    assert data["voting_enabled"] is False
    assert len(data["suggested_menus"]) == 3
    assert data["lunar"]["lunar_day"] > 0

    # Check-ins (including custom late time)
    c1 = client.post(
        f"/api/v1/meals/{session_id}/checkin",
        json={"member_id": "member_ba", "status": "eating"},
        headers=headers,
    )
    assert c1.status_code == 200
    c2 = client.post(
        f"/api/v1/meals/{session_id}/checkin",
        json={"member_id": "member_anh", "status": "late", "eta_time": "14:20"},
        headers=headers,
    )
    assert c2.status_code == 200
    assert c2.json()["total_eating"] == 2

    # Voting is rejected while cook hasn't opened voting
    second_menu = data["suggested_menus"][1]
    blocked_vote = client.post(
        f"/api/v1/meals/{session_id}/vote",
        json={"member_id": "member_ba", "menu_id": second_menu["menu_id"]},
        headers=headers,
    )
    assert blocked_vote.status_code == 400

    # Non-cook cannot open voting or confirm meal
    non_cook_toggle = client.post(
        f"/api/v1/meals/{session_id}/voting",
        json={"member_id": "member_ba", "enabled": True},
        headers=headers,
    )
    assert non_cook_toggle.status_code == 403

    non_cook_confirm = client.post(
        f"/api/v1/meals/{session_id}/confirm",
        json={"member_id": "member_ba", "mode": "accepted_suggestion"},
        headers=headers,
    )
    assert non_cook_confirm.status_code == 403

    # Cook opens voting for family input
    opened = client.post(
        f"/api/v1/meals/{session_id}/voting",
        json={"member_id": "member_me", "enabled": True},
        headers=headers,
    )
    assert opened.status_code == 200
    assert opened.json()["voting_enabled"] is True

    # Two votes for second menu -> clear vote winner
    v1 = client.post(
        f"/api/v1/meals/{session_id}/vote",
        json={"member_id": "member_ba", "menu_id": second_menu["menu_id"]},
        headers=headers,
    )
    assert v1.status_code == 200
    v2 = client.post(
        f"/api/v1/meals/{session_id}/vote",
        json={"member_id": "member_me", "menu_id": second_menu["menu_id"]},
        headers=headers,
    )
    assert v2.status_code == 200

    # Cook confirms suggestion -> locks clear vote winner
    confirm = client.post(
        f"/api/v1/meals/{session_id}/confirm",
        json={"member_id": "member_me", "mode": "accepted_suggestion"},
        headers=headers,
    )
    assert confirm.status_code == 200
    c_body = confirm.json()
    assert c_body["status"] == "finalized"
    assert c_body["final_menu"]["menu_id"] == second_menu["menu_id"]
    assert c_body["confirmation_meta"]["was_tie_or_no_votes"] is False


def test_tie_or_no_votes_falls_back_to_recsys_top1_and_assign_cook_override(client: TestClient):
    headers = _auth_headers(client)
    meal = client.get("/api/v1/meals/current?slot=dinner&meal_date=2026-12-04", headers=headers).json()
    session_id = meal["id"]
    top1_recsys = max(meal["suggested_menus"], key=lambda m: m["score"])

    # Cron cutoff moves session to awaiting_cook
    cron_res = client.post(
        "/api/v1/cron/trigger?job=cutoff&slot=dinner&meal_date=2026-12-04",
        headers={"X-Cron-Secret": "test-cron-secret"},
    )
    assert cron_res.status_code == 200
    assert cron_res.json()["meal_status"] == "awaiting_cook"

    # Confirm accepted_suggestion with zero votes -> selects RecSys Top-1
    confirm = client.post(
        f"/api/v1/meals/{session_id}/confirm",
        json={"member_id": "member_me", "mode": "accepted_suggestion"},
        headers=headers,
    ).json()
    assert confirm["status"] == "finalized"
    assert confirm["final_menu"]["menu_id"] == top1_recsys["menu_id"]
    assert confirm["confirmation_meta"]["was_tie_or_no_votes"] is True

    # Assign cook to member_ba on another day, then announce menu directly without voting
    meal2 = client.get("/api/v1/meals/current?slot=lunch&meal_date=2026-12-05", headers=headers).json()
    assigned = client.post(
        f"/api/v1/meals/{meal2['id']}/assign-cook",
        json={"cook_member_id": "member_ba", "set_as_default": False},
        headers=headers,
    )
    assert assigned.status_code == 200
    assert assigned.json()["cook_member_id"] == "member_ba"

    announced = client.post(
        f"/api/v1/meals/{meal2['id']}/confirm",
        json={
            "member_id": "member_ba",
            "mode": "cook_announced",
            "dish_ids": ["dish_001", "dish_033"],
            "custom_title": "Thịt kho tàu · Canh chua cá lóc",
        },
        headers=headers,
    )
    assert announced.status_code == 200
    assert announced.json()["voting_enabled"] is False
    assert announced.json()["final_menu"]["confirmation_mode"] == "cook_announced"
    assert announced.json()["final_menu"]["title"] == "Thịt kho tàu · Canh chua cá lóc"


def test_wheel_spin_propose_and_mobile_event_batch(client: TestClient):
    headers = _auth_headers(client)
    meal = client.get("/api/v1/meals/current?slot=lunch&meal_date=2026-12-06", headers=headers).json()
    session_id = meal["id"]

    # Cook opens voting so wheel result can be proposed to ballot
    client.post(
        f"/api/v1/meals/{session_id}/voting",
        json={"member_id": "member_me", "enabled": True},
        headers=headers,
    )

    spin = client.post(
        f"/api/v1/meals/{session_id}/spin-wheel",
        json={"member_id": "member_anh"},
        headers=headers,
    )
    assert spin.status_code == 200
    picked = spin.json()["result"]
    assert len(picked["dish_ids"]) >= 1

    propose = client.post(
        f"/api/v1/meals/{session_id}/propose",
        json={
            "member_id": "member_anh",
            "title": picked["title"],
            "dish_ids": picked["dish_ids"],
            "auto_vote": True,
        },
        headers=headers,
    )
    assert propose.status_code == 200
    assert len(propose.json()["meal"]["suggested_menus"]) == 4

    batch = client.post(
        "/api/v1/events/batch",
        json={
            "events": [
                {
                    "event_id": "ev-test-001",
                    "member_id": "member_anh",
                    "session_id": "sess-test-1",
                    "meal_session_id": session_id,
                    "event_type": "card_dwell",
                    "device_os": "ios",
                    "model_variant": "champion_v1",
                    "schema_version": "1.0",
                    "client_ts": "2026-12-06T10:15:00+07:00",
                    "payload": {"menu_id": "combo_1", "dwell_ms": 3400},
                },
                {
                    "event_id": "ev-test-001",
                    "member_id": "member_anh",
                    "session_id": "sess-test-1",
                    "meal_session_id": session_id,
                    "event_type": "card_dwell",
                    "device_os": "ios",
                    "model_variant": "champion_v1",
                    "schema_version": "1.0",
                    "client_ts": "2026-12-06T10:15:00+07:00",
                    "payload": {"menu_id": "combo_1", "dwell_ms": 3400},
                },
            ]
        },
        headers=headers,
    )
    assert batch.status_code == 200
    assert batch.json()["accepted"] == 1
    assert batch.json()["deduplicated"] == 1


def test_vapid_public_key_and_cron_reminder(client: TestClient):
    pub = client.get("/api/v1/push/vapid-public-key")
    assert pub.status_code == 200
    assert len(pub.json()["public_key"]) > 20

    rem = client.post(
        "/api/v1/cron/trigger?job=reminder&slot=lunch&meal_date=2026-12-07",
        headers={"X-Cron-Secret": "test-cron-secret"},
    )
    assert rem.status_code == 200
    assert rem.json()["status"] == "reminder_sent"
    assert rem.json()["meal_status"] == "open"


def test_normalize_database_url_and_cors_trailing_slash():
    from app.core.config import Settings
    from app.db.session import normalize_database_url

    assert (
        normalize_database_url("postgres://user:pw@host:5432/db")
        == "postgresql+psycopg://user:pw@host:5432/db"
    )
    assert (
        normalize_database_url("postgresql://user:pw@host:5432/db?sslmode=require")
        == "postgresql+psycopg://user:pw@host:5432/db?sslmode=require"
    )
    assert (
        normalize_database_url("postgresql+psycopg://user:pw@host:5432/db")
        == "postgresql+psycopg://user:pw@host:5432/db"
    )
    assert normalize_database_url("sqlite:///./cooking_dev.db") == "sqlite:///./cooking_dev.db"

    s = Settings(cors_origins="https://my-app.vercel.app/, http://localhost:5173/ ")
    assert s.cors_origin_list == ["https://my-app.vercel.app", "http://localhost:5173"]


def test_cross_household_event_ingestion_rejected(client: TestClient):
    headers = _auth_headers(client)

    bad = client.post(
        "/api/v1/events/batch",
        json={
            "events": [
                {
                    "event_id": "ev-cross-household-001",
                    "household_id": "sim_benchmark",
                    "member_id": "member_anh",
                    "session_id": "sess-cross-1",
                    "event_type": "app_open",
                    "device_os": "android",
                    "model_variant": "champion_v1",
                    "schema_version": "1.0",
                    "client_ts": "2026-12-31T10:00:00+07:00",
                    "payload": {},
                }
            ]
        },
        headers=headers,
    )
    assert bad.status_code == 403


def test_db_pool_defaults_and_sqlite_engine_build():
    from app.core.config import Settings
    from app.db.session import _build_engine

    s = Settings()
    assert s.db_pool_size == 3
    assert s.db_max_overflow == 2
    assert s.db_pool_timeout == 15
    assert s.db_pool_recycle == 300
    assert s.redis_max_connections == 4
    assert s.redis_retry_cooldown_sec == 30

    sqlite_eng = _build_engine("sqlite:///:memory:", s)
    assert sqlite_eng.dialect.name == "sqlite"
    sqlite_eng.dispose()
