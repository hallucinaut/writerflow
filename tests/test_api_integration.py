"""Integration tests for FastAPI routes — POST, GET, auth guards."""

import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

os.environ.setdefault("SECRET_KEY", "integration-test-secret-key-32bytes!")

import pytest
from fastapi.testclient import TestClient

from app.__main__ import create_app
from app.models.entities import Author, Category


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    """Create a test client with an in-memory database."""
    db_file = str(tmp_path_factory.mktemp("db") / "integration.db")
    os.environ["DATABASE_URL"] = db_file
    app = create_app()
    # Force DB init
    from app.services.base import DatabaseManager
    app.state.db = DatabaseManager(db_file)

    # Seed a default author + category
    auth_repo = app.state.db
    default_author = Author.create(name="Test Author", bio="Integration test author")
    auth_repo.save_author(default_author)

    cat_repo = Category.create(name="Testing")
    auth_repo.save_category(cat_repo)

    return TestClient(app)


def test_health_check(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "healthy"


def test_home_page_returns_200(client):
    resp = client.get("/")
    assert resp.status_code == 200


def test_post_detail_not_found(client):
    resp = client.get("/post/this-slug-does-not-exist")
    assert resp.status_code == 404


def test_api_list_posts_empty(client):
    resp = client.get("/api/posts")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


def test_api_get_post_not_found(client):
    resp = client.get("/api/posts/nonexistent-slug")
    assert resp.status_code == 404


def test_api_categories(client):
    resp = client.get("/api/categories")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    assert any(c["name"] == "Testing" for c in data)


def test_api_authors(client):
    resp = client.get("/api/authors")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    assert any(a["name"] == "Test Author" for a in data)


def test_search_returns_list(client):
    resp = client.get("/api/search?q=nonexistenttermzzz")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


# ──────────────── Admin auth guards ─────────────────────────────────

VALID_TOKEN = "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9.invalid"  # will be rejected


def test_admin_dashboard_requires_auth(client):
    resp = client.get("/admin")
    assert resp.status_code == 401


def test_admin_create_post_requires_auth(client):
    resp = client.post(
        "/admin/posts",
        data={
            "title": "Test",
            "content": "Body",
            "author_name": "Author",
            "csrf_token": "fake",
        },
    )
    assert resp.status_code == 401


def test_admin_delete_post_requires_auth(client):
    import uuid
    fake_id = str(uuid.uuid4())
    resp = client.post(
        f"/admin/posts/{fake_id}/delete",
        data={"csrf_token": "fake"},
    )
    assert resp.status_code == 401


def test_admin_api_requires_auth(client):
    resp = client.get("/api/admin/posts")
    assert resp.status_code == 401
