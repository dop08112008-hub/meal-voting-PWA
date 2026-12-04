from typing import Any, Optional

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import MealCheckin, MealSession, Member, MenuVote
from app.services.context import (
    fetch_weather_snapshot,
    get_default_meal_slot,
    get_lunar_snapshot,
    get_vn_now,
)
from app.services.recsys_champion import generate_daily_suggestions


def _resolve_default_cook_id(db: Session, household_id: str) -> Optional[str]:
    default_cook = db.scalars(
        select(Member).where(
            Member.household_id == household_id,
            Member.is_default_cook.is_(True),
        )
    ).first()
    if default_cook is not None:
        return default_cook.id
    first_member = db.scalars(select(Member).where(Member.household_id == household_id)).first()
    return first_member.id if first_member else None


async def get_or_create_meal_session(
    db: Session,
    settings: Settings,
    household_id: str,
    meal_slot: Optional[str] = None,
    meal_date: Optional[str] = None,
) -> MealSession:
    now_vn = get_vn_now()
    resolved_date = meal_date or now_vn.strftime("%Y-%m-%d")
    resolved_slot = meal_slot or get_default_meal_slot(now_vn)
    session_id = f"meal-{resolved_date}-{resolved_slot}-{household_id}"

    existing = db.scalars(
        select(MealSession).where(
            MealSession.household_id == household_id,
            MealSession.meal_date == resolved_date,
            MealSession.meal_slot == resolved_slot,
        )
    ).first()
    if existing is not None:
        if not existing.cook_member_id:
            existing.cook_member_id = _resolve_default_cook_id(db, household_id)
            db.commit()
            db.refresh(existing)
        return existing

    weather = await fetch_weather_snapshot(settings)
    lunar = get_lunar_snapshot(resolved_date)
    suggestions = generate_daily_suggestions(
        db=db,
        household_id=household_id,
        meal_session_id=session_id,
        weather_snapshot=weather,
        lunar_snapshot=lunar,
    )
    meal_session = MealSession(
        id=session_id,
        household_id=household_id,
        meal_date=resolved_date,
        meal_slot=resolved_slot,
        status="open",
        cook_member_id=_resolve_default_cook_id(db, household_id),
        voting_enabled=False,
        cook_mode="undecided",
        weather_snapshot=weather,
        lunar_snapshot=lunar,
        suggested_menus=suggestions,
    )
    db.add(meal_session)
    db.commit()
    db.refresh(meal_session)
    return meal_session


def serialize_meal_session(db: Session, meal_session: MealSession) -> dict[str, Any]:
    members = db.scalars(
        select(Member).where(Member.household_id == meal_session.household_id)
    ).all()
    member_map = {
        m.id: {
            "id": m.id,
            "name": m.name,
            "role_label": m.role_label,
            "avatar_emoji": m.avatar_emoji,
            "is_default_cook": bool(m.is_default_cook),
        }
        for m in members
    }

    checkins = db.scalars(
        select(MealCheckin).where(MealCheckin.meal_session_id == meal_session.id)
    ).all()
    checkin_map = {c.member_id: c for c in checkins}

    checkin_list = []
    counts = {"eating": 0, "late": 0, "not_eating": 0, "pending": 0}
    for m in members:
        c = checkin_map.get(m.id)
        if c:
            counts[c.status] = counts.get(c.status, 0) + 1
            checkin_list.append(
                {
                    "member_id": m.id,
                    "member_name": m.name,
                    "avatar_emoji": m.avatar_emoji,
                    "status": c.status,
                    "eta_time": c.eta_time,
                    "updated_at": c.updated_at.isoformat() if c.updated_at else None,
                }
            )
        else:
            counts["pending"] += 1
            checkin_list.append(
                {
                    "member_id": m.id,
                    "member_name": m.name,
                    "avatar_emoji": m.avatar_emoji,
                    "status": "pending",
                    "eta_time": None,
                    "updated_at": None,
                }
            )

    votes = db.scalars(
        select(MenuVote).where(MenuVote.meal_session_id == meal_session.id)
    ).all()
    votes_by_menu: dict[str, list[dict[str, Any]]] = {}
    for v in votes:
        voter = member_map.get(v.member_id, {"id": v.member_id, "name": v.member_id, "avatar_emoji": "🙂"})
        votes_by_menu.setdefault(v.menu_id, []).append(voter)

    menus_enriched = []
    for menu in meal_session.suggested_menus or []:
        mid = menu["menu_id"]
        voters = votes_by_menu.get(mid, [])
        menus_enriched.append(
            {
                **menu,
                "vote_count": len(voters),
                "voters": voters,
            }
        )

    cook_id = meal_session.cook_member_id or _resolve_default_cook_id(
        db, meal_session.household_id
    )
    cook_info = member_map.get(cook_id) if cook_id else None

    return {
        "id": meal_session.id,
        "household_id": meal_session.household_id,
        "meal_date": meal_session.meal_date,
        "meal_slot": meal_session.meal_slot,
        "status": meal_session.status,
        "cook_member_id": cook_id,
        "cook": cook_info,
        "voting_enabled": bool(meal_session.voting_enabled),
        "cook_mode": meal_session.cook_mode or "undecided",
        "weather": meal_session.weather_snapshot or {},
        "lunar": meal_session.lunar_snapshot or {},
        "suggested_menus": menus_enriched,
        "checkins": checkin_list,
        "headcount": counts,
        "total_eating": counts["eating"] + counts["late"],
        "final_menu": (
            {
                "menu_id": meal_session.final_menu_id,
                "title": meal_session.final_menu_title,
                "dish_ids": meal_session.final_dish_ids or [],
                "confirmed_by_member_id": meal_session.confirmed_by_member_id,
                "confirmation_mode": meal_session.confirmation_mode,
                "confirmed_at": meal_session.confirmed_at.isoformat()
                if meal_session.confirmed_at
                else None,
            }
            if meal_session.status == "finalized"
            else None
        ),
    }


def list_recent_finalized_meals(
    db: Session, household_id: str, limit: int = 14
) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(MealSession)
        .where(
            MealSession.household_id == household_id,
            MealSession.status == "finalized",
        )
        .order_by(desc(MealSession.meal_date), desc(MealSession.confirmed_at))
        .limit(limit)
    ).all()
    return [
        {
            "id": r.id,
            "meal_date": r.meal_date,
            "meal_slot": r.meal_slot,
            "final_menu_title": r.final_menu_title,
            "final_dish_ids": r.final_dish_ids or [],
            "confirmation_mode": r.confirmation_mode,
            "confirmed_by_member_id": r.confirmed_by_member_id,
            "confirmed_at": r.confirmed_at.isoformat() if r.confirmed_at else None,
        }
        for r in rows
    ]
