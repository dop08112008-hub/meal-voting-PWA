from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import require_family_auth
from app.db.models import Member, PushSubscription
from app.db.session import get_db
from app.services.webpush import get_vapid_keys, send_household_push

router = APIRouter(tags=["push"])


class PushKeys(BaseModel):
    p256dh: str = Field(min_length=8)
    auth: str = Field(min_length=4)


class SubscribeRequest(BaseModel):
    member_id: str
    endpoint: str = Field(min_length=10)
    keys: PushKeys
    device_os: Literal["ios", "android", "other"] = "other"
    user_agent: str = ""


class UnsubscribeRequest(BaseModel):
    endpoint: str


class TestPushRequest(BaseModel):
    member_id: Optional[str] = None


@router.get("/push/vapid-public-key")
def get_public_key(settings: Settings = Depends(get_settings)):
    public_key, _ = get_vapid_keys(settings)
    return {"public_key": public_key}


@router.post("/push/subscribe")
def subscribe_push(
    body: SubscribeRequest,
    household_id: str = Depends(require_family_auth),
    db: Session = Depends(get_db),
):
    member = db.get(Member, body.member_id)
    if member is None or member.household_id != household_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy thành viên.")

    existing = db.scalars(
        select(PushSubscription).where(PushSubscription.endpoint == body.endpoint)
    ).first()

    if existing is None:
        db.add(
            PushSubscription(
                household_id=household_id,
                member_id=body.member_id,
                endpoint=body.endpoint,
                p256dh=body.keys.p256dh,
                auth=body.keys.auth,
                device_os=body.device_os,
                user_agent=body.user_agent[:250],
            )
        )
    else:
        existing.household_id = household_id
        existing.member_id = body.member_id
        existing.p256dh = body.keys.p256dh
        existing.auth = body.keys.auth
        existing.device_os = body.device_os
        existing.user_agent = body.user_agent[:250]
        existing.last_seen_at = datetime.now(timezone.utc)

    db.commit()
    return {"status": "subscribed", "member_id": body.member_id}


@router.delete("/push/subscribe")
def unsubscribe_push(
    body: UnsubscribeRequest,
    household_id: str = Depends(require_family_auth),
    db: Session = Depends(get_db),
):
    existing = db.scalars(
        select(PushSubscription).where(
            PushSubscription.endpoint == body.endpoint,
            PushSubscription.household_id == household_id,
        )
    ).first()
    if existing:
        db.delete(existing)
        db.commit()
    return {"status": "unsubscribed"}


@router.post("/push/test")
def test_push(
    body: TestPushRequest,
    household_id: str = Depends(require_family_auth),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    member_ids = [body.member_id] if body.member_id else None
    stats = send_household_push(
        db=db,
        settings=settings,
        household_id=household_id,
        title="Hôm Nay Ăn Gì? 🍚",
        body="Thông báo bữa ăn đã sẵn sàng trên thiết bị này!",
        notification_type="test",
        member_ids=member_ids,
    )
    return {"status": "ok", "push_stats": stats}
