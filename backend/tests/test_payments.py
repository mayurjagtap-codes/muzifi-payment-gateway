"""Phase 3 tests for core Muzifi payment APIs and security invariants."""

import uuid

from fastapi.testclient import TestClient

from tests.conftest import FakeRazorpayGateway, sign_checkout


def _sample_order_payload(**overrides) -> dict:
    payload = {
        "product_id": "prod_muzifi_pro",
        "customer_name": "Vaibhav Jagtap",
        "customer_email": "vaibhav@example.com",
        "customer_phone": "9876543210",
    }
    payload.update(overrides)
    return payload


def test_list_products_returns_seeded_catalog(client: TestClient) -> None:
    resp = client.get("/api/products")
    assert resp.status_code == 200
    items = resp.json()
    assert len(items) == 2
    assert items[0]["id"] == "prod_muzifi_starter"
    assert items[1]["amount_paise"] == 49900


def test_create_order_rejects_tampered_amount(client: TestClient) -> None:
    resp = client.post(
        "/api/payments/create-order",
        json=_sample_order_payload(expected_amount_paise=100),
    )
    assert resp.status_code == 400
    assert "Amount validation failed" in resp.json()["detail"]


def test_create_order_rejects_unknown_product(client: TestClient) -> None:
    resp = client.post(
        "/api/payments/create-order",
        json=_sample_order_payload(product_id="prod_does_not_exist"),
    )
    assert resp.status_code == 404


def test_successful_payment_verification_marks_captured(
    client: TestClient, fake_gateway: FakeRazorpayGateway
) -> None:
    create_resp = client.post("/api/payments/create-order", json=_sample_order_payload())
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["amount_paise"] == 49900
    assert created["status"] == "CREATED"
    assert created["attempt_number"] == 1
    assert "unit_test_secret" not in str(created)

    rzp_order_id = created["razorpay_order_id"]
    rzp_payment_id = "pay_test_success_01"
    fake_gateway.payments_by_id[rzp_payment_id] = {
        "id": rzp_payment_id,
        "order_id": rzp_order_id,
        "amount": 49900,
        "currency": "INR",
        "status": "captured",
    }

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
    verified = verify_resp.json()
    assert verified["status"] == "CAPTURED"
    assert verified["latest_razorpay_payment_id"] == rzp_payment_id
    assert len(verified["attempts"]) == 1
    assert verified["attempts"][0]["status"] == "CAPTURED"

    # Retrying an already CAPTURED order must be blocked to prevent duplicate payment
    retry_resp = client.post(f"/api/payments/{created['order_id']}/retry")
    assert retry_resp.status_code == 409


def test_invalid_signature_is_rejected_without_capturing(
    client: TestClient, fake_gateway: FakeRazorpayGateway
) -> None:
    created = client.post(
        "/api/payments/create-order", json=_sample_order_payload()
    ).json()

    verify_resp = client.post(
        "/api/payments/verify",
        json={
            "order_id": created["order_id"],
            "razorpay_order_id": created["razorpay_order_id"],
            "razorpay_payment_id": "pay_test_bad_sig",
            "razorpay_signature": "tampered_invalid_signature",
        },
    )
    assert verify_resp.status_code == 400

    status_resp = client.get(f"/api/payments/{created['order_id']}/status")
    assert status_resp.status_code == 200
    assert status_resp.json()["status"] == "CREATED"


def test_unknown_transaction_returns_404(client: TestClient) -> None:
    missing_id = str(uuid.uuid4())
    assert client.get(f"/api/payments/{missing_id}/status").status_code == 404
    assert client.post(f"/api/payments/{missing_id}/retry").status_code == 404


def test_pending_payment_then_retry_preserves_failed_attempt(
    client: TestClient, fake_gateway: FakeRazorpayGateway
) -> None:
    created = client.post(
        "/api/payments/create-order", json=_sample_order_payload()
    ).json()
    rzp_order_1 = created["razorpay_order_id"]

    # Simulate gateway reporting a failed payment on attempt #1
    fake_gateway.payments_by_order[rzp_order_1] = [
        {
            "id": "pay_test_fail_01",
            "order_id": rzp_order_1,
            "amount": 49900,
            "currency": "INR",
            "status": "failed",
            "error_code": "BAD_REQUEST_ERROR",
            "error_description": "Payment failed due to insufficient funds",
        }
    ]
    status_after_fail = client.get(f"/api/payments/{created['order_id']}/status").json()
    assert status_after_fail["status"] == "FAILED"
    assert status_after_fail["attempts"][0]["status"] == "FAILED"

    # Retry must create Attempt #2 while preserving Attempt #1
    retry = client.post(f"/api/payments/{created['order_id']}/retry")
    assert retry.status_code == 200
    retry_data = retry.json()
    assert retry_data["attempt_number"] == 2
    assert retry_data["razorpay_order_id"] != rzp_order_1

    rzp_order_2 = retry_data["razorpay_order_id"]
    rzp_pay_2 = "pay_test_success_02"
    fake_gateway.payments_by_id[rzp_pay_2] = {
        "id": rzp_pay_2,
        "order_id": rzp_order_2,
        "amount": 49900,
        "currency": "INR",
        "status": "captured",
    }
    verified = client.post(
        "/api/payments/verify",
        json={
            "order_id": created["order_id"],
            "razorpay_order_id": rzp_order_2,
            "razorpay_payment_id": rzp_pay_2,
            "razorpay_signature": sign_checkout(rzp_order_2, rzp_pay_2),
        },
    ).json()

    assert verified["status"] == "CAPTURED"
    assert len(verified["attempts"]) == 2
    assert verified["attempts"][0]["attempt_number"] == 1
    assert verified["attempts"][0]["status"] == "FAILED"
    assert verified["attempts"][1]["attempt_number"] == 2
    assert verified["attempts"][1]["status"] == "CAPTURED"


def test_cancel_and_history_endpoints(client: TestClient) -> None:
    created = client.post(
        "/api/payments/create-order", json=_sample_order_payload()
    ).json()
    cancel_resp = client.post(
        f"/api/payments/{created['order_id']}/cancel",
        json={"reason": "Closed Razorpay modal"},
    )
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "CANCELLED"

    history_resp = client.get("/api/payments/history?status=CANCELLED")
    assert history_resp.status_code == 200
    data = history_resp.json()
    assert data["total"] == 1
    assert data["orders"][0]["order_id"] == created["order_id"]
