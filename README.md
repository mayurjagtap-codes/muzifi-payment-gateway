# Muzifi Payment Gateway Integration (POC)

A simple, secure **Flutter + FastAPI + PostgreSQL + Razorpay (Test Mode)** payment gateway Proof of Concept.  
All payment amounts, order creation, signature checks, and webhook updates happen safely on the backend.

---

## Tech Stack

- **Frontend:** Flutter & Dart (`razorpay_flutter ^1.4.7`, `http ^1.2.2`)
- **Backend:** Python & FastAPI (`uvicorn`, `razorpay`, `pydantic-settings`)
- **Database:** PostgreSQL + SQLAlchemy + Alembic
- **Testing:** Pytest, Flutter Test, Postman, Android Emulator

---

## How It Works (Simple Flow)

1. **Product & Order Creation:** Flutter sends `product_id` to FastAPI. Backend reads the real price from PostgreSQL (`products` table) and creates a Razorpay order.
2. **Checkout:** Flutter opens Razorpay Sandbox Checkout using only the public `RAZORPAY_KEY_ID` (never the secret).
3. **Verification:** On success, Flutter sends `payment_id`, `order_id`, and `signature` to `/api/payments/verify`. FastAPI checks the `HMAC-SHA256` signature and confirms `captured` status from Razorpay API.
4. **Retries & History:** If a payment fails or is cancelled, retrying creates a new `PaymentAttempt` while keeping the old attempt in PostgreSQL. Already-paid (`CAPTURED`) orders block duplicate retries (`409 Conflict`).
5. **Webhooks:** `/api/webhooks/razorpay` verifies the raw request body using `RAZORPAY_WEBHOOK_SECRET` and stores `X-Razorpay-Event-Id` with a `UNIQUE` constraint to ignore duplicate notifications.

---

## Folder Structure

```text
muzifi-payment-gateway/
├── .gitignore
├── README.md
├── backend/              # FastAPI app, Alembic migrations, pytest tests
├── frontend/flutter_app/ # Flutter Android app
└── docs/                 # Architecture, implementation, API, testing & screenshots
```

---

## Quick Setup (Windows)

### 1. Prerequisites
- Python 3.11+ & PostgreSQL 15+
- Flutter SDK (`flutter` in `PATH`) & Android Studio (Emulator + SDK Command-line Tools)
- Razorpay Test Mode account (`Key ID`, `Key Secret`, `Webhook Secret`)

### 2. Backend Setup
```powershell
# Create database
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -c "CREATE DATABASE muzifi_payments;"

# Install dependencies
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Setup .env (copy .env.example and add your DB password + Razorpay test keys)
Copy-Item .env.example .env

# Create tables & seed sample products
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m app.seed

# Run FastAPI server
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000
```
- Swagger API Docs: `http://127.0.0.1:8000/docs`
- Run Backend Tests: `.\.venv\Scripts\python.exe -m pytest -v`

### 3. Flutter App Setup
```powershell
cd frontend\flutter_app
flutter pub get
flutter test
flutter run
```
*(For a physical Android phone on the same Wi-Fi, run: `flutter run --dart-define=API_BASE_URL=http://<YOUR_PC_IP>:8000`)*

---

## Documentation

- [Architecture & Design Decisions](docs/architecture.md)
- [Implementation Overview](docs/implementation.md)
- [API Reference](docs/api_documentation.md)
- [Testing & Results](docs/testing.md)
- [Postman Collection](docs/Muzifi_Payment_Gateway.postman_collection.json)
- [Screenshots](docs/screenshots/README.md)
