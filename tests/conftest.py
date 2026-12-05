"""Test setup.

The tests run against a SEPARATE database (default: MySQL schema `notes_test`),
never your development data. Create it once in MySQL:

    CREATE DATABASE notes_test CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
    GRANT ALL PRIVILEGES ON notes_test.* TO 'notevault'@'localhost';

Use another URL with:  TEST_DATABASE_URL=mysql+pymysql://user:pass@host:3306/notes_test

IMPORTANT: DATABASE_URL is overridden *before* `app` is imported, because
app/database.py creates its engine from the settings at import time.
"""
import os
from collections.abc import Callable, Iterator

import pytest
from sqlalchemy.engine import make_url

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "mysql+pymysql://notevault:notevault_pass@localhost:3306/notes_test",
)

# Safety net: refuse to run if the database name does not look like a test DB.
if "test" not in (make_url(TEST_DATABASE_URL).database or "").lower():
    raise RuntimeError(
        f"Refusing to run tests against {TEST_DATABASE_URL!r}: "
        "the database name must contain 'test'."
    )

os.environ["DATABASE_URL"] = TEST_DATABASE_URL  # env vars beat the .env file
os.environ.setdefault("JWT_SECRET", "test-secret-not-for-production-use-0123456789")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402

Headers = dict[str, str]


@pytest.fixture(autouse=True)
def _clean_database() -> Iterator[None]:
    """Fresh, empty tables for every test."""
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def db() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session


def _register_and_login(client: TestClient, email: str) -> Headers:
    """Use the real auth endpoints and return Bearer headers."""
    password = "password123"
    r = client.post(
        "/auth/register", json={"email": email, "name": email.split("@")[0], "password": password}
    )
    assert r.status_code == 201, r.text
    r = client.post("/auth/login", data={"username": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def user_a(client: TestClient) -> Headers:
    return _register_and_login(client, "alice@example.com")


@pytest.fixture
def user_b(client: TestClient) -> Headers:
    return _register_and_login(client, "bob@example.com")


@pytest.fixture
def make_note(client: TestClient) -> Callable[..., int]:
    """make_note(headers, title="x", **extra_fields) -> new note id."""

    def _make(headers: Headers, title: str = "note", **extra: object) -> int:
        r = client.post("/notes", json={"title": title, "content": "body", **extra}, headers=headers)
        assert r.status_code == 201, r.text
        return r.json()["id"]

    return _make