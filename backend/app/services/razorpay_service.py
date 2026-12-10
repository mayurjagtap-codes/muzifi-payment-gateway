"""Razorpay SDK wrapper and cryptographic HMAC-SHA256 verification helpers."""

import hashlib
import hmac
from typing import Any

import razorpay
from razorpay.errors import BadRequestError, GatewayError, ServerError

from app.config import Settings, get_settings


class GatewayCommunicationError(Exception):
    """Raised when Razorpay API fails or credentials are missing."""


class RazorpayService:
    """Encapsulates all server-to-server Razorpay API calls and signature checks."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._client: razorpay.Client | None = None

    @property
    def client(self) -> razorpay.Client:
        """Lazily initialize and return an authenticated Razorpay SDK client."""
        if not self.settings.razorpay_key_id or not self.settings.razorpay_key_secret:
            raise GatewayCommunicationError(
                "Razorpay API credentials are not configured in backend/.env"
            )
        if self._client is None:
            self._client = razorpay.Client(
                auth=(self.settings.razorpay_key_id, self.settings.razorpay_key_secret)
            )
        return self._client

    def create_order(
        self,
        *,
        amount_paise: int,
        currency: str,
        receipt: str,
        notes: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Create a Razorpay order on the server with auto-capture enabled."""
        payload: dict[str, Any] = {
            "amount": amount_paise,
            "currency": currency,
            "receipt": receipt,
            "payment_capture": 1,
            "notes": notes or {},
        }
        try:
            return self.client.order.create(data=payload)
        except (BadRequestError, GatewayError, ServerError, Exception) as exc:
            raise GatewayCommunicationError(
                f"Failed to create Razorpay order: {exc}"
            ) from exc

    def verify_checkout_signature(
        self,
        *,
        razorpay_order_id: str,
        razorpay_payment_id: str,
        razorpay_signature: str,
    ) -> bool:
        """Verify checkout signature using HMAC-SHA256(order_id|payment_id, key_secret)."""
        secret = self.settings.razorpay_key_secret
        if not secret:
            raise GatewayCommunicationError(
                "RAZORPAY_KEY_SECRET is not configured for signature verification"
            )
        message = f"{razorpay_order_id}|{razorpay_payment_id}".encode("utf-8")
        expected_signature = hmac.new(
            key=secret.encode("utf-8"),
            msg=message,
            digestmod=hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected_signature, razorpay_signature.strip())

    def verify_webhook_signature(
        self,
        *,
        raw_body: bytes,
        received_signature: str,
    ) -> bool:
        """Verify Razorpay webhook signature against exact unparsed raw body bytes."""
        webhook_secret = self.settings.razorpay_webhook_secret
        if not webhook_secret or not received_signature:
            return False
        expected_signature = hmac.new(
            key=webhook_secret.encode("utf-8"),
            msg=raw_body,
            digestmod=hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected_signature, received_signature.strip())

    def fetch_payment(self, razorpay_payment_id: str) -> dict[str, Any]:
        """Fetch authoritative payment state directly from Razorpay API."""
        try:
            return self.client.payment.fetch(razorpay_payment_id)
        except (BadRequestError, GatewayError, ServerError, Exception) as exc:
            raise GatewayCommunicationError(
                f"Failed to fetch payment '{razorpay_payment_id}': {exc}"
            ) from exc

    def capture_payment(
        self, razorpay_payment_id: str, amount_paise: int, currency: str = "INR"
    ) -> dict[str, Any]:
        """Capture an authorized payment on Razorpay."""
        try:
            return self.client.payment.capture(
                razorpay_payment_id, amount_paise, {"currency": currency}
            )
        except (BadRequestError, GatewayError, ServerError, Exception) as exc:
            raise GatewayCommunicationError(
                f"Failed to capture payment '{razorpay_payment_id}': {exc}"
            ) from exc

    def fetch_order_payments(self, razorpay_order_id: str) -> list[dict[str, Any]]:
        """Fetch all payment attempts recorded under a Razorpay order ID."""
        try:
            response = self.client.order.payments(razorpay_order_id)
            return list(response.get("items", []))
        except (BadRequestError, GatewayError, ServerError, Exception) as exc:
            raise GatewayCommunicationError(
                f"Failed to fetch payments for order '{razorpay_order_id}': {exc}"
            ) from exc

    def create_refund(
        self, razorpay_payment_id: str, amount_paise: int | None = None
    ) -> dict[str, Any]:
        """Initiate a sandbox refund via Razorpay API for a captured payment."""
        payload: dict[str, Any] = {}
        if amount_paise is not None:
            payload["amount"] = amount_paise
        try:
            return self.client.payment.refund(razorpay_payment_id, payload)
        except (BadRequestError, GatewayError, ServerError, Exception) as exc:
            raise GatewayCommunicationError(
                f"Failed to refund payment '{razorpay_payment_id}': {exc}"
            ) from exc
