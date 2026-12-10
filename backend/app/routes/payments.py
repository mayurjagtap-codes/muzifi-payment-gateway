"""REST API endpoints for Muzifi products and payment lifecycle."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.payment import (
    CancelPaymentRequest,
    CreateOrderRequest,
    CreateOrderResponse,
    OrderStatusResponse,
    PaymentHistoryResponse,
    ProductResponse,
    RefundRequest,
    RefundResponse,
    VerifyPaymentRequest,
)
from app.services.payment_service import PaymentService

router = APIRouter(prefix="/api", tags=["Payments"])


def get_payment_service(db: Session = Depends(get_db)) -> PaymentService:
    """Provide a PaymentService instance wired to the request DB session."""
    return PaymentService(db=db)


@router.get("/products", response_model=list[ProductResponse])
def list_products(service: PaymentService = Depends(get_payment_service)):
    """Fetch active products and authoritative backend prices."""
    return service.list_products()


@router.post(
    "/payments/create-order",
    response_model=CreateOrderResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_payment_order(
    payload: CreateOrderRequest,
    service: PaymentService = Depends(get_payment_service),
):
    """Validate product & price on server, create Razorpay order, and persist attempt #1."""
    return service.create_order(payload)


@router.post("/payments/verify", response_model=OrderStatusResponse)
def verify_payment(
    payload: VerifyPaymentRequest,
    service: PaymentService = Depends(get_payment_service),
):
    """Verify HMAC-SHA256 checkout signature and confirm payment status from Razorpay."""
    return service.verify_payment(payload)


@router.get("/payments/history", response_model=PaymentHistoryResponse)
def get_payment_history(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    service: PaymentService = Depends(get_payment_service),
):
    """Return transaction history ordered newest-first with all attempts."""
    return service.get_payment_history(status_filter=status_filter, limit=limit)


@router.get("/payments/{id}/status", response_model=OrderStatusResponse)
def get_payment_status(
    id: UUID,
    sync: bool = Query(default=True),
    service: PaymentService = Depends(get_payment_service),
):
    """Fetch current order status and attempt history (optionally syncing from Razorpay)."""
    return service.get_order_status(id, sync_with_gateway=sync)


@router.post("/payments/{id}/retry", response_model=CreateOrderResponse)
def retry_payment(
    id: UUID,
    service: PaymentService = Depends(get_payment_service),
):
    """Create a fresh Razorpay order and new PaymentAttempt, preserving older failed tries."""
    return service.retry_order(id)


@router.post("/payments/{id}/cancel", response_model=OrderStatusResponse)
def cancel_payment(
    id: UUID,
    payload: CancelPaymentRequest | None = None,
    service: PaymentService = Depends(get_payment_service),
):
    """Record user-cancelled checkout safely when no payment was captured."""
    return service.cancel_order(id, payload or CancelPaymentRequest())


@router.post("/payments/{id}/refund", response_model=RefundResponse)
def refund_payment(
    id: UUID,
    payload: RefundRequest | None = None,
    service: PaymentService = Depends(get_payment_service),
):
    """Initiate a Razorpay sandbox refund and persist gateway-confirmed status."""
    return service.initiate_refund(id, payload or RefundRequest())
