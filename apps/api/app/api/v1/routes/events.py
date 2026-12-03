from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import require_family_auth
from app.db.session import get_db
from app.services.event_bus import MobileEventIn, ingest_mobile_events

router = APIRouter(tags=["events"])


class EventBatchRequest(BaseModel):
    events: list[MobileEventIn] = Field(min_length=1, max_length=100)


@router.post("/events/batch")
def ingest_event_batch(
    body: EventBatchRequest,
    household_id: str = Depends(require_family_auth),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    stats = ingest_mobile_events(
        db=db,
        settings=settings,
        household_id=household_id,
        events=body.events,
    )
    return {"status": "ok", **stats}
