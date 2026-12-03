import base64
import json
from typing import Any, Optional

from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid01
from pywebpush import WebPushException, webpush
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import PushSubscription

_RUNTIME_VAPID_KEYS: Optional[tuple[str, str]] = None


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def generate_vapid_keypair() -> tuple[str, str]:
    """Generate a VAPID P-256 (public_b64url, private_b64url) pair compatible with pywebpush & browsers."""
    vapid = Vapid01()
    vapid.generate_keys()
    raw_pub = vapid.public_key.public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )
    raw_priv = vapid.private_key.private_numbers().private_value.to_bytes(32, "big")
    return _b64url_encode(raw_pub), _b64url_encode(raw_priv)


def get_vapid_keys(settings: Settings) -> tuple[str, str]:
    global _RUNTIME_VAPID_KEYS
    if settings.vapid_public_key and settings.vapid_private_key:
        return settings.vapid_public_key.strip(), settings.vapid_private_key.strip()
    if _RUNTIME_VAPID_KEYS is None:
        _RUNTIME_VAPID_KEYS = generate_vapid_keypair()
    return _RUNTIME_VAPID_KEYS


def send_push_to_subscriptions(
    db: Session,
    settings: Settings,
    subscriptions: list[PushSubscription],
    title: str,
    body: str,
    notification_type: str,
    url: str = "/",
    extra_data: Optional[dict[str, Any]] = None,
) -> dict[str, int]:
    if not subscriptions:
        return {"sent": 0, "failed": 0, "pruned": 0}

    _, priv_key = get_vapid_keys(settings)
    payload = json.dumps(
        {
            "title": title,
            "body": body,
            "notification_type": notification_type,
            "url": f"{url}?from_push={notification_type}",
            "data": extra_data or {},
        },
        ensure_ascii=False,
    )

    sent = 0
    failed = 0
    pruned = 0
    for sub in subscriptions:
        sub_info = {
            "endpoint": sub.endpoint,
            "keys": {"p256dh": sub.p256dh, "auth": sub.auth},
        }
        try:
            webpush(
                subscription_info=sub_info,
                data=payload,
                vapid_private_key=priv_key,
                vapid_claims={"sub": settings.vapid_subject},
                ttl=1800,
            )
            sent += 1
        except WebPushException as exc:
            status_code = getattr(getattr(exc, "response", None), "status_code", None)
            if status_code in {404, 410}:
                db.delete(sub)
                pruned += 1
            else:
                failed += 1
        except Exception:
            failed += 1

    if pruned > 0:
        db.commit()
    return {"sent": sent, "failed": failed, "pruned": pruned}


def send_household_push(
    db: Session,
    settings: Settings,
    household_id: str,
    title: str,
    body: str,
    notification_type: str,
    member_ids: Optional[list[str]] = None,
) -> dict[str, int]:
    stmt = select(PushSubscription).where(PushSubscription.household_id == household_id)
    if member_ids is not None:
        if not member_ids:
            return {"sent": 0, "failed": 0, "pruned": 0}
        stmt = stmt.where(PushSubscription.member_id.in_(member_ids))
    subs = db.scalars(stmt).all()
    return send_push_to_subscriptions(
        db=db,
        settings=settings,
        subscriptions=list(subs),
        title=title,
        body=body,
        notification_type=notification_type,
    )
