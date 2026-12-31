import json
import time
import uuid
from typing import Any, Literal, Optional

from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from redis import Redis
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import MobileEvent

ALLOWED_EVENT_TYPES = Literal[
    "app_open",
    "push_click",
    "checkin_submit",
    "menu_impression",
    "card_dwell",
    "card_swipe",
    "scroll_depth",
    "menu_tap",
    "vote_cast",
    "vote_change",
    "wheel_spin",
    "wheel_accept",
    "cook_confirm_suggestion",
    "cook_override_menu",
    "cook_announce_menu",
    "cook_open_voting",
    "cook_assign",
]


class MobileEventIn(BaseModel):
    event_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    household_id: Optional[str] = None
    member_id: Optional[str] = None
    session_id: str = Field(min_length=1, max_length=80)
    meal_session_id: Optional[str] = None
    event_type: ALLOWED_EVENT_TYPES
    device_os: Literal["ios", "android", "other"] = "other"
    model_variant: str = "champion_v1"
    schema_version: str = "1.0"
    client_ts: str = Field(min_length=1, max_length=48)
    payload: dict[str, Any] = Field(default_factory=dict)


_redis_client: Optional[Redis] = None
_redis_client_url: str = ""
_redis_disabled_until: float = 0.0


def _get_redis_client(settings: Settings) -> Optional[Redis]:
    global _redis_client, _redis_client_url, _redis_disabled_until
    if not settings.redis_url:
        return None
    if time.monotonic() < _redis_disabled_until:
        return None
    if _redis_client is not None and _redis_client_url == settings.redis_url:
        return _redis_client
    try:
        _redis_client = Redis.from_url(
            settings.redis_url,
            decode_responses=True,
            socket_connect_timeout=settings.redis_socket_timeout,
            socket_timeout=settings.redis_socket_timeout,
            max_connections=settings.redis_max_connections,
            health_check_interval=30,
        )
        _redis_client_url = settings.redis_url
        return _redis_client
    except Exception:
        _redis_client = None
        _redis_client_url = ""
        _redis_disabled_until = time.monotonic() + settings.redis_retry_cooldown_sec
        return None


def _mark_redis_unavailable(settings: Settings) -> None:
    global _redis_disabled_until
    _redis_disabled_until = time.monotonic() + settings.redis_retry_cooldown_sec


def ingest_mobile_events(
    db: Session,
    settings: Settings,
    household_id: str,
    events: list[MobileEventIn],
) -> dict[str, int]:
    accepted = 0
    deduplicated = 0
    streamed = 0
    seen_ids: set[str] = set()

    # Validate strict household isolation before mutating DB or streaming to Redis.
    for ev in events:
        if ev.household_id is not None and ev.household_id != household_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cross-household event ingestion is forbidden.",
            )

    redis_client = _get_redis_client(settings)

    for ev in events:
        if ev.event_id in seen_ids:
            deduplicated += 1
            continue
        seen_ids.add(ev.event_id)

        resolved_household = household_id
        row = MobileEvent(
            event_id=ev.event_id,
            household_id=resolved_household,
            member_id=ev.member_id,
            session_id=ev.session_id,
            meal_session_id=ev.meal_session_id,
            event_type=ev.event_type,
            device_os=ev.device_os,
            model_variant=ev.model_variant,
            schema_version=ev.schema_version,
            payload=ev.payload,
            client_ts=ev.client_ts,
            stream_pushed=False,
        )

        # Persist with a savepoint first so duplicate event_ids (including concurrent retries)
        # are deduplicated atomically and never double-pushed to Redis Streams.
        try:
            with db.begin_nested():
                db.add(row)
                db.flush()
        except IntegrityError:
            deduplicated += 1
            continue

        accepted += 1

        if redis_client is not None and time.monotonic() >= _redis_disabled_until:
            record_dict = {
                "event_id": ev.event_id,
                "household_id": resolved_household,
                "member_id": ev.member_id,
                "session_id": ev.session_id,
                "meal_session_id": ev.meal_session_id,
                "event_type": ev.event_type,
                "device_os": ev.device_os,
                "model_variant": ev.model_variant,
                "schema_version": ev.schema_version,
                "client_ts": ev.client_ts,
                "payload": ev.payload,
            }
            try:
                redis_client.xadd(
                    settings.redis_stream_key,
                    {"payload": json.dumps(record_dict, ensure_ascii=False)},
                )
                row.stream_pushed = True
                streamed += 1
            except Exception:
                _mark_redis_unavailable(settings)
                row.stream_pushed = False

    db.commit()
    return {"accepted": accepted, "deduplicated": deduplicated, "streamed": streamed}
