import uuid
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import require_family_auth
from app.db.models import Dish, MealCheckin, MealSession, Member, MenuVote
from app.db.session import get_db
from app.services.meal_service import (
    get_or_create_meal_session,
    list_recent_finalized_meals,
    serialize_meal_session,
)
from app.services.recsys_champion import resolve_top_suggestion, spin_wheel_menu
from app.services.webpush import send_household_push

router = APIRouter(tags=["meals"])


class CheckinRequest(BaseModel):
    member_id: str
    status: Literal["eating", "not_eating", "late"]
    eta_time: Optional[str] = Field(default=None, max_length=16)


class VoteRequest(BaseModel):
    member_id: str
    menu_id: str
    menu_title: Optional[str] = None
    dish_ids: list[str] = Field(default_factory=list)


class ProposeMenuRequest(BaseModel):
    member_id: str
    title: Optional[str] = Field(default=None, max_length=180)
    dish_ids: list[str] = Field(min_length=1, max_length=5)
    auto_vote: bool = True


class SpinWheelRequest(BaseModel):
    member_id: str
    exclude_dish_ids: list[str] = Field(default_factory=list)


class AssignCookRequest(BaseModel):
    cook_member_id: str
    set_as_default: bool = False


class VotingToggleRequest(BaseModel):
    member_id: str
    enabled: bool


class ConfirmMealRequest(BaseModel):
    member_id: str
    mode: Literal["accepted_suggestion", "cook_override", "cook_announced"]
    menu_id: Optional[str] = None
    custom_title: Optional[str] = Field(default=None, max_length=200)
    dish_ids: list[str] = Field(default_factory=list)


def _require_member(db: Session, household_id: str, member_id: str) -> Member:
    member = db.get(Member, member_id)
    if member is None or member.household_id != household_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy thành viên.")
    return member


def _require_meal_session(db: Session, household_id: str, session_id: str) -> MealSession:
    meal = db.get(MealSession, session_id)
    if meal is None or meal.household_id != household_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy phiên bữa ăn.")
    return meal


@router.get("/meals/current")
async def get_current_meal(
    slot: Optional[Literal["lunch", "dinner"]] = Query(default=None),
    meal_date: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    household_id: str = Depends(require_family_auth),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    meal = await get_or_create_meal_session(
        db=db,
        settings=settings,
        household_id=household_id,
        meal_slot=slot,
        meal_date=meal_date,
    )
    return serialize_meal_session(db, meal)


@router.get("/meals/history")
def get_meal_history(
    limit: int = Query(default=14, ge=1, le=60),
    household_id: str = Depends(require_family_auth),
    db: Session = Depends(get_db),
):
    return {"history": list_recent_finalized_meals(db, household_id, limit=limit)}


@router.post("/meals/{session_id}/checkin")
def submit_checkin(
    session_id: str,
    body: CheckinRequest,
    household_id: str = Depends(require_family_auth),
    db: Session = Depends(get_db),
):
    meal = _require_meal_session(db, household_id, session_id)
    _require_member(db, household_id, body.member_id)

    existing = db.scalars(
        select(MealCheckin).where(
            MealCheckin.meal_session_id == meal.id,
            MealCheckin.member_id == body.member_id,
        )
    ).first()
    eta = body.eta_time.strip() if (body.status == "late" and body.eta_time) else None

    if existing is None:
        db.add(
            MealCheckin(
                meal_session_id=meal.id,
                household_id=household_id,
                member_id=body.member_id,
                status=body.status,
                eta_time=eta,
            )
        )
    else:
        existing.status = body.status
        existing.eta_time = eta

    db.commit()
    return serialize_meal_session(db, meal)


@router.post("/meals/{session_id}/assign-cook")
def assign_cook(
    session_id: str,
    body: AssignCookRequest,
    household_id: str = Depends(require_family_auth),
    db: Session = Depends(get_db),
):
    meal = _require_meal_session(db, household_id, session_id)
    cook = _require_member(db, household_id, body.cook_member_id)
    meal.cook_member_id = cook.id

    if body.set_as_default:
        members = db.scalars(select(Member).where(Member.household_id == household_id)).all()
        for m in members:
            m.is_default_cook = m.id == cook.id

    db.commit()
    return serialize_meal_session(db, meal)


@router.post("/meals/{session_id}/voting")
def toggle_voting(
    session_id: str,
    body: VotingToggleRequest,
    household_id: str = Depends(require_family_auth),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    meal = _require_meal_session(db, household_id, session_id)
    actor = _require_member(db, household_id, body.member_id)
    if meal.cook_member_id and actor.id != meal.cook_member_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ người nấu bữa này mới có quyền mở hoặc tắt bình chọn.",
        )

    meal.voting_enabled = body.enabled
    meal.cook_mode = "voting" if body.enabled else "undecided"
    db.commit()

    if body.enabled:
        slot_vn = "Trưa" if meal.meal_slot == "lunch" else "Tối"
        send_household_push(
            db=db,
            settings=settings,
            household_id=household_id,
            title=f"Bình chọn bữa {slot_vn} đang mở 🗳️",
            body=f"{actor.avatar_emoji} {actor.name} đang hỏi ý kiến món ăn bữa {slot_vn}. Vào vote nhé!",
            notification_type="voting_opened",
        )

    return serialize_meal_session(db, meal)


@router.post("/meals/{session_id}/vote")
def submit_vote(
    session_id: str,
    body: VoteRequest,
    household_id: str = Depends(require_family_auth),
    db: Session = Depends(get_db),
):
    meal = _require_meal_session(db, household_id, session_id)
    _require_member(db, household_id, body.member_id)
    if not meal.voting_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Người nấu chưa mở bình chọn cho bữa này.",
        )

    matched = next(
        (m for m in (meal.suggested_menus or []) if m.get("menu_id") == body.menu_id),
        None,
    )
    resolved_title = (matched or {}).get("title") or body.menu_title or body.menu_id
    resolved_dishes = (matched or {}).get("dish_ids") or body.dish_ids

    existing = db.scalars(
        select(MenuVote).where(
            MenuVote.meal_session_id == meal.id,
            MenuVote.member_id == body.member_id,
        )
    ).first()
    prev_menu_id = existing.menu_id if existing else None

    if existing is None:
        db.add(
            MenuVote(
                meal_session_id=meal.id,
                household_id=household_id,
                member_id=body.member_id,
                menu_id=body.menu_id,
                menu_title=resolved_title,
                dish_ids=resolved_dishes,
            )
        )
    else:
        existing.menu_id = body.menu_id
        existing.menu_title = resolved_title
        existing.dish_ids = resolved_dishes

    db.commit()
    result = serialize_meal_session(db, meal)
    result["vote_meta"] = {"prev_menu_id": prev_menu_id, "voted_menu_id": body.menu_id}
    return result


