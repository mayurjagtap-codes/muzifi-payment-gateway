"""Pydantic schemas for Razorpay webhook responses."""

from pydantic import BaseModel


class WebhookAckResponse(BaseModel):
    """Standard acknowledgement returned to Razorpay webhook dispatcher."""

    status: str
    event_id: str
    event_type: str | None = None
    processing_status: str
    detail: str | None = None
