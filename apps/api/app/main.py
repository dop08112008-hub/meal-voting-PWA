from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.routes import auth, cron, dishes, events, health, meals, push
from app.core.config import get_settings
from app.db.seed import ensure_seed_data
from app.db.session import SessionLocal, init_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    init_db()
    with SessionLocal() as db:
        ensure_seed_data(db, settings)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    prefix = settings.api_v1_prefix
    app.include_router(health.router, prefix=prefix)
    app.include_router(auth.router, prefix=prefix)
    app.include_router(dishes.router, prefix=prefix)
    app.include_router(meals.router, prefix=prefix)
    app.include_router(events.router, prefix=prefix)
    app.include_router(push.router, prefix=prefix)
    app.include_router(cron.router, prefix=prefix)

    @app.get("/")
    def root():
        return {"app": settings.app_name, "docs": "/docs", "health": f"{prefix}/health"}

    return app


app = create_app()
