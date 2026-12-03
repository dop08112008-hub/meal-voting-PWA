import uuid
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import require_family_auth
from app.data.vietnamese_dishes import compute_dish_embedding
from app.db.models import Dish
from app.db.session import get_db

router = APIRouter(tags=["dishes"])


class CreateDishRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    category: Literal["man", "canh", "xao", "don"]
    tags: list[str] = Field(default_factory=lambda: ["all_weather"])
    prep_minutes: int = Field(default=25, ge=5, le=180)
    is_vegetarian: bool = False
    spicy_level: int = Field(default=0, ge=0, le=3)
    description: str = Field(default="", max_length=300)
    created_by_member_id: Optional[str] = None


def _serialize_dish(d: Dish) -> dict:
    return {
        "id": d.id,
        "name": d.name,
        "category": d.category,
        "tags": d.tags or [],
        "prep_minutes": d.prep_minutes,
        "is_vegetarian": d.is_vegetarian,
        "spicy_level": d.spicy_level,
        "description": d.description,
        "is_custom": d.is_custom,
        "created_by_member_id": d.created_by_member_id,
    }


@router.get("/dishes")
def list_dishes(
    category: Optional[Literal["man", "canh", "xao", "don"]] = Query(default=None),
    q: Optional[str] = Query(default=None),
    household_id: str = Depends(require_family_auth),
    db: Session = Depends(get_db),
):
    stmt = select(Dish).where(Dish.household_id == household_id)
    if category:
        stmt = stmt.where(Dish.category == category)
    dishes = db.scalars(stmt.order_by(Dish.is_custom.desc(), Dish.name.asc())).all()
    if q:
        q_lower = q.strip().lower()
        dishes = [d for d in dishes if q_lower in d.name.lower() or q_lower in (d.description or "").lower()]
    return {"dishes": [_serialize_dish(d) for d in dishes], "total": len(dishes)}


@router.post("/dishes", status_code=status.HTTP_201_CREATED)
def create_dish(
    body: CreateDishRequest,
    household_id: str = Depends(require_family_auth),
    db: Session = Depends(get_db),
):
    tags = list(dict.fromkeys(body.tags or ["all_weather"]))
    if body.is_vegetarian and "chay" not in tags:
        tags.append("chay")
    embedding = compute_dish_embedding(
        category=body.category,
        tags=tags,
        prep_minutes=body.prep_minutes,
        is_vegetarian=body.is_vegetarian,
        spicy_level=body.spicy_level,
    )
    dish = Dish(
        id=f"dish_custom_{uuid.uuid4().hex[:8]}",
        household_id=household_id,
        name=body.name.strip(),
        category=body.category,
        tags=tags,
        prep_minutes=body.prep_minutes,
        is_vegetarian=body.is_vegetarian,
        spicy_level=body.spicy_level,
        description=body.description.strip(),
        embedding=embedding,
        is_custom=True,
        created_by_member_id=body.created_by_member_id,
    )
    db.add(dish)
    db.commit()
    db.refresh(dish)
    return _serialize_dish(dish)
