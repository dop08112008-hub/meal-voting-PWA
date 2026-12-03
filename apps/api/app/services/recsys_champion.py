import math
import random
from collections import Counter
from typing import Any, Optional

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.db.models import Dish, EMBEDDING_DIM, MealCheckin, MealSession, MenuVote


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _compute_recent_dish_penalties(
    db: Session, household_id: str, limit: int = 7
) -> dict[str, float]:
    recent_meals = db.scalars(
        select(MealSession)
        .where(
            MealSession.household_id == household_id,
            MealSession.status == "finalized",
            MealSession.final_dish_ids.is_not(None),
        )
        .order_by(desc(MealSession.meal_date), desc(MealSession.created_at))
        .limit(limit)
    ).all()

    penalties: dict[str, float] = {}
    for idx, meal in enumerate(recent_meals):
        decay = 1.0 * (0.72**idx)
        for d_id in meal.final_dish_ids or []:
            penalties[d_id] = max(penalties.get(d_id, 0.0), decay)
    return penalties


def _compute_member_preference_centroid(
    db: Session,
    household_id: str,
    active_member_ids: list[str],
    dish_map: dict[str, Dish],
) -> Optional[list[float]]:
    if not active_member_ids:
        return None

    votes = db.scalars(
        select(MenuVote)
        .where(
            MenuVote.household_id == household_id,
            MenuVote.member_id.in_(active_member_ids),
        )
        .order_by(desc(MenuVote.updated_at))
        .limit(40)
    ).all()

    vectors: list[list[float]] = []
    for v in votes:
        for d_id in v.dish_ids or []:
            dish = dish_map.get(d_id)
            if dish and dish.embedding:
                vectors.append(dish.embedding)

    if not vectors:
        return None

    centroid = [0.0] * EMBEDDING_DIM
    for vec in vectors:
        for i in range(min(len(vec), EMBEDDING_DIM)):
            centroid[i] += vec[i]
    norm = math.sqrt(sum(x * x for x in centroid)) or 1.0
    return [x / norm for x in centroid]


def _score_dish(
    dish: Dish,
    weather_snapshot: dict[str, Any],
    lunar_snapshot: dict[str, Any],
    penalties: dict[str, float],
    pref_centroid: Optional[list[float]],
    has_late_members: bool,
) -> float:
    score = 0.60
    tags = set(dish.tags or [])
    weather_bucket = weather_snapshot.get("bucket", "mild")

    if weather_bucket in tags:
        score += 0.28
    elif "all_weather" in tags:
        score += 0.14

    if lunar_snapshot.get("is_vegetarian_day") and dish.is_vegetarian:
        score += 0.35

    if has_late_members and ("comfort" in tags or dish.category in {"man", "canh"}):
        score += 0.08

    if pref_centroid is not None and dish.embedding:
        sim = _cosine_similarity(dish.embedding, pref_centroid)
        score += 0.30 * sim

    # Recency penalty (anti-fatigue)
    score -= 0.55 * penalties.get(dish.id, 0.0)
    return round(score, 4)


def _dish_to_brief(dish: Dish) -> dict[str, Any]:
    return {
        "id": dish.id,
        "name": dish.name,
        "category": dish.category,
        "tags": dish.tags or [],
        "prep_minutes": dish.prep_minutes,
        "is_vegetarian": dish.is_vegetarian,
    }


def _build_reason(
    weather_snapshot: dict[str, Any],
    lunar_snapshot: dict[str, Any],
    is_veg_menu: bool,
    is_single_dish: bool,
    has_pref: bool,
) -> str:
    parts: list[str] = []
    if lunar_snapshot.get("is_vegetarian_day") and is_veg_menu:
        parts.append("Hợp ngày Rằm/Mùng 1 thanh đạm")
    weather_label = weather_snapshot.get("label")
    bucket = weather_snapshot.get("bucket")
    if bucket == "hot_weather":
        parts.append(f"{weather_label} ({weather_snapshot.get('temp_c', 32)}°C), dễ ăn giải nhiệt")
    elif bucket == "rainy_cold":
        parts.append(f"{weather_label}, món ấm nóng đưa cơm")
    else:
        parts.append("Cân bằng dinh dưỡng cho cả nhà")

    if is_single_dish:
        parts.append("đổi vị nhanh gọn")
    if has_pref:
        parts.append("khớp khẩu vị hay vote")
    return " · ".join(parts)


