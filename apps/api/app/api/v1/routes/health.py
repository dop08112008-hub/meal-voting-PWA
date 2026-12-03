from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.models import Dish, Member
from app.db.session import get_db

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    dish_count = db.scalar(
        select(func.count(Dish.id)).where(Dish.household_id == settings.household_id)
    )
    member_count = db.scalar(
        select(func.count(Member.id)).where(Member.household_id == settings.household_id)
    )
    return {
        "status": "ok",
        "household_id": settings.household_id,
        "dish_count": dish_count or 0,
        "member_count": member_count or 0,
        "redis_configured": bool(settings.redis_url),
        "db_dialect": db.bind.dialect.name if db.bind else "unknown",
    }
