import json
from datetime import datetime, timedelta, timezone
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator

VN_TZ = timezone(timedelta(hours=7))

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

ALLOWED_HOUSEHOLDS = Literal["family_main", "sim_benchmark"]


class MobileEventV1(BaseModel):
    """Strict v1.0 contract matching apps/api/app/services/event_bus.py."""

    event_id: str = Field(min_length=1, max_length=64)
    household_id: ALLOWED_HOUSEHOLDS
    member_id: Optional[str] = Field(default=None, max_length=64)
    session_id: str = Field(min_length=1, max_length=80)
    meal_session_id: Optional[str] = Field(default=None, max_length=80)
    event_type: ALLOWED_EVENT_TYPES
    device_os: Literal["ios", "android", "other"] = "other"
    model_variant: str = Field(default="champion_v1", min_length=1, max_length=48)
    schema_version: Literal["1.0"] = "1.0"
    client_ts: str = Field(min_length=1, max_length=48)
    payload: dict[str, Any] = Field(default_factory=dict)

    @field_validator("client_ts")
    @classmethod
    def _validate_iso_ts(cls, value: str) -> str:
        normalized = value.replace("Z", "+00:00")
        parsed = datetime.fromisoformat(normalized)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=VN_TZ)
        return parsed.isoformat()

    def client_dt(self) -> datetime:
        return datetime.fromisoformat(self.client_ts.replace("Z", "+00:00"))

    def event_date_vn(self) -> str:
        return self.client_dt().astimezone(VN_TZ).strftime("%Y-%m-%d")


class DlqEnvelope(BaseModel):
    redis_msg_id: str
    raw_payload: str
    error_reason: str
    failed_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


def parse_stream_payload(fields: dict[Any, Any]) -> MobileEventV1:
    """Parse a Redis Streams message fields map and validate as MobileEventV1."""
    decoded: dict[str, Any] = {}
    for k, v in fields.items():
        key = k.decode("utf-8") if isinstance(k, bytes) else str(k)
        val = v.decode("utf-8") if isinstance(v, bytes) else v
        decoded[key] = val

    if "payload" not in decoded:
        raise ValueError("Missing 'payload' field in Redis stream message.")

    raw = decoded["payload"]
    if isinstance(raw, str):
        parsed = json.loads(raw)
    elif isinstance(raw, dict):
        parsed = raw
    else:
        raise ValueError(f"Unsupported payload type: {type(raw).__name__}")

    if not isinstance(parsed, dict):
        raise ValueError("Event JSON payload must be an object.")

    return MobileEventV1.model_validate(parsed)