def generate_daily_suggestions(
    db: Session,
    household_id: str,
    meal_session_id: str,
    weather_snapshot: dict[str, Any],
    lunar_snapshot: dict[str, Any],
) -> list[dict[str, Any]]:
    dishes = db.scalars(select(Dish).where(Dish.household_id == household_id)).all()
    if not dishes:
        return []

    dish_map = {d.id: d for d in dishes}
    checkins = db.scalars(
        select(MealCheckin).where(MealCheckin.meal_session_id == meal_session_id)
    ).all()
    active_members = [c.member_id for c in checkins if c.status in {"eating", "late"}]
    has_late = any(c.status == "late" for c in checkins)

    penalties = _compute_recent_dish_penalties(db, household_id)
    pref_centroid = _compute_member_preference_centroid(db, household_id, active_members, dish_map)

    scored: dict[str, list[tuple[float, Dish]]] = {"man": [], "canh": [], "xao": [], "don": []}
    for d in dishes:
        if d.category in scored:
            s = _score_dish(
                d, weather_snapshot, lunar_snapshot, penalties, pref_centroid, has_late
            )
            scored[d.category].append((s, d))

    for cat in scored:
        scored[cat].sort(key=lambda item: item[0], reverse=True)

    suggestions: list[dict[str, Any]] = []
    used_ids: set[str] = set()

    def _pick_best(cat: str, prefer_veg: bool = False) -> Optional[tuple[float, Dish]]:
        pool = scored.get(cat, [])
        if prefer_veg:
            for s, d in pool:
                if d.is_vegetarian and d.id not in used_ids:
                    return s, d
        for s, d in pool:
            if d.id not in used_ids:
                return s, d
        return pool[0] if pool else None

    is_veg_day = bool(lunar_snapshot.get("is_vegetarian_day"))

    # Option 1 & Option 2: Balanced Vietnamese home combos (Mặn + Canh + Xào)
    for combo_idx in range(1, 3):
        prefer_veg = is_veg_day and combo_idx == 1
        man = _pick_best("man", prefer_veg=prefer_veg)
        canh = _pick_best("canh", prefer_veg=prefer_veg)
        xao = _pick_best("xao", prefer_veg=prefer_veg)
        chosen = [item for item in (man, canh, xao) if item is not None]
        if not chosen:
            continue
        for _, d in chosen:
            used_ids.add(d.id)
        avg_score = round(sum(s for s, _ in chosen) / len(chosen), 4)
        total_prep = max(d.prep_minutes for _, d in chosen)
        title = " + ".join(d.name for _, d in chosen[:2])
        if len(chosen) == 3:
            title = f"{chosen[0][1].name} · {chosen[1][1].name} · {chosen[2][1].name}"
        suggestions.append(
            {
                "menu_id": f"combo_{combo_idx}",
                "title": title,
                "menu_type": "combo",
                "dishes": [_dish_to_brief(d) for _, d in chosen],
                "dish_ids": [d.id for _, d in chosen],
                "score": avg_score,
                "prep_minutes": total_prep,
                "model_variant": "champion_v1",
                "is_custom": False,
                "reason": _build_reason(
                    weather_snapshot,
                    lunar_snapshot,
                    is_veg_menu=all(d.is_vegetarian for _, d in chosen),
                    is_single_dish=False,
                    has_pref=pref_centroid is not None,
                ),
            }
        )

    # Option 3: Single-dish / Noodle-soup option (Món đơn)
    don = _pick_best("don", prefer_veg=False)
    if don is not None:
        s_don, d_don = don
        suggestions.append(
            {
                "menu_id": "single_3",
                "title": d_don.name,
                "menu_type": "single",
                "dishes": [_dish_to_brief(d_don)],
                "dish_ids": [d_don.id],
                "score": s_don,
                "prep_minutes": d_don.prep_minutes,
                "model_variant": "champion_v1",
                "is_custom": False,
                "reason": _build_reason(
                    weather_snapshot,
                    lunar_snapshot,
                    is_veg_menu=d_don.is_vegetarian,
                    is_single_dish=True,
                    has_pref=pref_centroid is not None,
                ),
            }
        )

    # Keep highest RecSys score first
    suggestions.sort(key=lambda m: float(m.get("score", 0.0)), reverse=True)
    for rank, item in enumerate(suggestions, start=1):
        item["rank_position"] = rank
    return suggestions


