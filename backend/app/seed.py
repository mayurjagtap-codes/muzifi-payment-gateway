"""Idempotent database seeder for Muzifi sample products."""

from sqlalchemy import select

from app.database import SessionLocal
from app.models import Product

DEFAULT_PRODUCTS = [
    {
        "id": "prod_muzifi_starter",
        "name": "Muzifi Music Starter Pass",
        "description": "30-day ad-free streaming and lossless audio access.",
        "amount_paise": 19900,
        "currency": "INR",
        "is_active": True,
    },
    {
        "id": "prod_muzifi_pro",
        "name": "Muzifi Pro Annual",
        "description": "1-year Muzifi Pro subscription with offline downloads.",
        "amount_paise": 49900,
        "currency": "INR",
        "is_active": True,
    },
    {
        "id": "prod_muzifi_studio",
        "name": "Muzifi Creator Studio Pack",
        "description": "Creator analytics, stem export, and priority licensing.",
        "amount_paise": 99900,
        "currency": "INR",
        "is_active": True,
    },
]


def seed_products() -> None:
    """Insert or update default Muzifi catalog products safely."""
    with SessionLocal() as db:
        for item in DEFAULT_PRODUCTS:
            existing = db.scalar(select(Product).where(Product.id == item["id"]))
            if existing is None:
                db.add(Product(**item))
            else:
                existing.name = item["name"]
                existing.description = item["description"]
                existing.amount_paise = item["amount_paise"]
                existing.currency = item["currency"]
                existing.is_active = item["is_active"]
        db.commit()
    print("Seeded Muzifi products successfully.")


if __name__ == "__main__":
    seed_products()
