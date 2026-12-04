from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

from app.db.session import Base

EMBEDDING_DIM = 16


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class VectorType(TypeDecorator):
    """Stores 16-d embeddings as native pgvector VECTOR(16) on PostgreSQL and JSON array on SQLite."""

    impl = JSON
    cache_ok = True

    def __init__(self, dim: int = EMBEDDING_DIM) -> None:
        super().__init__()
        self.dim = dim

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            try:
                from pgvector.sqlalchemy import Vector

                return dialect.type_descriptor(Vector(self.dim))
            except ImportError:
                return dialect.type_descriptor(JSON())
        return dialect.type_descriptor(JSON())

    def process_bind_param(self, value: Optional[list[float]], dialect) -> Any:
        if value is None:
            return None
        return [float(x) for x in value]

    def process_result_value(self, value: Any, dialect) -> Optional[list[float]]:
        if value is None:
            return None
        return [float(x) for x in value]


class Household(Base):
    __tablename__ = "households"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    city: Mapped[str] = mapped_column(String(120), default="TP. Hồ Chí Minh")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Member(Base):
    __tablename__ = "members"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    household_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("households.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    role_label: Mapped[str] = mapped_column(String(40), default="Thành viên")
    avatar_emoji: Mapped[str] = mapped_column(String(16), default="🙂")
    is_default_cook: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Dish(Base):
    __tablename__ = "dishes"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    household_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("households.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    category: Mapped[str] = mapped_column(String(24), index=True)  # man | canh | xao | don
    tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    prep_minutes: Mapped[int] = mapped_column(Integer, default=25)
    is_vegetarian: Mapped[bool] = mapped_column(Boolean, default=False)
    spicy_level: Mapped[int] = mapped_column(Integer, default=0)  # 0..3
    description: Mapped[str] = mapped_column(Text, default="")
    embedding: Mapped[list[float]] = mapped_column(VectorType(EMBEDDING_DIM), nullable=False)
    is_custom: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by_member_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class MealSession(Base):
    __tablename__ = "meal_sessions"
    __table_args__ = (
        UniqueConstraint("household_id", "meal_date", "meal_slot", name="uq_meal_slot_day"),
    )

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    household_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("households.id", ondelete="CASCADE"), index=True
    )
    meal_date: Mapped[str] = mapped_column(String(10), index=True)  # YYYY-MM-DD
    meal_slot: Mapped[str] = mapped_column(String(16), index=True)  # lunch | dinner
    status: Mapped[str] = mapped_column(
        String(24), default="open", index=True
    )  # open | awaiting_cook | finalized
    cook_member_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    voting_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    cook_mode: Mapped[str] = mapped_column(
        String(24), default="undecided"
    )  # undecided | announce | suggestions | voting
    weather_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    lunar_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    suggested_menus: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    final_menu_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    final_menu_title: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    final_dish_ids: Mapped[Optional[list[str]]] = mapped_column(JSON, nullable=True)
    confirmed_by_member_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    confirmation_mode: Mapped[Optional[str]] = mapped_column(
        String(32), nullable=True
    )  # accepted_suggestion | cook_override
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class MealCheckin(Base):
    __tablename__ = "meal_checkins"
    __table_args__ = (
        UniqueConstraint("meal_session_id", "member_id", name="uq_checkin_session_member"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    meal_session_id: Mapped[str] = mapped_column(
        String(80), ForeignKey("meal_sessions.id", ondelete="CASCADE"), index=True
    )
    household_id: Mapped[str] = mapped_column(String(64), index=True)
    member_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("members.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False)  # eating | not_eating | late
    eta_time: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class MenuVote(Base):
    __tablename__ = "menu_votes"
    __table_args__ = (
        UniqueConstraint("meal_session_id", "member_id", name="uq_vote_session_member"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    meal_session_id: Mapped[str] = mapped_column(
        String(80), ForeignKey("meal_sessions.id", ondelete="CASCADE"), index=True
    )
    household_id: Mapped[str] = mapped_column(String(64), index=True)
    member_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("members.id", ondelete="CASCADE"), index=True
    )
    menu_id: Mapped[str] = mapped_column(String(64), nullable=False)
    menu_title: Mapped[str] = mapped_column(String(200), nullable=False)
    dish_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PushSubscription(Base):
    __tablename__ = "push_subscriptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    household_id: Mapped[str] = mapped_column(String(64), index=True)
    member_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("members.id", ondelete="CASCADE"), index=True
    )
    endpoint: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    p256dh: Mapped[str] = mapped_column(String(256), nullable=False)
    auth: Mapped[str] = mapped_column(String(256), nullable=False)
    device_os: Mapped[str] = mapped_column(String(24), default="other")
    user_agent: Mapped[str] = mapped_column(String(256), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class MobileEvent(Base):
    __tablename__ = "mobile_events"

    event_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    household_id: Mapped[str] = mapped_column(String(64), index=True)
    member_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    session_id: Mapped[str] = mapped_column(String(80), index=True)
    meal_session_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(48), index=True)
    device_os: Mapped[str] = mapped_column(String(24), default="other")
    model_variant: Mapped[str] = mapped_column(String(48), default="champion_v1")
    schema_version: Mapped[str] = mapped_column(String(16), default="1.0")
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    client_ts: Mapped[str] = mapped_column(String(48), nullable=False)
    server_ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    stream_pushed: Mapped[bool] = mapped_column(Boolean, default=False, index=True)


class ModelRegistry(Base):
    __tablename__ = "model_registry"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_name: Mapped[str] = mapped_column(String(80), nullable=False)
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    stage: Mapped[str] = mapped_column(String(24), default="champion")  # champion | challenger | archived
    metrics: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
