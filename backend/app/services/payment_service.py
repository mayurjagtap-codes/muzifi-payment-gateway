"""Core payment orchestration service: order creation, verification, retry, and history."""

from datetime import datetime, timezone
import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.config import Settings, get_settings
from app.models import Order, PaymentAttempt, Product
from app.schemas.payment import (
    CancelPaymentRequest,
    CreateOrderRequest,
    CreateOrderResponse,
    OrderStatusResponse,
    PaymentAttemptResponse,
    PaymentHistoryResponse,
    ProductResponse,
    RefundRequest,
    RefundResponse,
    VerifyPaymentRequest,
)
from app.services.razorpay_service import GatewayCommunicationError, RazorpayService
from app.utils.state_machine import PaymentStatus, can_transition


def utc_now() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


def map_gateway_payment_status(gateway_status: str | None) -> PaymentStatus:
    """Translate Razorpay payment statuses into canonical Muzifi PaymentStatus."""
    normalized = (gateway_status or "").strip().lower()
    mapping = {
        "captured": PaymentStatus.CAPTURED,
        "authorized": PaymentStatus.PENDING,
        "created": PaymentStatus.PENDING,
        "failed": PaymentStatus.FAILED,
        "refunded": PaymentStatus.CAPTURED,
    }
    return mapping.get(normalized, PaymentStatus.PENDING)


def build_order_status_response(order: Order) -> OrderStatusResponse:
    """Serialize an Order ORM instance and its attempts into API response format."""
    sorted_attempts = sorted(order.attempts, key=lambda a: a.attempt_number)
    return OrderStatusResponse(
        order_id=order.id,
        internal_receipt=order.internal_receipt,
        product_id=order.product_id,
        product_name=order.product.name if order.product else order.product_id,
        amount_paise=order.amount_paise,
        currency=order.currency,
        status=order.status,
        customer_name=order.customer_name,
        customer_email=order.customer_email,
        customer_phone=order.customer_phone,
        latest_razorpay_order_id=order.latest_razorpay_order_id,
        latest_razorpay_payment_id=order.latest_razorpay_payment_id,
        refund_id=order.refund_id,
        refund_status=order.refund_status,
        refund_amount_paise=order.refund_amount_paise,
        created_at=order.created_at,
        updated_at=order.updated_at,
        attempts=[PaymentAttemptResponse.model_validate(a) for a in sorted_attempts],
    )


def apply_payment_state(
    *,
    order: Order,
    attempt: PaymentAttempt,
    target_status: PaymentStatus,
    source: str,
    razorpay_payment_id: str | None = None,
    gateway_signature: str | None = None,
    failure_code: str | None = None,
    failure_reason: str | None = None,
) -> bool:
    """Safely update attempt and order statuses without allowing invalid downgrades."""
    changed = False
    now = utc_now()

    if razorpay_payment_id:
        attempt.razorpay_payment_id = razorpay_payment_id
    if gateway_signature:
        attempt.gateway_signature = gateway_signature

    if can_transition(attempt.status, target_status.value):
        if attempt.status != target_status.value:
            attempt.status = target_status.value
            changed = True
        attempt.verification_source = source
        if target_status == PaymentStatus.FAILED:
            attempt.failure_code = failure_code
            attempt.failure_reason = failure_reason
        elif target_status == PaymentStatus.CAPTURED:
            attempt.failure_code = None
            attempt.failure_reason = None
        attempt.updated_at = now

    # Order status must never be downgraded from CAPTURED, and an older attempt
    # failing must not overwrite a newer active/captured order state.
    is_latest_attempt = order.latest_razorpay_order_id == attempt.razorpay_order_id
    if target_status == PaymentStatus.CAPTURED or is_latest_attempt:
        if can_transition(order.status, target_status.value):
            if order.status != target_status.value:
                order.status = target_status.value
                changed = True
            if razorpay_payment_id:
                order.latest_razorpay_payment_id = razorpay_payment_id
            order.updated_at = now

    return changed


