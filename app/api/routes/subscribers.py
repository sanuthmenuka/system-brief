"""Admin routes — subscriber management (add, opt-out, list, delivery history)."""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.api.dependencies import get_delivery_repo, get_subscriber_repo
from app.domain.entities import Subscriber

router = APIRouter(prefix="/admin/subscribers", tags=["admin-subscribers"])


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------


class SubscriberOut(BaseModel):
    id: int
    phone_number: str
    opted_in: bool

    model_config = {"from_attributes": True}


class AddSubscriberRequest(BaseModel):
    phone_number: str   # E.164, e.g. "+15551234567"


class OptOutRequest(BaseModel):
    phone_number: str


class DeliveryOut(BaseModel):
    id: int
    article_id: int
    status: str
    sent_at: Optional[str] = None
    twilio_message_sid: Optional[str] = None


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("/", response_model=List[SubscriberOut])
async def list_subscribers() -> List[SubscriberOut]:
    """List all opted-in subscribers."""
    repo = await get_subscriber_repo()
    subs = await repo.list_opted_in()
    return [SubscriberOut(id=s.id, phone_number=s.phone_number, opted_in=s.opted_in) for s in subs]


@router.post("/add", response_model=SubscriberOut, status_code=status.HTTP_201_CREATED)
async def add_subscriber(body: AddSubscriberRequest) -> SubscriberOut:
    """Add a new subscriber (opt-in by default)."""
    repo = await get_subscriber_repo()

    existing = await repo.get_by_phone(body.phone_number)
    if existing:
        if existing.opted_in:
            raise HTTPException(status_code=409, detail="Subscriber already opted in")
        # Re-opt them in
        existing.opted_in = True
        updated = await repo.update(existing)
        return SubscriberOut(id=updated.id, phone_number=updated.phone_number, opted_in=updated.opted_in)

    sub = Subscriber(id=None, phone_number=body.phone_number, opted_in=True)
    saved = await repo.save(sub)
    return SubscriberOut(id=saved.id, phone_number=saved.phone_number, opted_in=saved.opted_in)


@router.post("/opt-out")
async def opt_out(body: OptOutRequest) -> dict:
    """Opt a subscriber out of WhatsApp digests."""
    repo = await get_subscriber_repo()
    sub = await repo.get_by_phone(body.phone_number)
    if sub is None:
        raise HTTPException(status_code=404, detail="Subscriber not found")

    sub.opted_in = False
    await repo.update(sub)
    return {"status": "ok", "phone_number": body.phone_number, "opted_in": False}


@router.get("/{subscriber_id}/deliveries", response_model=List[DeliveryOut])
async def delivery_history(subscriber_id: int, limit: int = 30) -> List[DeliveryOut]:
    """Fetch delivery history for a specific subscriber."""
    repo = await get_delivery_repo()
    deliveries = await repo.get_by_subscriber(subscriber_id, limit=limit)
    return [
        DeliveryOut(
            id=d.id,
            article_id=d.article_id,
            status=d.status,
            sent_at=d.sent_at.isoformat() if d.sent_at else None,
            twilio_message_sid=d.twilio_message_sid,
        )
        for d in deliveries
    ]
