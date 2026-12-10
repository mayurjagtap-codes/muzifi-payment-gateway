# Testing Guide & Results

## 1. Automated Test Results

- **Backend (`pytest -v` in `backend/`):** **12 passed** (runs against PostgreSQL test DB `muzifi_payments_test`).
  - Covers: product catalog, tampered amount (`400`), unknown product/order (`404`), valid signature capture (`CAPTURED`), invalid signature (`400`), retry preserving failed attempt (`#1 FAILED` -> `#2 CAPTURED`), duplicate retry blocked (`409`), cancel & history filter, webhook signature rejection, duplicate webhook (`IGNORED_DUPLICATE`), out-of-order `payment.failed` ignored (`IGNORED_STALE`), and sandbox refund.
- **Flutter (`flutter analyze --no-fatal-infos` & `flutter test`):** **0 errors**, **2 passed**.

---

## 2. Test Scenarios Checklist

| # | Scenario | How to Test | Result |
| :- | :--- | :--- | :--- |
| 1 | **Successful Payment** | Pay in Flutter using Razorpay Test Mode (Netbanking Success or Test Card `4100 2800 0000 1007`) | Verified -> `CAPTURED` |
| 2 | **Failed Payment** | Choose Netbanking Failure or <4 digit OTP on Test Card | Synced -> `FAILED` |
| 3 | **Cancelled Payment** | Close Razorpay Checkout using Android Back button | Recorded -> `CANCELLED` |
| 4 | **Pending Payment** | Send `payment.authorized` webhook or sync before capture | Status -> `PENDING` |
| 5 | **Invalid Signature** | Postman request #5 with wrong `razorpay_signature` | `400 Bad Request` |
| 6 | **Tampered Amount** | Postman request #4 with `expected_amount_paise: 100` | `400 Bad Request` |
| 7 | **Unknown Transaction** | Postman request #7 with random UUID | `404 Not Found` |
| 8 | **Duplicate Webhook** | Send same `X-Razorpay-Event-Id` twice to `/api/webhooks/razorpay` | 1st `PROCESSED`, 2nd `IGNORED_DUPLICATE` |
| 9 | **Retry & Duplicate Guard** | Retry a failed order -> `#1 FAILED`, `#2 CAPTURED`; retry a `CAPTURED` order | `CAPTURED` retry blocked (`409 Conflict`) |
| 10 | **Transaction History** | Open History screen in Flutter or `GET /api/payments/history` | Newest-first list with status filters |

---

## 3. Live Webhook Testing (Optional Tunnel)

1. Run `uvicorn app.main:app --reload --host 0.0.0.0 --port 8000`
2. Run `ngrok http 8000`
3. Set `https://<your-ngrok-url>/api/webhooks/razorpay` in Razorpay Dashboard (Test Mode) Webhooks and put the secret in `backend/.env` (`RAZORPAY_WEBHOOK_SECRET`).

---

## 4. Screenshots

See [docs/screenshots/README.md](screenshots/README.md) for the screenshot list.
