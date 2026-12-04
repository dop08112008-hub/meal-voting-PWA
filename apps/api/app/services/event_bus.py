import json
import uuid
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field
from redis import Redis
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
_redis_init_attempted = False


def _get_redis_client(settings: Settings) -> Optional[Redis]:
    global _redis_client, _redis_init_attempted
    if not settings.redis_url:
        return None
    if not _redis_init_attempted:
        _redis_init_attempted = True
        try:
            _redis_client = Redis.from_url(settings.redis_url, decode_responses=True, socket_timeout=2.0)
        except Exception:
            _redis_client = None
    return _redis_client


def ingest_mobile_events(
    db: Session,
    settings: Settings,
    household_id: str,
    events: list[MobileEventIn],
) -> dict[str, int]:
    accepted = 0
    deduplicated = 0
    streamed = 0
    redis_client = _get_redis_client(settings)
    seen_ids: set[str] = set()

    for ev in events:
        if ev.event_id in seen_ids or db.get(MobileEvent, ev.event_id) is not None:
            deduplicated += 1
            continue
        seen_ids.add(ev.event_id)

        resolved_household = ev.household_id or household_id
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

        pushed = False
        if redis_client is not None:
            try:
                redis_client.xadd(
                    settings.redis_stream_key,
                    {"payload": json.dumps(record_dict, ensure_ascii=False)},
                )
                pushed = True
                streamed += 1
            except Exception:
                pushed = False

        db.add(
            MobileEvent(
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
                stream_pushed=pushed,
            )
        )
        accepted += 1

    db.commit()
    return {"accepted": accepted, "deduplicated": deduplicated, "streamed": streamed}
