from collections.abc import Generator
from typing import Optional

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import Settings, get_settings


class Base(DeclarativeBase):
    pass


def normalize_database_url(url: str) -> str:
    """Ensure Postgres URLs from Render/Supabase/Neon use the psycopg v3 SQLAlchemy driver."""
    cleaned = url.strip()
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg://" + cleaned[len("postgres://") :]
    if cleaned.startswith("postgresql://"):
        return "postgresql+psycopg://" + cleaned[len("postgresql://") :]
    return cleaned


def _build_engine(database_url: str, cfg: Optional[Settings] = None):
    normalized = normalize_database_url(database_url)
    effective_cfg = cfg or get_settings()
    if normalized.startswith("sqlite"):
        return create_engine(
            normalized,
            connect_args={"check_same_thread": False},
            pool_pre_ping=True,
            future=True,
        )
    return create_engine(
        normalized,
        pool_size=effective_cfg.db_pool_size,
        max_overflow=effective_cfg.db_max_overflow,
        pool_timeout=effective_cfg.db_pool_timeout,
        pool_recycle=effective_cfg.db_pool_recycle,
        pool_pre_ping=True,
        future=True,
    )


settings = get_settings()
engine = _build_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def _run_lightweight_migrations(eng) -> None:
    """Idempotently add new columns to existing SQLite/PostgreSQL tables."""
    inspector = inspect(eng)
    table_names = set(inspector.get_table_names())

    if "members" in table_names:
        member_cols = {c["name"] for c in inspector.get_columns("members")}
        if "is_default_cook" not in member_cols:
            with eng.begin() as conn:
                conn.execute(text("ALTER TABLE members ADD COLUMN is_default_cook BOOLEAN DEFAULT FALSE"))

    if "meal_sessions" in table_names:
        meal_cols = {c["name"] for c in inspector.get_columns("meal_sessions")}
        with eng.begin() as conn:
            if "cook_member_id" not in meal_cols:
                conn.execute(text("ALTER TABLE meal_sessions ADD COLUMN cook_member_id VARCHAR(64)"))
            if "voting_enabled" not in meal_cols:
                conn.execute(
                    text("ALTER TABLE meal_sessions ADD COLUMN voting_enabled BOOLEAN DEFAULT FALSE")
                )
            if "cook_mode" not in meal_cols:
                conn.execute(
                    text("ALTER TABLE meal_sessions ADD COLUMN cook_mode VARCHAR(24) DEFAULT 'undecided'")
                )


def init_db(target_engine=None) -> None:
    eng = target_engine or engine
    if eng.dialect.name == "postgresql":
        with eng.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(bind=eng)
    _run_lightweight_migrations(eng)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