@router.post("/meals/{session_id}/propose")
def propose_menu(
    session_id: str,
    body: ProposeMenuRequest,
    household_id: str = Depends(require_family_auth),
    db: Session = Depends(get_db),
):
    meal = _require_meal_session(db, household_id, session_id)
    member = _require_member(db, household_id, body.member_id)
    if not meal.voting_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Người nấu chưa mở bình chọn cho bữa này.",
        )

    dishes = db.scalars(
        select(Dish).where(Dish.household_id == household_id, Dish.id.in_(body.dish_ids))
    ).all()
    if not dishes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Không tìm thấy món hợp lệ.")

    dish_map = {d.id: d for d in dishes}
    ordered_dishes = [dish_map[d_id] for d_id in body.dish_ids if d_id in dish_map]
    title = (body.title or "").strip() or " · ".join(d.name for d in ordered_dishes)
    menu_id = f"proposed_{uuid.uuid4().hex[:6]}"

    new_menu = {
        "menu_id": menu_id,
        "title": title,
        "menu_type": "combo" if len(ordered_dishes) > 1 else "single",
        "dishes": [
            {
                "id": d.id,
                "name": d.name,
                "category": d.category,
                "tags": d.tags or [],
                "prep_minutes": d.prep_minutes,
                "is_vegetarian": d.is_vegetarian,
            }
            for d in ordered_dishes
        ],
        "dish_ids": [d.id for d in ordered_dishes],
        "score": 0.75,
        "prep_minutes": max(d.prep_minutes for d in ordered_dishes),
        "model_variant": "family_proposed",
        "is_custom": True,
        "proposed_by": member.name,
        "reason": f"{member.avatar_emoji} {member.name} đề xuất",
        "rank_position": len(meal.suggested_menus or []) + 1,
    }

    current_menus = list(meal.suggested_menus or [])
    current_menus.append(new_menu)
    meal.suggested_menus = current_menus

    if body.auto_vote:
        existing_vote = db.scalars(
            select(MenuVote).where(
                MenuVote.meal_session_id == meal.id,
                MenuVote.member_id == body.member_id,
            )
        ).first()
        if existing_vote is None:
            db.add(
                MenuVote(
                    meal_session_id=meal.id,
                    household_id=household_id,
                    member_id=body.member_id,
                    menu_id=menu_id,
                    menu_title=title,
                    dish_ids=[d.id for d in ordered_dishes],
                )
            )
        else:
            existing_vote.menu_id = menu_id
            existing_vote.menu_title = title
            existing_vote.dish_ids = [d.id for d in ordered_dishes]

    db.commit()
    return {"proposed_menu": new_menu, "meal": serialize_meal_session(db, meal)}


