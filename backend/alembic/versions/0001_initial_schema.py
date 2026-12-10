"""Initial schema for products, orders, payment_attempts, and webhook_events.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-07
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create Muzifi payment gateway tables and constraints."""
    op.create_table(
        "products",
        sa.Column("id", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=10), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount_paise > 0", name="ck_products_amount_positive"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("internal_receipt", sa.String(length=64), nullable=False),
        sa.Column("product_id", sa.String(length=50), nullable=False),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=10), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("customer_name", sa.String(length=100), nullable=False),
        sa.Column("customer_email", sa.String(length=150), nullable=False),
        sa.Column("customer_phone", sa.String(length=20), nullable=False),
        sa.Column("latest_razorpay_order_id", sa.String(length=64), nullable=True),
        sa.Column("latest_razorpay_payment_id", sa.String(length=64), nullable=True),
        sa.Column("refund_id", sa.String(length=64), nullable=True),
        sa.Column("refund_status", sa.String(length=30), nullable=True),
        sa.Column("refund_amount_paise", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount_paise > 0", name="ck_orders_amount_positive"),
        sa.CheckConstraint(
            "status IN ('CREATED', 'PENDING', 'FAILED', 'CAPTURED', 'CANCELLED')",
            name="ck_orders_valid_status",
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("internal_receipt"),
        sa.UniqueConstraint("latest_razorpay_order_id"),
        sa.UniqueConstraint("latest_razorpay_payment_id"),
        sa.UniqueConstraint("refund_id"),
    )
    op.create_index("ix_orders_internal_receipt", "orders", ["internal_receipt"], unique=True)
    op.create_index("ix_orders_latest_razorpay_order_id", "orders", ["latest_razorpay_order_id"], unique=True)
    op.create_index("ix_orders_latest_razorpay_payment_id", "orders", ["latest_razorpay_payment_id"], unique=True)
    op.create_index("ix_orders_status", "orders", ["status"], unique=False)

    op.create_table(
        "payment_attempts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("razorpay_order_id", sa.String(length=64), nullable=False),
        sa.Column("razorpay_payment_id", sa.String(length=64), nullable=True),
        sa.Column("gateway_signature", sa.String(length=255), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("verification_source", sa.String(length=30), nullable=True),
        sa.Column("failure_code", sa.String(length=64), nullable=True),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("attempt_number >= 1", name="ck_attempt_number_positive"),
        sa.CheckConstraint(
            "status IN ('CREATED', 'PENDING', 'FAILED', 'CAPTURED', 'CANCELLED')",
            name="ck_attempt_valid_status",
        ),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("order_id", "attempt_number", name="uq_attempt_order_number"),
    )
    op.create_index("ix_payment_attempts_order_id", "payment_attempts", ["order_id"], unique=False)
    op.create_index("ix_payment_attempts_razorpay_order_id", "payment_attempts", ["razorpay_order_id"], unique=True)
    op.create_index("ix_payment_attempts_razorpay_payment_id", "payment_attempts", ["razorpay_payment_id"], unique=True)
    op.create_index("ix_payment_attempts_status", "payment_attempts", ["status"], unique=False)

    op.create_table(
        "webhook_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("razorpay_event_id", sa.String(length=100), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("razorpay_order_id", sa.String(length=64), nullable=True),
        sa.Column("razorpay_payment_id", sa.String(length=64), nullable=True),
        sa.Column("signature_valid", sa.Boolean(), nullable=False),
        sa.Column("processing_status", sa.String(length=30), nullable=False),
        sa.Column("payload_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_webhook_events_event_type", "webhook_events", ["event_type"], unique=False)
    op.create_index("ix_webhook_events_razorpay_event_id", "webhook_events", ["razorpay_event_id"], unique=True)
    op.create_index("ix_webhook_events_razorpay_order_id", "webhook_events", ["razorpay_order_id"], unique=False)
    op.create_index("ix_webhook_events_razorpay_payment_id", "webhook_events", ["razorpay_payment_id"], unique=False)


def downgrade() -> None:
    """Drop Muzifi payment gateway tables."""
    op.drop_index("ix_webhook_events_razorpay_payment_id", table_name="webhook_events")
    op.drop_index("ix_webhook_events_razorpay_order_id", table_name="webhook_events")
    op.drop_index("ix_webhook_events_razorpay_event_id", table_name="webhook_events")
    op.drop_index("ix_webhook_events_event_type", table_name="webhook_events")
    op.drop_table("webhook_events")

    op.drop_index("ix_payment_attempts_status", table_name="payment_attempts")
    op.drop_index("ix_payment_attempts_razorpay_payment_id", table_name="payment_attempts")
    op.drop_index("ix_payment_attempts_razorpay_order_id", table_name="payment_attempts")
    op.drop_index("ix_payment_attempts_order_id", table_name="payment_attempts")
    op.drop_table("payment_attempts")

    op.drop_index("ix_orders_status", table_name="orders")
    op.drop_index("ix_orders_latest_razorpay_payment_id", table_name="orders")
    op.drop_index("ix_orders_latest_razorpay_order_id", table_name="orders")
    op.drop_index("ix_orders_internal_receipt", table_name="orders")
    op.drop_table("orders")

    op.drop_table("products")
