# Implementation Overview

## Backend (`backend/app/`)

- **`config.py` & `database.py`:** Loads `.env` settings and manages PostgreSQL sessions (`get_db`).
- **`models/`:** SQLAlchemy tables (`Product`, `Order`, `PaymentAttempt`, `WebhookEvent`).
- **`utils/state_machine.py`:** `PaymentStatus` enum and `can_transition()` rule to block invalid status downgrades.
- **`services/razorpay_service.py`:** Wraps Razorpay SDK (`create_order`, `fetch_payment`, `capture_payment`, `fetch_order_payments`, `create_refund`) and `HMAC-SHA256` signature checks.
- **`services/payment_service.py`:** Validates product price, saves order + attempt `#1`, verifies checkout payments, creates new attempts on retry (blocking `CAPTURED` orders with `409 Conflict`), and handles refunds.
- **`services/webhook_service.py`:** Verifies raw webhook body signature, prevents duplicate events via `UNIQUE(razorpay_event_id)`, and ignores stale out-of-order events.
- **`routes/payments.py` & `routes/webhooks.py`:** Exposes the REST endpoints mounted in `main.py`.

---

## Frontend (`frontend/flutter_app/lib/`)

- **`config/api_config.dart`:** Backend base URL (`http://10.0.2.2:8000` for Android Emulator).
- **`models/payment_models.dart`:** Dart classes for products, orders, attempts, and refunds.
- **`services/payment_api_service.dart`:** Calls FastAPI endpoints (contains no Razorpay secrets).
- **`services/razorpay_checkout_controller.dart`:** Manages `razorpay_flutter` (`open()`, `EVENT_PAYMENT_SUCCESS`, `EVENT_PAYMENT_ERROR`, `clear()`).
- **`screens/home_payment_screen.dart`:** Shows plans, prefill form, and **Pay Now** button.
- **`screens/payment_result_screen.dart`:** Shows verified status, all attempts, **Retry Payment**, **Sync Status**, and **Request Sandbox Refund**.
- **`screens/transaction_history_screen.dart`:** Lists orders newest-first with status filter chips.
