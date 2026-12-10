"""Order model representing a customer's payment intent and current status."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.utils.state_machine import PaymentStatus


def utc_now() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


class Order(Base):
    """Master order record tied to an authoritative product and amount."""

    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("amount_paise > 0", name="ck_orders_amount_positive"),
        CheckConstraint(
            "status IN ('CREATED', 'PENDING', 'FAILED', 'CAPTURED', 'CANCELLED')",
            name="ck_orders_valid_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    internal_receipt: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )
    product_id: Mapped[str] = mapped_column(
        String(50), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="INR")
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=PaymentStatus.CREATED.value, index=True
    )

    customer_name: Mapped[str] = mapped_column(String(100), nullable=False)
    customer_email: Mapped[str] = mapped_column(String(150), nullable=False)
    customer_phone: Mapped[str] = mapped_column(String(20), nullable=False)

    latest_razorpay_order_id: Mapped[str | None] = mapped_column(
        String(64), unique=True, nullable=True, index=True
    )
    latest_razorpay_payment_id: Mapped[str | None] = mapped_column(
        String(64), unique=True, nullable=True, index=True
    )

    # Optional sandbox refund tracking (updated only after gateway confirmation)
    refund_id: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    refund_status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    refund_amount_paise: Mapped[int | None] = mapped_column(Integer, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    product: Mapped["Product"] = relationship(back_populates="orders")
    attempts: Mapped[list["PaymentAttempt"]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="PaymentAttempt.attempt_number",
    )
