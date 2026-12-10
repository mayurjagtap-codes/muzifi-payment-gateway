"""FastAPI application entrypoint for Muzifi Payment Gateway."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.config import get_settings
from app.database import engine
from app.routes.payments import router as payments_router
from app.routes.webhooks import router as webhooks_router

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description=(
        "Secure Razorpay Sandbox Payment Gateway POC with server-side amount "
        "validation, HMAC-SHA256 verification, idempotent webhooks, and retry tracking."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(payments_router)
app.include_router(webhooks_router)


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    """Verify API process and PostgreSQL database connectivity."""
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}
