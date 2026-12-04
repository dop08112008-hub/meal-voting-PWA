from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import require_cron_secret
from app.db.models import MenuVote
from app.db.session import get_db
from app.services.meal_service import get_or_create_meal_session, serialize_meal_session
from app.services.recsys_champion import resolve_top_suggestion
from app.services.webpush import send_household_push

router = APIRouter(tags=["cron"])


@router.post("/cron/trigger", dependencies=[Depends(require_cron_secret)])
async def trigger_scheduled_notification(
    job: Literal["reminder", "cutoff"] = Query(...),
    slot: Literal["lunch", "dinner"] = Query(...),
    meal_date: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    household_id = settings.household_id
    meal = await get_or_create_meal_session(
        db=db,
        settings=settings,
        household_id=household_id,
        meal_slot=slot,
        meal_date=meal_date,
    )
    snapshot = serialize_meal_session(db, meal)
    slot_vn = "Trưa" if slot == "lunch" else "Tối"

    if meal.status == "finalized":
        return {
            "status": "already_finalized",
            "meal_session_id": meal.id,
            "meal_status": meal.status,
            "push_stats": {"sent": 0, "failed": 0, "pruned": 0},
        }

    if job == "reminder":
        pending_ids = [c["member_id"] for c in snapshot["checkins"] if c["status"] == "pending"]
        target_ids = pending_ids if pending_ids else None
        reminder_body = (
            "Còn 30 phút nữa chốt sổ! Bấm nhanh Có ăn / Ăn muộn và vote món nhé."
            if meal.voting_enabled
            else "Còn 30 phút nữa chốt sổ! Bấm nhanh Có ăn / Ăn muộn / Không ăn để người nấu biết nhé."
        )
        push_stats = send_household_push(
            db=db,
            settings=settings,
            household_id=household_id,
            title=f"Nhắc điểm danh bữa {slot_vn} ⏰",
            body=reminder_body,
            notification_type="reminder",
            member_ids=target_ids,
        )
        return {
            "status": "reminder_sent",
            "meal_session_id": meal.id,
            "meal_status": meal.status,
            "pending_member_ids": pending_ids,
            "push_stats": push_stats,
        }

    # Cutoff job (10:00 / 16:00): move session to awaiting_cook & notify family to confirm
    if meal.status == "open":
        meal.status = "awaiting_cook"
        db.commit()

    votes = db.scalars(select(MenuVote).where(MenuVote.meal_session_id == meal.id)).all()
    top_menu, _, _ = resolve_top_suggestion(meal, list(votes))
    cook_name = (snapshot.get("cook") or {}).get("name") or "Người nấu"
    late_list = [
        f"{c['member_name']} ({c['eta_time'] or 'muộn'})"
        for c in snapshot["checkins"]
        if c["status"] == "late"
    ]
    late_text = f" · Về muộn: {', '.join(late_list)}" if late_list else ""
    cutoff_body = (
        f"Gợi ý dẫn đầu: {top_menu['title']}{late_text}. {cook_name} mở app chốt món cho cả nhà nhé!"
        if meal.voting_enabled
        else f"Đã tổng hợp quân số{late_text}. {cook_name} mở app thông báo món sẽ nấu nhé!"
    )

    push_stats = send_household_push(
        db=db,
        settings=settings,
        household_id=household_id,
        title=f"Chốt sổ bữa {slot_vn}: {snapshot['total_eating']} người ăn 🍳",
        body=cutoff_body,
        notification_type="cutoff",
    )
    return {
        "status": "awaiting_cook",
        "meal_session_id": meal.id,
        "meal_status": meal.status,
        "top_suggestion": top_menu["title"],
        "push_stats": push_stats,
    }
