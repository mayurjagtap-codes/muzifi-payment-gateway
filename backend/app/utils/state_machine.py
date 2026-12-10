"""Payment status definitions and safe state-transition guards."""

from enum import StrEnum


class PaymentStatus(StrEnum):
    """Canonical lifecycle states for orders and payment attempts."""

    CREATED = "CREATED"
    PENDING = "PENDING"
    FAILED = "FAILED"
    CAPTURED = "CAPTURED"
    CANCELLED = "CANCELLED"


# Allowed direct transitions for a single payment attempt or order update.
# CAPTURED is terminal for payment collection so stale/out-of-order webhooks
# can never downgrade a successfully paid order.
ALLOWED_TRANSITIONS: dict[PaymentStatus, set[PaymentStatus]] = {
    PaymentStatus.CREATED: {
        PaymentStatus.PENDING,
        PaymentStatus.FAILED,
        PaymentStatus.CAPTURED,
        PaymentStatus.CANCELLED,
    },
    PaymentStatus.PENDING: {
        PaymentStatus.CAPTURED,
        PaymentStatus.FAILED,
        PaymentStatus.CANCELLED,
    },
    PaymentStatus.FAILED: {
        # Allowed only when starting a new retry attempt or if a late capture arrives
        PaymentStatus.CREATED,
        PaymentStatus.PENDING,
        PaymentStatus.CAPTURED,
    },
    PaymentStatus.CANCELLED: {
        # Allowed when user starts a new retry attempt after cancelling checkout
        PaymentStatus.CREATED,
        PaymentStatus.PENDING,
        PaymentStatus.CAPTURED,
    },
    PaymentStatus.CAPTURED: set(),
}


def can_transition(current: str, target: str) -> bool:
    """Return True if transitioning from current status to target status is safe."""
    try:
        current_state = PaymentStatus(current)
        target_state = PaymentStatus(target)
    except ValueError:
        return False

    if current_state == target_state:
        return True

    return target_state in ALLOWED_TRANSITIONS[current_state]