@router.post("/meals/{session_id}/spin-wheel")
def spin_wheel(
    session_id: str,
    body: SpinWheelRequest,
    household_id: str = Depends(require_family_auth),
    db: Session = Depends(get_db),
):
    _require_meal_session(db, household_id, session_id)
    _require_member(db, household_id, body.member_id)
    picked = spin_wheel_menu(db, household_id, exclude_dish_ids=body.exclude_dish_ids)
    return {"result": picked}


@router.post("/meals/{session_id}/confirm")
def confirm_meal(
    session_id: str,
    body: ConfirmMealRequest,
    household_id: str = Depends(require_family_auth),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    meal = _require_meal_session(db, household_id, session_id)
    cook = _require_member(db, household_id, body.member_id)
    if meal.cook_member_id and cook.id != meal.cook_member_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ người nấu bữa này mới có quyền chốt món.",
        )

    votes = db.scalars(select(MenuVote).where(MenuVote.meal_session_id == meal.id)).all()
    top_suggestion, was_tie, resolution_note = resolve_top_suggestion(meal, list(votes))

    if body.mode == "accepted_suggestion":
        chosen_menu_id = top_suggestion["menu_id"]
        chosen_title = top_suggestion["title"]
        chosen_dish_ids = top_suggestion.get("dish_ids", [])
    else:
        # cook_announced or cook_override: resolve chosen candidate menu_id, dish_ids, or custom_title
        matched = next(
            (m for m in (meal.suggested_menus or []) if m.get("menu_id") == body.menu_id),
            None,
        )
        prefix = "announced" if body.mode == "cook_announced" else "override"
        if matched:
            chosen_menu_id = matched["menu_id"]
            chosen_title = (body.custom_title or "").strip() or matched["title"]
            chosen_dish_ids = body.dish_ids or matched.get("dish_ids", [])
        elif body.dish_ids:
            dishes = db.scalars(
                select(Dish).where(Dish.household_id == household_id, Dish.id.in_(body.dish_ids))
            ).all()
            dish_map = {d.id: d for d in dishes}
            ordered = [dish_map[d_id] for d_id in body.dish_ids if d_id in dish_map]
            chosen_menu_id = f"{prefix}_{uuid.uuid4().hex[:6]}"
            chosen_title = (body.custom_title or "").strip() or " · ".join(d.name for d in ordered)
            chosen_dish_ids = [d.id for d in ordered]
        elif body.custom_title and body.custom_title.strip():
            chosen_menu_id = f"{prefix}_{uuid.uuid4().hex[:6]}"
            chosen_title = body.custom_title.strip()
            chosen_dish_ids = []
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Vui lòng chọn thực đơn hoặc nhập món người nấu quyết định.",
            )
        resolution_note = (
            f"{cook.name} thông báo món sẽ nấu."
            if body.mode == "cook_announced"
            else f"{cook.name} đã tự chốt món."
        )

    meal.status = "finalized"
    meal.cook_mode = "announce" if body.mode == "cook_announced" else meal.cook_mode
    meal.final_menu_id = chosen_menu_id
    meal.final_menu_title = chosen_title
    meal.final_dish_ids = chosen_dish_ids
    meal.confirmed_by_member_id = cook.id
    meal.confirmation_mode = body.mode
    meal.confirmed_at = datetime.now(timezone.utc)
    db.commit()

    serialized = serialize_meal_session(db, meal)
    slot_vn = "Trưa" if meal.meal_slot == "lunch" else "Tối"
    push_title = (
        f"{cook.name} báo nấu bữa {slot_vn}: {chosen_title}"
        if body.mode == "cook_announced"
        else f"Chốt bữa {slot_vn}: {chosen_title}"
    )
    push_stats = send_household_push(
        db=db,
        settings=settings,
        household_id=household_id,
        title=push_title,
        body=f"{cook.avatar_emoji} {cook.name} đã chốt thực đơn ({serialized['total_eating']} người ăn). {resolution_note}",
        notification_type="final",
    )

    serialized["confirmation_meta"] = {
        "was_tie_or_no_votes": was_tie,
        "resolution_note": resolution_note,
        "suggested_top1_menu_id": top_suggestion.get("menu_id"),
        "push_stats": push_stats,
    }
    return serialized