class PaymentService:
    """Coordinates database transactions and Razorpay calls for payments."""

    def __init__(
        self,
        db: Session,
        gateway: RazorpayService | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.gateway = gateway or RazorpayService(self.settings)

    def list_products(self) -> list[ProductResponse]:
        """Return active products sorted by price ascending."""
        products = self.db.scalars(
            select(Product)
            .where(Product.is_active.is_(True))
            .order_by(Product.amount_paise.asc())
        ).all()
        return [ProductResponse.model_validate(p) for p in products]

    def create_order(self, payload: CreateOrderRequest) -> CreateOrderResponse:
        """Validate product on server, create Razorpay order, and persist attempt #1."""
        product = self.db.scalar(
            select(Product).where(
                Product.id == payload.product_id,
                Product.is_active.is_(True),
            )
        )
        if product is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Product '{payload.product_id}' not found or inactive.",
            )

        if (
            payload.expected_amount_paise is not None
            and payload.expected_amount_paise != product.amount_paise
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Amount validation failed: client amount does not match "
                    "authoritative server price."
                ),
            )

        internal_order_id = uuid.uuid4()
        receipt = f"rcpt_muzifi_{internal_order_id.hex[:16]}"

        try:
            rzp_order = self.gateway.create_order(
                amount_paise=product.amount_paise,
                currency=product.currency,
                receipt=receipt,
                notes={
                    "internal_order_id": str(internal_order_id),
                    "product_id": product.id,
                },
            )
        except GatewayCommunicationError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)
            ) from exc

        rzp_order_id = rzp_order["id"]

        order = Order(
            id=internal_order_id,
            internal_receipt=receipt,
            product_id=product.id,
            amount_paise=product.amount_paise,
            currency=product.currency,
            status=PaymentStatus.CREATED.value,
            customer_name=payload.customer_name.strip(),
            customer_email=payload.customer_email.strip(),
            customer_phone=payload.customer_phone.strip(),
            latest_razorpay_order_id=rzp_order_id,
        )
        attempt = PaymentAttempt(
            order_id=internal_order_id,
            attempt_number=1,
            razorpay_order_id=rzp_order_id,
            status=PaymentStatus.CREATED.value,
        )

        self.db.add(order)
        self.db.add(attempt)
        self.db.commit()

        return CreateOrderResponse(
            order_id=order.id,
            internal_receipt=order.internal_receipt,
            product_id=product.id,
            product_name=product.name,
            amount_paise=order.amount_paise,
            currency=order.currency,
            status=order.status,
            attempt_number=attempt.attempt_number,
            razorpay_order_id=rzp_order_id,
            razorpay_key_id=self.settings.razorpay_key_id,
            customer_name=order.customer_name,
            customer_email=order.customer_email,
            customer_phone=order.customer_phone,
        )

    def verify_payment(self, payload: VerifyPaymentRequest) -> OrderStatusResponse:
        """Verify HMAC-SHA256 checkout signature and confirm payment status with Razorpay."""
        order = self._get_order_or_404(payload.order_id)

        attempt = next(
            (a for a in order.attempts if a.razorpay_order_id == payload.razorpay_order_id),
            None,
        )
        if attempt is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=(
                    f"Razorpay order '{payload.razorpay_order_id}' does not belong "
                    f"to order '{payload.order_id}'."
                ),
            )

        try:
            signature_ok = self.gateway.verify_checkout_signature(
                razorpay_order_id=payload.razorpay_order_id,
                razorpay_payment_id=payload.razorpay_payment_id,
                razorpay_signature=payload.razorpay_signature,
            )
        except GatewayCommunicationError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)
            ) from exc

        if not signature_ok:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid payment signature. Verification rejected.",
            )

        # Signature is valid; now confirm authoritative payment status from Razorpay API.
        try:
            gateway_payment = self.gateway.fetch_payment(payload.razorpay_payment_id)
        except GatewayCommunicationError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)
            ) from exc

        if gateway_payment.get("order_id") != payload.razorpay_order_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Gateway payment order_id mismatch.",
            )
        if gateway_payment.get("amount") != order.amount_paise:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Gateway payment amount mismatch.",
            )
        if gateway_payment.get("currency") != order.currency:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Gateway payment currency mismatch.",
            )

        gateway_status = str(gateway_payment.get("status", "")).lower()
        if gateway_status == "authorized":
            try:
                gateway_payment = self.gateway.capture_payment(
                    payload.razorpay_payment_id,
                    order.amount_paise,
                    order.currency,
                )
                gateway_status = str(gateway_payment.get("status", "")).lower()
            except GatewayCommunicationError:
                gateway_status = "authorized"

        mapped_status = map_gateway_payment_status(gateway_status)
        apply_payment_state(
            order=order,
            attempt=attempt,
            target_status=mapped_status,
            source="CHECKOUT_API",
            razorpay_payment_id=payload.razorpay_payment_id,
            gateway_signature=payload.razorpay_signature,
            failure_code=gateway_payment.get("error_code"),
            failure_reason=gateway_payment.get("error_description"),
        )
        self.db.commit()

        refreshed = self._get_order_or_404(order.id)
        return build_order_status_response(refreshed)

    def get_order_status(
        self, order_id: uuid.UUID, *, sync_with_gateway: bool = True
    ) -> OrderStatusResponse:
        """Fetch current order status, optionally syncing non-terminal orders with Razorpay."""
        order = self._get_order_or_404(order_id)
        if sync_with_gateway and order.status != PaymentStatus.CAPTURED.value:
            self._sync_latest_attempt_from_gateway(order)
            order = self._get_order_or_404(order_id)
        return build_order_status_response(order)

    def get_payment_history(
        self, *, status_filter: str | None = None, limit: int = 50
    ) -> PaymentHistoryResponse:
        """Return orders ordered newest-first with all associated attempts."""
        query = (
            select(Order)
            .options(selectinload(Order.product), selectinload(Order.attempts))
            .order_by(Order.created_at.desc())
            .limit(limit)
        )
        if status_filter:
            normalized = status_filter.strip().upper()
            try:
                PaymentStatus(normalized)
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Unsupported status filter '{status_filter}'.",
                ) from exc
            query = query.where(Order.status == normalized)

        orders = self.db.scalars(query).all()
        return PaymentHistoryResponse(
            total=len(orders),
            orders=[build_order_status_response(o) for o in orders],
        )

    def retry_order(self, order_id: uuid.UUID) -> CreateOrderResponse:
        """Create a brand-new Razorpay order and PaymentAttempt, preserving old attempts."""
        order = self._get_order_or_404(order_id)

        if order.status == PaymentStatus.CAPTURED.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Order is already CAPTURED. Duplicate payment is not allowed.",
            )

        # Double-check gateway for the latest Razorpay order before creating a new attempt
        # so an already-captured payment (e.g. missed callback) is never paid twice.
        self._sync_latest_attempt_from_gateway(order)
        if order.status == PaymentStatus.CAPTURED.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Order was already captured on Razorpay. Duplicate payment blocked.",
            )

        max_attempt = self.db.scalar(
            select(func.coalesce(func.max(PaymentAttempt.attempt_number), 0)).where(
                PaymentAttempt.order_id == order.id
            )
        )
        next_attempt_num = int(max_attempt or 0) + 1
        attempt_receipt = f"{order.internal_receipt}_r{next_attempt_num}"[:40]

        try:
            rzp_order = self.gateway.create_order(
                amount_paise=order.amount_paise,
                currency=order.currency,
                receipt=attempt_receipt,
                notes={
                    "internal_order_id": str(order.id),
                    "product_id": order.product_id,
                    "attempt_number": str(next_attempt_num),
                },
            )
        except GatewayCommunicationError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)
            ) from exc

        new_rzp_order_id = rzp_order["id"]
        new_attempt = PaymentAttempt(
            order_id=order.id,
            attempt_number=next_attempt_num,
            razorpay_order_id=new_rzp_order_id,
            status=PaymentStatus.CREATED.value,
        )

        order.latest_razorpay_order_id = new_rzp_order_id
        order.status = PaymentStatus.CREATED.value
        order.updated_at = utc_now()

        self.db.add(new_attempt)
        self.db.commit()

        return CreateOrderResponse(
            order_id=order.id,
            internal_receipt=order.internal_receipt,
            product_id=order.product_id,
            product_name=order.product.name if order.product else order.product_id,
            amount_paise=order.amount_paise,
            currency=order.currency,
            status=order.status,
            attempt_number=new_attempt.attempt_number,
            razorpay_order_id=new_rzp_order_id,
            razorpay_key_id=self.settings.razorpay_key_id,
            customer_name=order.customer_name,
            customer_email=order.customer_email,
            customer_phone=order.customer_phone,
        )

    def cancel_order(
        self, order_id: uuid.UUID, payload: CancelPaymentRequest
    ) -> OrderStatusResponse:
        """Mark an unpaid checkout attempt as CANCELLED after checking gateway state."""
        order = self._get_order_or_404(order_id)
        if order.status == PaymentStatus.CAPTURED.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot cancel an order that is already CAPTURED.",
            )

        # Ensure gateway has not captured a payment before marking cancelled.
        self._sync_latest_attempt_from_gateway(order)
        if order.status == PaymentStatus.CAPTURED.value:
            return build_order_status_response(self._get_order_or_404(order_id))

        target_rzp_order_id = payload.razorpay_order_id or order.latest_razorpay_order_id
        attempt = next(
            (a for a in order.attempts if a.razorpay_order_id == target_rzp_order_id),
            None,
        )
        if attempt is None and order.attempts:
            attempt = sorted(order.attempts, key=lambda a: a.attempt_number)[-1]

        if attempt is not None:
            apply_payment_state(
                order=order,
                attempt=attempt,
                target_status=PaymentStatus.CANCELLED,
                source="CLIENT_CANCEL",
                failure_code="PAYMENT_CANCELLED",
                failure_reason=payload.reason,
            )
            self.db.commit()

        return build_order_status_response(self._get_order_or_404(order_id))

    def initiate_refund(
        self, order_id: uuid.UUID, payload: RefundRequest
    ) -> RefundResponse:
        """Initiate a sandbox refund via Razorpay and store only gateway-confirmed state."""
        order = self._get_order_or_404(order_id)
        if order.status != PaymentStatus.CAPTURED.value or not order.latest_razorpay_payment_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Refunds are only allowed for CAPTURED orders with a verified payment ID.",
            )
        if order.refund_status == "processed":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Refund has already been processed for this order.",
            )

        refund_amount = payload.amount_paise or order.amount_paise
        if refund_amount > order.amount_paise:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Refund amount cannot exceed captured order amount.",
            )

        try:
            gateway_refund = self.gateway.create_refund(
                order.latest_razorpay_payment_id, refund_amount
            )
        except GatewayCommunicationError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)
            ) from exc

        order.refund_id = gateway_refund["id"]
        order.refund_status = gateway_refund.get("status", "pending")
        order.refund_amount_paise = gateway_refund.get("amount", refund_amount)
        order.updated_at = utc_now()
        self.db.commit()

        return RefundResponse(
            order_id=order.id,
            razorpay_payment_id=order.latest_razorpay_payment_id,
            refund_id=order.refund_id,
            refund_status=order.refund_status,
            refund_amount_paise=order.refund_amount_paise,
            currency=order.currency,
        )

    def _get_order_or_404(self, order_id: uuid.UUID) -> Order:
        """Load Order with product and attempts or raise 404."""
        order = self.db.scalar(
            select(Order)
            .options(selectinload(Order.product), selectinload(Order.attempts))
            .where(Order.id == order_id)
        )
        if order is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Order '{order_id}' not found.",
            )
        return order

    def _sync_latest_attempt_from_gateway(self, order: Order) -> None:
        """Check Razorpay payments for the latest Razorpay order and update DB safely."""
        if not order.latest_razorpay_order_id:
            return
        attempt = next(
            (
                a
                for a in order.attempts
                if a.razorpay_order_id == order.latest_razorpay_order_id
            ),
            None,
        )
        if attempt is None:
            return

        try:
            items = self.gateway.fetch_order_payments(order.latest_razorpay_order_id)
        except GatewayCommunicationError:
            return

        if not items:
            return

        # Prioritize a captured payment if multiple attempts exist inside one Razorpay order
        captured = next((p for p in items if p.get("status") == "captured"), None)
        chosen = captured or items[-1]
        mapped_status = map_gateway_payment_status(chosen.get("status"))
        changed = apply_payment_state(
            order=order,
            attempt=attempt,
            target_status=mapped_status,
            source="STATUS_SYNC",
            razorpay_payment_id=chosen.get("id"),
            failure_code=chosen.get("error_code"),
            failure_reason=chosen.get("error_description"),
        )
        if changed:
            self.db.commit()
