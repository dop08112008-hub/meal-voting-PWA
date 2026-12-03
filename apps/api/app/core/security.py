import hashlib
import hmac
import time
from typing import Optional

from fastapi import Depends, Header, HTTPException, status

from app.core.config import Settings, get_settings


def create_family_token(household_id: str, settings: Settings) -> str:
    issued_at = str(int(time.time()))
    payload = f"{household_id}:{issued_at}"
    sig = hmac.new(
        settings.app_secret_key.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"{payload}:{sig}"


def verify_family_token(token: str, settings: Settings) -> Optional[str]:
    parts = token.split(":")
    if len(parts) != 3:
        return None
    household_id, issued_at, sig = parts
    payload = f"{household_id}:{issued_at}"
    expected = hmac.new(
        settings.app_secret_key.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    return household_id


def require_family_auth(
    x_family_token: Optional[str] = Header(default=None, alias="X-Family-Token"),
    x_family_pin: Optional[str] = Header(default=None, alias="X-Family-Pin"),
    settings: Settings = Depends(get_settings),
) -> str:
    if x_family_token:
        household_id = verify_family_token(x_family_token, settings)
        if household_id:
            return household_id
    if x_family_pin and hmac.compare_digest(x_family_pin.strip(), settings.family_pin.strip()):
        return settings.household_id
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Mã PIN hoặc phiên gia đình không hợp lệ.",
    )


def require_cron_secret(
    x_cron_secret: Optional[str] = Header(default=None, alias="X-Cron-Secret"),
    settings: Settings = Depends(get_settings),
) -> None:
    if not x_cron_secret or not hmac.compare_digest(
        x_cron_secret.strip(), settings.cron_secret.strip()
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid cron secret.",
        )
