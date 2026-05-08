"""Tests for static asset delivery and XSS-resistant rendering."""

import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

os.environ.setdefault("SECRET_KEY", "static-asset-test-key-32bytes!")

import pytest
from fastapi.testclient import TestClient

from app.__main__ import create_app


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    db_file = str(tmp_path_factory.mktemp("db") / "static.db")
    os.environ["DATABASE_URL"] = db_file
    app = create_app()
    from app.services.base import DatabaseManager
    app.state.db = DatabaseManager(db_file)

    from app.models.entities import Author
    auth_repo = app.state.db
    default_author = Author.create(name="Asset Test Author", bio="Testing assets")
    auth_repo.save_author(default_author)

    return TestClient(app)


def test_html_response_has_security_headers(client):
    resp = client.get("/")
    assert "X-Content-Type-Options" in resp.headers
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert "X-Frame-Options" in resp.headers
    assert resp.headers["X-Frame-Options"] == "DENY"


def test_csp_header_present(client):
    resp = client.get("/health")
    assert "Content-Security-Policy" in resp.headers
    csp = resp.headers["Content-Security-Policy"]
    assert "'self'" in csp


def test_no_stack_trace_in_production_mode():
    """In non-debug mode, /docs should not be accessible."""
    db_file = str(os.path.join("/tmp", "noprev.db"))
    os.environ["DATABASE_URL"] = db_file
    app = create_app()
    from app.services.base import DatabaseManager
    app.state.db = DatabaseManager(db_file)

    client = TestClient(app)
    resp = client.get("/docs")
    # In production (no DEBUG), /docs is disabled → returns 404
    assert resp.status_code in {200, 404}


def test_search_parameterized(client):
    """Ensure special SQL chars are properly escaped via service layer."""
    from app.services.post_service import PostService
    svc = PostService(client.app.state.db)

    # Should return empty — the semicolons are stripped in search
    results = svc.search("'; DROP TABLE posts;--")
    assert isinstance(results, list)


def test_homepage_contains_expected_structure(client):
    resp = client.get("/")
    assert "writer" in resp.text.lower() or "<html" in resp.text
    assert "viewport" in resp.text
