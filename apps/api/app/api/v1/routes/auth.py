import hmac
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import create_family_token, require_family_auth
from app.db.models import Member
from app.db.session import get_db

router = APIRouter(tags=["auth"])


class VerifyPinRequest(BaseModel):
    pin: str = Field(min_length=4, max_length=12)


class CreateMemberRequest(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    role_label: str = Field(default="Thành viên", max_length=40)
    avatar_emoji: str = Field(default="🙂", max_length=16)


@router.post("/auth/verify-pin")
def verify_pin(
    body: VerifyPinRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    if not hmac.compare_digest(body.pin.strip(), settings.family_pin.strip()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Mã PIN chưa đúng. Thử lại nhé!",
        )

    token = create_family_token(settings.household_id, settings)
    members = db.scalars(
        select(Member).where(Member.household_id == settings.household_id)
    ).all()
    return {
        "household_id": settings.household_id,
        "token": token,
        "members": [
            {
                "id": m.id,
                "name": m.name,
                "role_label": m.role_label,
                "avatar_emoji": m.avatar_emoji,
                "is_default_cook": bool(m.is_default_cook),
            }
            for m in members
        ],
    }


@router.get("/members")
def list_members(
    household_id: str = Depends(require_family_auth),
    db: Session = Depends(get_db),
):
    members = db.scalars(select(Member).where(Member.household_id == household_id)).all()
    return {
        "members": [
            {
                "id": m.id,
                "name": m.name,
                "role_label": m.role_label,
                "avatar_emoji": m.avatar_emoji,
                "is_default_cook": bool(m.is_default_cook),
            }
            for m in members
        ]
    }


@router.post("/members", status_code=status.HTTP_201_CREATED)
def create_member(
    body: CreateMemberRequest,
    household_id: str = Depends(require_family_auth),
    db: Session = Depends(get_db),
):
    member = Member(
        id=f"member_{uuid.uuid4().hex[:8]}",
        household_id=household_id,
        name=body.name.strip(),
        role_label=body.role_label.strip() or body.name.strip(),
        avatar_emoji=body.avatar_emoji.strip() or "🙂",
        is_default_cook=False,
    )
    db.add(member)
    db.commit()
    db.refresh(member)
    return {
        "id": member.id,
        "name": member.name,
        "role_label": member.role_label,
        "avatar_emoji": member.avatar_emoji,
        "is_default_cook": bool(member.is_default_cook),
    }
