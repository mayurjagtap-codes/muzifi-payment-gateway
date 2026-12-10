"""Pytest fixtures wired to an isolated PostgreSQL test database."""

from collections.abc import Generator
import hashlib
import hmac

from fastapi.testclient import TestClient
import psycopg
from psycopg import sql
import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.database import Base
from app.main import app
from app.models import Order, PaymentAttempt, Product, WebhookEvent
from app.routes.payments import get_payment_service
from app.routes.webhooks import get_webhook_service
from app.services.payment_service import PaymentService
from app.services.razorpay_service import RazorpayService
from app.services.webhook_service import WebhookService


TEST_KEY_ID = "rzp_test_unit_key"
TEST_KEY_SECRET = "unit_test_secret_12345"
TEST_WEBHOOK_SECRET = "unit_webhook_secret_67890"


class FakeRazorpayGateway(RazorpayService):
    """Deterministic Razorpay gateway double that still runs real HMAC-SHA256 math."""

    def __init__(self, settings: Settings) -> None:
        super().__init__(settings=settings)
        self._order_counter = 0
        self.payments_by_id: dict[str, dict] = {}
        self.payments_by_order: dict[str, list[dict]] = {}

    def create_order(
        self,
        *,
        amount_paise: int,
        currency: str,
        receipt: str,
        notes: dict[str, str] | None = None,
    ) -> dict:
        self._order_counter += 1
        return {
            "id": f"order_test_{self._order_counter:04d}",
            "amount": amount_paise,
            "currency": currency,
            "receipt": receipt,
            "status": "created",
            "notes": notes or {},
        }

    def fetch_payment(self, razorpay_payment_id: str) -> dict:
        return self.payments_by_id[razorpay_payment_id]

    def capture_payment(
        self, razorpay_payment_id: str, amount_paise: int, currency: str = "INR"
    ) -> dict:
        payment = self.payments_by_id[razorpay_payment_id]
        payment["status"] = "captured"
        return payment

    def fetch_order_payments(self, razorpay_order_id: str) -> list[dict]:
        return list(self.payments_by_order.get(razorpay_order_id, []))

    def create_refund(
        self, razorpay_payment_id: str, amount_paise: int | None = None
    ) -> dict:
        payment = self.payments_by_id[razorpay_payment_id]
        return {
            "id": f"rfnd_test_{razorpay_payment_id}",
            "payment_id": razorpay_payment_id,
            "amount": amount_paise or payment["amount"],
            "currency": payment["currency"],
            "status": "pending",
        }


def sign_checkout(order_id: str, payment_id: str, secret: str = TEST_KEY_SECRET) -> str:
    """Compute authentic Razorpay checkout HMAC-SHA256 signature for tests."""
    msg = f"{order_id}|{payment_id}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def sign_webhook(raw_body: bytes, secret: str = TEST_WEBHOOK_SECRET) -> str:
    """Compute authentic Razorpay webhook HMAC-SHA256 signature on raw body bytes."""
    return hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


@pytest.fixture(scope="session")
def test_db_engine():
    """Create isolated muzifi_payments_test database and schema once per session."""
    base_settings = Settings()
    url = make_url(base_settings.database_url)
    test_db_name = f"{url.database}_test"

    with psycopg.connect(
        host=url.host or "localhost",
        port=url.port or 5432,
        user=url.username or "postgres",
        password=url.password,
        dbname="postgres",
        connect_timeout=3,
        autocommit=True,
    ) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (test_db_name,))
            if cur.fetchone() is None:
                cur.execute(
                    sql.SQL("CREATE DATABASE {}").format(sql.Identifier(test_db_name))
                )

    test_url = url.set(database=test_db_name)
    engine = create_engine(test_url, pool_pre_ping=True)
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture()
def db_session(test_db_engine) -> Generator[Session, None, None]:
    """Provide a clean test DB session with seeded products before each test."""
    TestingSession = sessionmaker(
        bind=test_db_engine, autocommit=False, autoflush=False, expire_on_commit=False
    )
    session = TestingSession()
    session.query(WebhookEvent).delete()
    session.query(PaymentAttempt).delete()
    session.query(Order).delete()
    session.query(Product).delete()
    session.add_all(
        [
            Product(
                id="prod_muzifi_starter",
                name="Muzifi Music Starter Pass",
                description="30-day starter pass",
                amount_paise=19900,
                currency="INR",
                is_active=True,
            ),
            Product(
                id="prod_muzifi_pro",
                name="Muzifi Pro Annual",
                description="1-year pro plan",
                amount_paise=49900,
                currency="INR",
                is_active=True,
            ),
        ]
    )
    session.commit()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def test_settings() -> Settings:
    """Return deterministic test settings."""
    return Settings(
        razorpay_key_id=TEST_KEY_ID,
        razorpay_key_secret=TEST_KEY_SECRET,
        razorpay_webhook_secret=TEST_WEBHOOK_SECRET,
    )


@pytest.fixture()
def fake_gateway(test_settings: Settings) -> FakeRazorpayGateway:
    """Provide isolated gateway double."""
    return FakeRazorpayGateway(settings=test_settings)


@pytest.fixture()
def client(
    db_session: Session, fake_gateway: FakeRazorpayGateway, test_settings: Settings
) -> Generator[TestClient, None, None]:
    """FastAPI TestClient wired to the isolated test DB and fake gateway."""

    def override_payment_service() -> PaymentService:
        return PaymentService(db=db_session, gateway=fake_gateway, settings=test_settings)

    def override_webhook_service() -> WebhookService:
        return WebhookService(db=db_session, gateway=fake_gateway, settings=test_settings)

    app.dependency_overrides[get_payment_service] = override_payment_service
    app.dependency_overrides[get_webhook_service] = override_webhook_service
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
