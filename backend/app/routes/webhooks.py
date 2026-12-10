"""Razorpay webhook route using exact unparsed raw HTTP request body."""

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.webhook import WebhookAckResponse
from app.services.webhook_service import WebhookService

router = APIRouter(prefix="/api/webhooks", tags=["Webhooks"])


def get_webhook_service(db: Session = Depends(get_db)) -> WebhookService:
    """Provide a WebhookService wired to the request DB session."""
    return WebhookService(db=db)


@router.post("/razorpay", response_model=WebhookAckResponse)
async def receive_razorpay_webhook(
    request: Request,
    x_razorpay_signature: str | None = Header(default=None),
    x_razorpay_event_id: str | None = Header(default=None),
    service: WebhookService = Depends(get_webhook_service),
):
    """Verify Razorpay webhook signature on raw request bytes and process idempotently."""
    raw_body = await request.body()
    return service.process_razorpay_webhook(
        raw_body=raw_body,
        signature=x_razorpay_signature,
        event_id=x_razorpay_event_id,
    )
