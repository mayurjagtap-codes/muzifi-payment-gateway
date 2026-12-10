"""Phase 4 tests for Razorpay webhooks, idempotency, out-of-order events, and refunds."""

import json

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import WebhookEvent
from tests.conftest import FakeRazorpayGateway, sign_checkout, sign_webhook


def _create_order(client: TestClient) -> dict:
    resp = client.post(
        "/api/payments/create-order",
        json={
            "product_id": "prod_muzifi_pro",
            "customer_name": "Vaibhav Jagtap",
            "customer_email": "vaibhav@example.com",
            "customer_phone": "9876543210",
        },
    )
    assert resp.status_code == 201
    return resp.json()


def _payment_webhook_bytes(
    *, event_type: str, rzp_order_id: str, rzp_payment_id: str, amount: int = 49900
) -> bytes:
    # Intentionally include extra whitespace/formatting to prove verification uses raw bytes
    payload = {
        "event": event_type,
        "payload": {
            "payment": {
                "entity": {
                    "id": rzp_payment_id,
                    "order_id": rzp_order_id,
                    "amount": amount,
                    "currency": "INR",
                    "status": event_type.split(".")[-1],
                    "error_code": "BAD_REQUEST_ERROR" if "failed" in event_type else None,
                    "error_description": "Bank declined" if "failed" in event_type else None,
                }
            }
        },
    }
    return json.dumps(payload, indent=2).encode("utf-8")


def test_webhook_rejects_invalid_signature(client: TestClient, db_session: Session) -> None:
    created = _create_order(client)
    raw = _payment_webhook_bytes(
        event_type="payment.captured",
        rzp_order_id=created["razorpay_order_id"],
        rzp_payment_id="pay_wh_invalid_01",
    )

    resp = client.post(
        "/api/webhooks/razorpay",
        content=raw,
        headers={
            "Content-Type": "application/json",
            "X-Razorpay-Signature": "wrong_signature_value",
            "X-Razorpay-Event-Id": "evt_invalid_01",
        },
    )
    assert resp.status_code == 400
    assert db_session.scalar(select(func.count(WebhookEvent.id))) == 0


def test_webhook_captures_order_and_ignores_duplicate_event_id(
    client: TestClient, db_session: Session
) -> None:
    created = _create_order(client)
    raw = _payment_webhook_bytes(
        event_type="payment.captured",
        rzp_order_id=created["razorpay_order_id"],
        rzp_payment_id="pay_wh_cap_01",
    )
    sig = sign_webhook(raw)
    headers = {
        "Content-Type": "application/json",
        "X-Razorpay-Signature": sig,
        "X-Razorpay-Event-Id": "evt_dup_check_01",
    }

    first = client.post("/api/webhooks/razorpay", content=raw, headers=headers)
    assert first.status_code == 200
    assert first.json()["processing_status"] == "PROCESSED"

    status_resp = client.get(f"/api/payments/{created['order_id']}/status?sync=false").json()
    assert status_resp["status"] == "CAPTURED"
    assert status_resp["latest_razorpay_payment_id"] == "pay_wh_cap_01"

    # Re-deliver the exact same X-Razorpay-Event-Id
    duplicate = client.post("/api/webhooks/razorpay", content=raw, headers=headers)
    assert duplicate.status_code == 200
    assert duplicate.json()["status"] == "ignored"
    assert duplicate.json()["processing_status"] == "IGNORED_DUPLICATE"

    assert db_session.scalar(select(func.count(WebhookEvent.id))) == 1


def test_out_of_order_failed_webhook_cannot_downgrade_captured_order(
    client: TestClient, fake_gateway: FakeRazorpayGateway
) -> None:
    created = _create_order(client)
    rzp_order_id = created["razorpay_order_id"]
    rzp_payment_id = "pay_wh_ooo_01"
    fake_gateway.payments_by_id[rzp_payment_id] = {
        "id": rzp_payment_id,
        "order_id": rzp_order_id,
        "amount": 49900,
        "currency": "INR",
        "status": "captured",
    }

    # First, checkout verification marks order CAPTURED
    verify_resp = client.post(
        "/api/payments/verify",
        json={
            "order_id": created["order_id"],
            "razorpay_order_id": rzp_order_id,
            "razorpay_payment_id": rzp_payment_id,
            "razorpay_signature": sign_checkout(rzp_order_id, rzp_payment_id),
        },
    )
    assert verify_resp.status_code == 200
    assert verify_resp.json()["status"] == "CAPTURED"

    # Delayed/out-of-order payment.failed webhook arrives with a different event ID
    stale_raw = _payment_webhook_bytes(
        event_type="payment.failed",
        rzp_order_id=rzp_order_id,
        rzp_payment_id="pay_wh_ooo_stale_fail",
    )
    stale_resp = client.post(
        "/api/webhooks/razorpay",
        content=stale_raw,
        headers={
            "Content-Type": "application/json",
            "X-Razorpay-Signature": sign_webhook(stale_raw),
            "X-Razorpay-Event-Id": "evt_stale_fail_01",
        },
    )
    assert stale_resp.status_code == 200
    assert stale_resp.json()["processing_status"] == "IGNORED_STALE"

    # Order must still remain CAPTURED
    final_status = client.get(
        f"/api/payments/{created['order_id']}/status?sync=false"
    ).json()
    assert final_status["status"] == "CAPTURED"


def test_sandbox_refund_and_refund_processed_webhook(
    client: TestClient, fake_gateway: FakeRazorpayGateway
) -> None:
    created = _create_order(client)

    # Cannot refund before capture
    unpaid_refund = client.post(f"/api/payments/{created['order_id']}/refund")
    assert unpaid_refund.status_code == 400

    rzp_order_id = created["razorpay_order_id"]
    rzp_pay_id = "pay_wh_refund_01"
    fake_gateway.payments_by_id[rzp_pay_id] = {
        "id": rzp_pay_id,
        "order_id": rzp_order_id,
        "amount": 49900,
        "currency": "INR",
        "status": "captured",
    }
    client.post(
        "/api/payments/verify",
        json={
            "order_id": created["order_id"],
            "razorpay_order_id": rzp_order_id,
            "razorpay_payment_id": rzp_pay_id,
            "razorpay_signature": sign_checkout(rzp_order_id, rzp_pay_id),
        },
    )

    refund_resp = client.post(f"/api/payments/{created['order_id']}/refund")
    assert refund_resp.status_code == 200
    refund_data = refund_resp.json()
    assert refund_data["refund_status"] == "pending"
    assert refund_data["refund_id"] == f"rfnd_test_{rzp_pay_id}"

    # Gateway confirms refund via refund.processed webhook
    webhook_payload = json.dumps(
        {
            "event": "refund.processed",
            "payload": {
                "refund": {
                    "entity": {
                        "id": refund_data["refund_id"],
                        "payment_id": rzp_pay_id,
                        "amount": 49900,
                        "status": "processed",
                    }
                }
            },
        }
    ).encode("utf-8")
    wh_resp = client.post(
        "/api/webhooks/razorpay",
        content=webhook_payload,
        headers={
            "Content-Type": "application/json",
            "X-Razorpay-Signature": sign_webhook(webhook_payload),
            "X-Razorpay-Event-Id": "evt_refund_proc_01",
        },
    )
    assert wh_resp.status_code == 200
    assert wh_resp.json()["processing_status"] == "PROCESSED"

    updated_order = client.get(
        f"/api/payments/{created['order_id']}/status?sync=false"
    ).json()
    assert updated_order["refund_status"] == "processed"
