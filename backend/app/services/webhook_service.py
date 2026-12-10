"""Idempotent Razorpay webhook processor with raw-body verification and state guards."""

from datetime import datetime, timezone
import json
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.config import Settings, get_settings
from app.models import Order, PaymentAttempt, WebhookEvent
from app.schemas.webhook import WebhookAckResponse
from app.services.payment_service import apply_payment_state
from app.services.razorpay_service import RazorpayService
from app.utils.state_machine import PaymentStatus


def utc_now() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


class WebhookService:
    """Verifies Razorpay webhook signatures and processes events idempotently."""

    def __init__(
        self,
        db: Session,
        gateway: RazorpayService | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.gateway = gateway or RazorpayService(self.settings)

    def process_razorpay_webhook(
        self,
        *,
        raw_body: bytes,
        signature: str | None,
        event_id: str | None,
    ) -> WebhookAckResponse:
        """Verify raw body HMAC, enforce UNIQUE event_id, and apply safe state updates."""
        if not signature:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Missing X-Razorpay-Signature header.",
            )
        if not event_id or not event_id.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Missing X-Razorpay-Event-Id header.",
            )

        clean_event_id = event_id.strip()

        if not self.gateway.verify_webhook_signature(
            raw_body=raw_body, received_signature=signature
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid webhook signature.",
            )

        try:
            payload: dict[str, Any] = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid JSON webhook payload.",
            ) from exc

        event_type = str(payload.get("event", "unknown"))
        rzp_order_id, rzp_payment_id, payment_entity, refund_entity = (
            self._extract_entities(payload)
        )

        # Fast-path duplicate check before inserting
        existing_event = self.db.scalar(
            select(WebhookEvent).where(
                WebhookEvent.razorpay_event_id == clean_event_id
            )
        )
        if existing_event is not None:
            return WebhookAckResponse(
                status="ignored",
                event_id=clean_event_id,
                event_type=event_type,
                processing_status="IGNORED_DUPLICATE",
                detail="Duplicate webhook event safely ignored.",
            )

        webhook_row = WebhookEvent(
            razorpay_event_id=clean_event_id,
            event_type=event_type,
            razorpay_order_id=rzp_order_id,
            razorpay_payment_id=rzp_payment_id,
            signature_valid=True,
            processing_status="RECEIVED",
            payload_json=payload,
        )

        try:
            self.db.add(webhook_row)
            self.db.flush()
        except IntegrityError:
            # Concurrent duplicate delivery hit the UNIQUE constraint first
            self.db.rollback()
            return WebhookAckResponse(
                status="ignored",
                event_id=clean_event_id,
                event_type=event_type,
                processing_status="IGNORED_DUPLICATE",
                detail="Duplicate webhook event caught by database UNIQUE constraint.",
            )

        processing_status = self._apply_event_to_order(
            event_type=event_type,
            rzp_order_id=rzp_order_id,
            rzp_payment_id=rzp_payment_id,
            payment_entity=payment_entity,
            refund_entity=refund_entity,
        )

        webhook_row.processing_status = processing_status
        webhook_row.processed_at = utc_now()
        self.db.commit()

        return WebhookAckResponse(
            status="ok",
            event_id=clean_event_id,
            event_type=event_type,
            processing_status=processing_status,
            detail=f"Webhook processed with status {processing_status}.",
        )

    def _extract_entities(
        self, payload: dict[str, Any]
    ) -> tuple[str | None, str | None, dict[str, Any], dict[str, Any]]:
        """Pull payment, order, and refund entities out of Razorpay webhook JSON."""
        data = payload.get("payload") or {}
        payment_entity = (data.get("payment") or {}).get("entity") or {}
        order_entity = (data.get("order") or {}).get("entity") or {}
        refund_entity = (data.get("refund") or {}).get("entity") or {}

        rzp_order_id = payment_entity.get("order_id") or order_entity.get("id")
        rzp_payment_id = payment_entity.get("id") or refund_entity.get("payment_id")
        return rzp_order_id, rzp_payment_id, payment_entity, refund_entity

    def _apply_event_to_order(
        self,
        *,
        event_type: str,
        rzp_order_id: str | None,
        rzp_payment_id: str | None,
        payment_entity: dict[str, Any],
        refund_entity: dict[str, Any],
    ) -> str:
        """Apply webhook event to matching attempt/order while preventing downgrades."""
        attempt = self._find_attempt(
            rzp_order_id=rzp_order_id, rzp_payment_id=rzp_payment_id
        )
        if attempt is None:
            return "UNMATCHED_ORDER"

        order = self.db.scalar(
            select(Order)
            .options(selectinload(Order.attempts))
            .where(Order.id == attempt.order_id)
        )
        if order is None:
            return "UNMATCHED_ORDER"

        if event_type in {"refund.created", "refund.processed", "refund.failed"}:
            if refund_entity:
                order.refund_id = refund_entity.get("id") or order.refund_id
                order.refund_status = refund_entity.get("status") or order.refund_status
                order.refund_amount_paise = (
                    refund_entity.get("amount") or order.refund_amount_paise
                )
                order.updated_at = utc_now()
                return "PROCESSED"
            return "IGNORED_UNHANDLED"

        event_target_map = {
            "payment.captured": PaymentStatus.CAPTURED,
            "order.paid": PaymentStatus.CAPTURED,
            "payment.authorized": PaymentStatus.PENDING,
            "payment.failed": PaymentStatus.FAILED,
        }
        target_status = event_target_map.get(event_type)
        if target_status is None:
            return "IGNORED_UNHANDLED"

        # Validate amount/currency when payment entity carries them
        if payment_entity:
            entity_amount = payment_entity.get("amount")
            entity_currency = payment_entity.get("currency")
            if entity_amount is not None and entity_amount != order.amount_paise:
                return "IGNORED_AMOUNT_MISMATCH"
            if entity_currency is not None and entity_currency != order.currency:
                return "IGNORED_CURRENCY_MISMATCH"

        changed = apply_payment_state(
            order=order,
            attempt=attempt,
            target_status=target_status,
            source="WEBHOOK",
            razorpay_payment_id=rzp_payment_id,
            failure_code=payment_entity.get("error_code"),
            failure_reason=payment_entity.get("error_description"),
        )
        return "PROCESSED" if changed else "IGNORED_STALE"

    def _find_attempt(
        self, *, rzp_order_id: str | None, rzp_payment_id: str | None
    ) -> PaymentAttempt | None:
        """Locate the PaymentAttempt matching Razorpay order or payment ID."""
        if rzp_order_id:
            attempt = self.db.scalar(
                select(PaymentAttempt).where(
                    PaymentAttempt.razorpay_order_id == rzp_order_id
                )
            )
            if attempt is not None:
                return attempt
        if rzp_payment_id:
            return self.db.scalar(
                select(PaymentAttempt).where(
                    PaymentAttempt.razorpay_payment_id == rzp_payment_id
                )
            )
        return None
