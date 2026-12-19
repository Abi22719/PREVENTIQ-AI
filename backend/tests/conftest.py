import os
import tempfile
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

# Point storage to isolated temp directories for tests
_TEST_TMP = Path(tempfile.mkdtemp(prefix="preventiq_test_"))
os.environ["ENVIRONMENT"] = "development"
os.environ["SEED_DEFAULT_USERS"] = "false"
os.environ["UPLOAD_DIR"] = str(_TEST_TMP / "uploads")
os.environ["PROCESSED_DIR"] = str(_TEST_TMP / "processed")
os.environ["MODEL_REGISTRY_DIR"] = str(_TEST_TMP / "models")
os.environ["GEMINI_ENABLED"] = "false"

from app.core.config import settings
from app.core.database import Base, get_db
from app.core.security import hash_password
from app.main import app
from app.models.auth import User
from app.services.auth_service import ensure_default_roles
from app.services.quality_service import ensure_default_thresholds

settings.UPLOAD_DIR = str(_TEST_TMP / "uploads")
settings.PROCESSED_DIR = str(_TEST_TMP / "processed")
settings.MODEL_REGISTRY_DIR = str(_TEST_TMP / "models")
settings.SEED_DEFAULT_USERS = False
settings.GEMINI_ENABLED = False

TEST_DB_PATH = _TEST_TMP / "test_preventiq.db"
TEST_ENGINE = create_engine(
    f"sqlite:///{TEST_DB_PATH.as_posix()}",
    connect_args={"check_same_thread": False},
)


@event.listens_for(TEST_ENGINE, "connect")
def _fk_pragma(dbapi_connection, _conn_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=TEST_ENGINE)


@pytest.fixture(scope="session", autouse=True)
def setup_database():
    Base.metadata.create_all(bind=TEST_ENGINE)
    db = TestingSessionLocal()
    try:
        roles = ensure_default_roles(db)
        ensure_default_thresholds(db)
        # Seed test users for each role
        users = [
            ("admin@test.ai", "Test Admin", "Admin@1234", "Admin"),
            ("fm@test.ai", "Test Facility Manager", "Manager@1234", "Facility Manager"),
            ("tech@test.ai", "Test Technician", "Tech@1234", "Technician"),
        ]
        for email, full_name, pwd, role_name in users:
            db.add(
                User(
                    email=email,
                    full_name=full_name,
                    hashed_password=hash_password(pwd),
                    role_id=roles[role_name].id,
                    account_status="active",
                )
            )
        db.commit()
    finally:
        db.close()
    yield
    TEST_ENGINE.dispose()


@pytest.fixture()
def db_session():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def client(db_session):
    def _override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def login_headers(client: TestClient, email: str, password: str) -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def admin_headers(client: TestClient):
    return login_headers(client, "admin@test.ai", "Admin@1234")


@pytest.fixture()
def fm_headers(client: TestClient):
    return login_headers(client, "fm@test.ai", "Manager@1234")


@pytest.fixture()
def tech_headers(client: TestClient):
    return login_headers(client, "tech@test.ai", "Tech@1234")
