"""Shared pytest fixtures and configuration."""

import os
import sys
import uuid

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
os.environ.setdefault("SECRET_KEY", "shared-test-secret-key-32bytes!")


@pytest.fixture()
def tmp_db_path(tmp_path):
    """Provide a unique SQLite file path per test."""
    return str(tmp_path / "test.db")


@pytest.fixture()
def test_author():
    """Standard test author for reuse across tests."""
    from app.models.entities import Author
    return Author.create(name="Jane Doe", bio="Test author bio")


@pytest.fixture()
def test_category():
    """Standard test category for reuse across tests."""
    from app.models.entities import Category
    return Category.create(name="Technology")


@pytest.fixture()
def fresh_db(tmp_db_path):
    """Create a fresh database manager with an empty in-memory DB."""
    from app.services.base import DatabaseManager
    return DatabaseManager(tmp_db_path)
