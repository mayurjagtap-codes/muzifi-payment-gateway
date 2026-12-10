"""Pydantic request and response models for payment workflows."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ProductResponse(BaseModel):
    """Public product catalog item returned by the backend."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str | None = None
    amount_paise: int
    currency: str
    is_active: bool


class CreateOrderRequest(BaseModel):
    """Client request to initiate a payment for a product."""

    product_id: str = Field(..., min_length=1, max_length=50)
    customer_name: str = Field(..., min_length=2, max_length=100)
    customer_email: str = Field(..., min_length=5, max_length=150)
    customer_phone: str = Field(..., min_length=10, max_length=20)
    expected_amount_paise: int | None = Field(
        default=None,
        description=(
            "Optional display amount sent by client. Backend always uses its own "
            "product price and rejects mismatches."
        ),
    )

    @field_validator("customer_email")
    @classmethod
    def validate_email_basic(cls, value: str) -> str:
        """Ensure customer email has a valid basic structure."""
        cleaned = value.strip()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("Invalid customer_email format")
        return cleaned

    @field_validator("customer_phone")
    @classmethod
    def validate_phone_basic(cls, value: str) -> str:
        """Normalize and check phone number has at least 10 digits."""
        cleaned = value.strip()
        digits = [ch for ch in cleaned if ch.isdigit()]
        if len(digits) < 10:
            raise ValueError("customer_phone must contain at least 10 digits")
        return cleaned


class PaymentAttemptResponse(BaseModel):
    """Single checkout attempt (initial or retry) for an order."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    attempt_number: int
    razorpay_order_id: str
    razorpay_payment_id: str | None = None
    status: str
    verification_source: str | None = None
    failure_code: str | None = None
    failure_reason: str | None = None
    created_at: datetime
    updated_at: datetime


class CreateOrderResponse(BaseModel):
    """Server response containing Razorpay order ID and public key for checkout."""

    order_id: UUID
    internal_receipt: str
    product_id: str
    product_name: str
    amount_paise: int
    currency: str
    status: str
    attempt_number: int
    razorpay_order_id: str
    razorpay_key_id: str
    customer_name: str
    customer_email: str
    customer_phone: str


class VerifyPaymentRequest(BaseModel):
    """Payload received from Razorpay Checkout callback for server verification."""

    order_id: UUID
    razorpay_order_id: str = Field(..., min_length=1, max_length=64)
    razorpay_payment_id: str = Field(..., min_length=1, max_length=64)
    razorpay_signature: str = Field(..., min_length=1, max_length=255)


class CancelPaymentRequest(BaseModel):
    """Optional cancellation details when user dismisses Razorpay Checkout."""

    razorpay_order_id: str | None = Field(default=None, max_length=64)
    reason: str = Field(default="User cancelled checkout", max_length=255)


class OrderStatusResponse(BaseModel):
    """Detailed order status including every preserved payment attempt."""

    order_id: UUID
    internal_receipt: str
    product_id: str
    product_name: str
    amount_paise: int
    currency: str
    status: str
    customer_name: str
    customer_email: str
    customer_phone: str
    latest_razorpay_order_id: str | None = None
    latest_razorpay_payment_id: str | None = None
    refund_id: str | None = None
    refund_status: str | None = None
    refund_amount_paise: int | None = None
    created_at: datetime
    updated_at: datetime
    attempts: list[PaymentAttemptResponse]


class PaymentHistoryResponse(BaseModel):
    """List of customer orders ordered newest-first."""

    total: int
    orders: list[OrderStatusResponse]


class RefundRequest(BaseModel):
    """Optional partial or full refund amount (defaults to full captured amount)."""

    amount_paise: int | None = Field(default=None, gt=0)


class RefundResponse(BaseModel):
    """Gateway-confirmed refund status (never assumed without Razorpay confirmation)."""

    order_id: UUID
    razorpay_payment_id: str
    refund_id: str
    refund_status: str
    refund_amount_paise: int
    currency: str