def spin_wheel_menu(
    db: Session,
    household_id: str,
    exclude_dish_ids: Optional[list[str]] = None,
) -> dict[str, Any]:
    dishes = db.scalars(select(Dish).where(Dish.household_id == household_id)).all()
    penalties = _compute_recent_dish_penalties(db, household_id, limit=5)
    excluded = set(exclude_dish_ids or [])

    by_cat: dict[str, list[Dish]] = {"man": [], "canh": [], "xao": [], "don": []}
    for d in dishes:
        if d.category in by_cat and d.id not in excluded:
            by_cat[d.category].append(d)

    def _weighted_pick(pool: list[Dish]) -> Optional[Dish]:
        if not pool:
            return None
        weights = [max(0.15, 1.0 - penalties.get(d.id, 0.0)) for d in pool]
        return random.choices(pool, weights=weights, k=1)[0]

    # 30% chance single dish, 70% chance 3-dish home combo
    if by_cat["don"] and random.random() < 0.30:
        d = _weighted_pick(by_cat["don"])
        assert d is not None
        return {
            "menu_id": f"wheel_{d.id}",
            "title": d.name,
            "menu_type": "single",
            "dishes": [_dish_to_brief(d)],
            "dish_ids": [d.id],
            "prep_minutes": d.prep_minutes,
            "model_variant": "wheel_random_v1",
            "reason": "Vòng quay may mắn chọn món đổi vị nhanh gọn",
        }

    chosen = [
        item
        for item in (
            _weighted_pick(by_cat["man"]),
            _weighted_pick(by_cat["canh"]),
            _weighted_pick(by_cat["xao"]),
        )
        if item is not None
    ]
    if not chosen and dishes:
        chosen = [random.choice(dishes)]
    return {
        "menu_id": "wheel_" + "_".join(d.id for d in chosen),
        "title": " · ".join(d.name for d in chosen),
        "menu_type": "combo" if len(chosen) > 1 else "single",
        "dishes": [_dish_to_brief(d) for d in chosen],
        "dish_ids": [d.id for d in chosen],
        "prep_minutes": max((d.prep_minutes for d in chosen), default=25),
        "model_variant": "wheel_random_v1",
        "reason": "Thực đơn ngẫu nhiên từ Vòng quay Hôm nay ăn gì?",
    }


def resolve_top_suggestion(
    meal_session: MealSession,
    votes: list[MenuVote],
) -> tuple[dict[str, Any], bool, str]:
    """
    Returns (winning_menu_dict, was_tie_or_no_votes, resolution_reason).
    If there is a unique top-voted menu among candidate menus, pick it.
    If there are zero votes or a tie for first place, pick the highest RecSys-scored menu among the tied ones (or overall Top-1).
    """
    candidates = list(meal_session.suggested_menus or [])
    candidate_map = {m["menu_id"]: m for m in candidates if "menu_id" in m}

    if not votes:
        if not candidates:
            return (
                {"menu_id": "empty", "title": "Cơm nhà tự chọn", "dish_ids": [], "score": 0.0},
                True,
                "Chưa có phiếu bầu, chọn gợi ý Top 1 của hệ thống.",
            )
        top_recsys = max(candidates, key=lambda m: float(m.get("score", 0.0)))
        return top_recsys, True, "Chưa có ai vote, hệ thống tự chốt theo gợi ý Top 1."

    counts = Counter(v.menu_id for v in votes)
    max_votes = max(counts.values())
    top_ids = [mid for mid, cnt in counts.items() if cnt == max_votes]

    if len(top_ids) == 1:
        winner_id = top_ids[0]
        if winner_id in candidate_map:
            return candidate_map[winner_id], False, f"Chốt theo thực đơn nhiều phiếu nhất ({max_votes} phiếu)."
        vote_obj = next(v for v in votes if v.menu_id == winner_id)
        return (
            {
                "menu_id": vote_obj.menu_id,
                "title": vote_obj.menu_title,
                "dish_ids": vote_obj.dish_ids or [],
                "score": 0.0,
            },
            False,
            f"Chốt theo thực đơn nhiều phiếu nhất ({max_votes} phiếu).",
        )

    # Tie-breaker using RecSys score
    tied_candidates = [candidate_map[mid] for mid in top_ids if mid in candidate_map]
    if tied_candidates:
        winner = max(tied_candidates, key=lambda m: float(m.get("score", 0.0)))
        return winner, True, "Hòa phiếu, hệ thống tự chọn thực đơn có điểm gợi ý RecSys cao nhất."

    vote_obj = next(v for v in votes if v.menu_id == top_ids[0])
    return (
        {
            "menu_id": vote_obj.menu_id,
            "title": vote_obj.menu_title,
            "dish_ids": vote_obj.dish_ids or [],
            "score": 0.0,
        },
        True,
        "Hòa phiếu giữa các lựa chọn.",
    )
