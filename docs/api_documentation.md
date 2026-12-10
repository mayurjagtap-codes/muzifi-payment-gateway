# API Reference

Base URL: `http://127.0.0.1:8000` (Swagger UI: `http://127.0.0.1:8000/docs`)

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Check API and PostgreSQL connection |
| `GET` | `/api/products` | List active products and server prices |
| `POST` | `/api/payments/create-order` | Validate product/amount and create Razorpay order |
| `POST` | `/api/payments/verify` | Verify HMAC-SHA256 signature and confirm `captured` status |
| `GET` | `/api/payments/{id}/status` | Get order status and all attempts (syncs with Razorpay) |
| `GET` | `/api/payments/history` | List orders newest-first (optional `?status=CAPTURED`) |
| `POST` | `/api/payments/{id}/retry` | Create a new Razorpay order & attempt (`409` if already paid) |
| `POST` | `/api/payments/{id}/cancel` | Mark unpaid checkout as `CANCELLED` |
| `POST` | `/api/payments/{id}/refund` | Request Razorpay sandbox refund on a `CAPTURED` order |
| `POST` | `/api/webhooks/razorpay` | Verify raw-body webhook signature and process idempotently |
