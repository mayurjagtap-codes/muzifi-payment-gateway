# System Architecture & Design Decisions

## 1. System Diagram

```text
Flutter Android App  --->  FastAPI Backend  --->  PostgreSQL (orders, attempts, webhooks)
        |                         |
        | (Checkout UI)           | (Create Order, Verify Payment, Refund)
        v                         v
   Razorpay Sandbox  -------->  FastAPI Webhook (/api/webhooks/razorpay)
```

---

## 2. Key Design Decisions

1. **Secrets Never Leave the Backend:**
   - `RAZORPAY_KEY_SECRET` and `RAZORPAY_WEBHOOK_SECRET` stay in `backend/.env`.
   - Flutter only receives the public `RAZORPAY_KEY_ID`.

2. **Server-Side Amount Validation:**
   - Flutter sends `product_id`. FastAPI loads the price from PostgreSQL `products` and rejects tampered client amounts with `400 Bad Request`.

3. **Two-Step Payment Verification:**
   - Backend checks `HMAC-SHA256(razorpay_order_id + "|" + razorpay_payment_id, RAZORPAY_KEY_SECRET)` and then fetches the payment from Razorpay to confirm `status == "captured"`.

4. **Raw-Body Webhook Verification & Idempotency:**
   - Webhooks verify `X-Razorpay-Signature` against the exact raw HTTP body bytes (`await request.body()`) using `RAZORPAY_WEBHOOK_SECRET`.
   - `X-Razorpay-Event-Id` is stored with a PostgreSQL `UNIQUE` constraint so duplicate webhook retries return `200 OK` (`IGNORED_DUPLICATE`).

5. **Safe Status Transitions & Retries:**
   - Supported states: `CREATED`, `PENDING`, `FAILED`, `CAPTURED`, `CANCELLED`.
   - `CAPTURED` is final — delayed `payment.failed` webhooks cannot downgrade it (`IGNORED_STALE`).
   - Retrying a failed/cancelled order creates a new `PaymentAttempt` (`#2`, `#3`...) while keeping previous failed attempts intact.

---

## 3. Database Tables (PostgreSQL)

- **`products`:** Product ID, name, price in paise (`amount_paise`), currency.
- **`orders`:** Order UUID, `internal_receipt`, `product_id`, amount, current `status`, latest Razorpay IDs, optional refund fields, timestamps.
- **`payment_attempts`:** `order_id`, `attempt_number`, `razorpay_order_id`, `razorpay_payment_id`, `status`, `verification_source`, failure reason.
- **`webhook_events`:** `razorpay_event_id` (`UNIQUE`), `event_type`, `signature_valid`, `processing_status`, raw JSON payload, timestamps.

---

## 4. Refund Workflow

- Refunds work only on `CAPTURED` orders via `POST /api/payments/{id}/refund`.
- FastAPI calls Razorpay's refund API and saves only the gateway-returned `refund_id` and `refund_status` (`pending` or `processed`).
