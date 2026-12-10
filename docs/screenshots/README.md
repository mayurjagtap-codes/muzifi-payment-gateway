# Demonstration Screenshots

Place your demonstration screenshots in this folder before pushing to GitHub:

1. `01_flutter_home_screen.png` — Product catalog (`₹199`, `₹499`, `₹999`), prefill form, and Pay Now button.
2. `02_razorpay_sandbox_checkout.png` — Razorpay Test Mode checkout sheet launched from Flutter.
3. `03_payment_result_captured.png` — Payment Result screen showing `CAPTURED` status and verified Razorpay IDs.
4. `04_payment_result_retry_flow.png` — Order showing preserved Attempt `#1` (`FAILED`/`PENDING`) and Attempt `#2` (`CAPTURED`).
5. `05_transaction_history.png` — Transaction History showing `CAPTURED`, `FAILED`, `PENDING`, and `CANCELLED` records with filter chips.
6. `06_swagger_api_docs.png` — FastAPI Swagger UI (`http://127.0.0.1:8000/docs`).
7. `07_duplicate_payment_blocked_409.png` — Swagger/Postman `409 Conflict` when retrying an already `CAPTURED` order.
8. `08_invalid_signature_tampered_amount_400.png` — Postman `400 Bad Request` responses for tampered amount and invalid signature.
9. `09_pytest_passing_12_tests.png` — Terminal output showing `12 passed` in `pytest -v`.
10. `10_postgres_tables_and_webhooks.png` — `psql` / pgAdmin view of `orders`, `payment_attempts`, and `webhook_events`.
