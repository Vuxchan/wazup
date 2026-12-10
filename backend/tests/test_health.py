import pytest
from sqlalchemy import create_engine

from src.api import health


@pytest.fixture
def database_down(monkeypatch):
    dead = create_engine("postgresql+psycopg://x:x@127.0.0.1:1/x", connect_args={"connect_timeout": 1})
    monkeypatch.setattr(health, "engine", dead)


def test_ready_when_database_answers(client, migrated_db):
    assert client.get("/readyz").status_code == 200


def test_not_ready_when_database_is_down(client, database_down):
    assert client.get("/readyz").status_code == 503


def test_stays_alive_when_database_is_down(client, database_down):
    assert client.get("/healthz").status_code == 200
