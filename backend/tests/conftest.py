import os
from uuid import uuid4

# Environment variables win over backend/.env. Assigned, not defaulted, and before
# any src import: the tests write data and must never reach the database in .env.
os.environ.update(
    PROJECT_NAME="wazup-test",
    SECRET_KEY="test-secret-key-that-is-long-enough",
    POSTGRES_SERVER=os.getenv("TEST_POSTGRES_SERVER", "localhost"),
    POSTGRES_PORT=os.getenv("TEST_POSTGRES_PORT", "5433"),
    POSTGRES_USER="postgres",
    POSTGRES_PASSWORD="test",
    POSTGRES_DB="wazup_test",
    POSTGRES_SSLMODE="disable",
    RABBITMQ_URL="",  # test_rabbitmq.py builds its own managers
    CLOUDINARY_CLOUD_NAME="test",
    CLOUDINARY_API_KEY="test",
    CLOUDINARY_API_SECRET="test",
)

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from src.main import app


@pytest.fixture(scope="session")
def migrated_db():
    config = Config("src/alembic.ini")
    config.config_file_name = None  # keep the app's logging setup
    config.set_main_option("script_location", "src/alembic")
    command.upgrade(config, "head")


@pytest.fixture
def client():
    # https: the refresh cookie is Secure
    return TestClient(app, base_url="https://testserver", raise_server_exceptions=False)


@pytest.fixture
def new_user(migrated_db):
    def create() -> TestClient:
        """A signed-in client of its own, with the user's id in client.user_id."""
        client = TestClient(app, base_url="https://testserver")
        name = uuid4().hex[:12]
        user = {"username": name, "email": f"{name}@example.com", "password": "secret123", "firstName": "T", "lastName": "U"}
        assert client.post("/api/v1/auth/signup", json=user).status_code == 201
        signin = client.post("/api/v1/auth/signin", data={"username": user["email"], "password": user["password"]})
        client.headers["Authorization"] = f"Bearer {signin.json()['access_token']}"
        client.user_id = client.get("/api/v1/users/me").json()["id"]
        client.signin = signin
        return client
    return create
