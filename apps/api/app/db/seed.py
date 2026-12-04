from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.data.vietnamese_dishes import VIETNAMESE_DISHES, compute_dish_embedding
from app.db.models import Dish, Household, Member, ModelRegistry

DEFAULT_MEMBERS = [
    {"id": "member_ba", "name": "Ba", "role_label": "Ba", "avatar_emoji": "👨", "is_default_cook": False},
    {"id": "member_me", "name": "Mẹ", "role_label": "Mẹ", "avatar_emoji": "👩", "is_default_cook": True},
    {"id": "member_anh", "name": "Anh", "role_label": "Anh", "avatar_emoji": "🧑", "is_default_cook": False},
    {"id": "member_em", "name": "Em", "role_label": "Em", "avatar_emoji": "👧", "is_default_cook": False},
]


def ensure_seed_data(db: Session, settings: Settings) -> dict[str, int]:
    """Idempotently seed household, default members, 80 Vietnamese dishes, and Champion v1 registry."""
    household = db.get(Household, settings.household_id)
    if household is None:
        household = Household(
            id=settings.household_id,
            name="Gia đình mình",
            city=settings.weather_city,
        )
        db.add(household)
        db.flush()

    existing_member_ids = set(
        db.scalars(select(Member.id).where(Member.household_id == settings.household_id)).all()
    )
    members_added = 0
    if not existing_member_ids:
        for m in DEFAULT_MEMBERS:
            db.add(
                Member(
                    id=m["id"],
                    household_id=settings.household_id,
                    name=m["name"],
                    role_label=m["role_label"],
                    avatar_emoji=m["avatar_emoji"],
                    is_default_cook=bool(m["is_default_cook"]),
                )
            )
            members_added += 1
    else:
        has_default_cook = db.scalars(
            select(Member).where(
                Member.household_id == settings.household_id,
                Member.is_default_cook.is_(True),
            )
        ).first()
        if has_default_cook is None:
            me = db.get(Member, "member_me")
            if me is not None and me.household_id == settings.household_id:
                me.is_default_cook = True

    existing_dish_ids = set(
        db.scalars(select(Dish.id).where(Dish.household_id == settings.household_id)).all()
    )
    dishes_added = 0
    for item in VIETNAMESE_DISHES:
        if item["id"] in existing_dish_ids:
            continue
        embedding = compute_dish_embedding(
            category=item["category"],
            tags=item["tags"],
            prep_minutes=item["prep_minutes"],
            is_vegetarian=item["is_vegetarian"],
            spicy_level=item["spicy_level"],
        )
        db.add(
            Dish(
                id=item["id"],
                household_id=settings.household_id,
                name=item["name"],
                category=item["category"],
                tags=item["tags"],
                prep_minutes=item["prep_minutes"],
                is_vegetarian=item["is_vegetarian"],
                spicy_level=item["spicy_level"],
                description=item["description"],
                embedding=embedding,
                is_custom=False,
            )
        )
        dishes_added += 1

    existing_model = db.scalars(
        select(ModelRegistry).where(ModelRegistry.stage == "champion")
    ).first()
    if existing_model is None:
        db.add(
            ModelRegistry(
                model_name="champion_v1_contextual_pgvector",
                version="1.0.0",
                stage="champion",
                metrics={"note": "Contextual heuristic + recency decay + 16d pgvector cosine"},
            )
        )

    db.commit()
    return {"members_added": members_added, "dishes_added": dishes_added}
