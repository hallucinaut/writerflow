"""Unit tests for PostService — CRUD, listing, view tracking."""

import sys
import os
import uuid

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
os.environ.setdefault("SECRET_KEY", "test-secret-key-32bytes-required!")

import pytest

from app.models.entities import Author, Category, Post
from app.services.base import DatabaseManager
from app.services.post_service import PostService


# ─────────────────────── Fixtures ──────────────────────────────────

@pytest.fixture(scope="function")
def tmp_db(tmp_path):
    """Provide a per-test SQLite file."""
    db_file = tmp_path / "test.db"
    return DatabaseManager(str(db_file))


@pytest.fixture
def post_svc(tmp_db: DatabaseManager) -> PostService:
    return PostService(tmp_db)


@pytest.fixture
def sample_author():
    return Author.create(name="Jane Doe", bio="A test author")


@pytest.fixture
def sample_category():
    return Category.create(name="Technology")


@pytest.fixture
def published_post(sample_author, sample_category):
    from datetime import UTC, datetime
    return Post(
        id=str(uuid.uuid4()),
        title="Test Article",
        slug="test-article",
        content="# Hello World\n\nThis is the body.",
        excerpt="A brief summary of the article.",
        author_id=sample_author.id,
        author_name=sample_author.name,
        author_slug=sample_author.slug,
        category_id=sample_category.id,
        category_name=sample_category.name,
        status="published",
        read_time=1,
        created_at=datetime.now(UTC).isoformat(),
        updated_at=datetime.now(UTC).isoformat(),
    )


# ──────────────── Create / Read / Update / Delete ──────────────────

def test_create_and_retrieve_post(post_svc: PostService, sample_author):
    post = post_svc.create_post(
        title="Creating a Test Post",
        content="Content body here.",
        author_id=sample_author.id,
        author_name=sample_author.name,
    )
    assert post.title == "Creating a Test Post"
    assert post.slug == "creating-a-test-post"

    retrieved = post_svc.get_post_by_slug(post.slug)
    assert retrieved is not None
    assert retrieved.id == post.id


def test_create_defaults_to_draft(post_svc: PostService, sample_author):
    post = post_svc.create_post(
        title="Draft Only",
        content="Draft content.",
        author_id=sample_author.id,
        author_name=sample_author.name,
    )
    assert post.status == "draft"


def test_update_post(post_svc: PostService, sample_author):
    post = post_svc.create_post(
        title="Old Title",
        content="Original content.",
        author_id=sample_author.id,
        author_name=sample_author.name,
    )
    updated = post_svc.update_post(post.id, title="New Title")
    assert updated is not None
    assert updated.title == "New Title"


def test_update_nonexistent_returns_none(post_svc: PostService):
    result = post_svc.update_post(str(uuid.uuid4()), title="Ghost")
    assert result is None


def test_delete_post(post_svc: PostService, sample_author):
    post = post_svc.create_post(
        title="To Delete", content="Delete me.", author_id=sample_author.id,
        author_name=sample_author.name,
    )
    assert post_svc.delete_post(post.id) is True
    assert post_svc.get_post_by_slug("to-delete") is None


def test_delete_nonexistent_returns_false(post_svc: PostService):
    assert post_svc.delete_post(str(uuid.uuid4())) is False


# ──────────────── Listing & Filtering ──────────────────────────────

def test_list_published_includes_only_published(post_svc: PostService, sample_author):
    for i in range(3):
        post_svc.create_post(
            title=f"Pub {i}", content="content", author_id=sample_author.id,
            author_name=sample_author.name, status="published",
        )
        post_svc.create_post(
            title=f"Draft {i}", content="content", author_id=sample_author.id,
            author_name=sample_author.name, status="draft",
        )
    published = post_svc.list_published(limit=20)
    assert all(p.status == "published" for p in published)
    assert len(published) == 3


def test_list_by_author(post_svc: PostService, sample_author):
    other_author = Author.create(name="Other Person", bio="Another")
    post_svc.create_post(
        title=f"A {sample_author.name} Post", content="x", author_id=sample_author.id,
        author_name=sample_author.name, status="published",
    )
    post_svc.create_post(
        title=f"B {other_author.name} Post", content="y", author_id=other_author.id,
        author_name=other_author.name, status="published",
    )
    by_author = post_svc.list_by_author(sample_author.slug)
    assert all(p.author_slug == sample_author.slug for p in by_author)


def test_list_by_category(post_svc: PostService, sample_author, sample_category):
    cat2 = Category.create(name="Science")
    post_svc.create_post(
        title="Tech Post", content="x", author_id=sample_author.id,
        author_name=sample_author.name, category_id=sample_category.id,
        category_name=sample_category.name, status="published",
    )
    post_svc.create_post(
        title="Science Post", content="y", author_id=sample_author.id,
        author_name=sample_author.name, category_id=cat2.id,
        category_name=cat2.name, status="published",
    )
    tech_posts = post_svc.list_by_category(sample_category.name)
    assert len(tech_posts) == 1
    assert tech_posts[0].title == "Tech Post"


def test_search_post(post_svc: PostService, sample_author):
    post_svc.create_post(
        title="Finding Something", content="Here is the keyword.",
        author_id=sample_author.id, author_name=sample_author.name, status="published",
    )
    results = post_svc.search("Something")
    assert any(r.title == "Finding Something" for r in results)


def test_search_empty_query(post_svc: PostService):
    results = post_svc.search("")
    assert results == []


def test_pagination_limit(post_svc: PostService, sample_author):
    for i in range(5):
        post_svc.create_post(
            title=f"Item {i}", content="x", author_id=sample_author.id,
            author_name=sample_author.name, status="published",
        )
    page1 = post_svc.list_published(limit=2, offset=0)
    page2 = post_svc.list_published(limit=2, offset=2)
    assert len(page1) == 2
    assert len(page2) == 2
    # Ensure no duplicate items across pages
    ids_p1 = {p.id for p in page1}
    ids_p2 = {p.id for p in page2}
    assert not ids_p1 & ids_p2


def test_read_time_calculation(post_svc: PostService, sample_author):
    long_content = " ".join(["word"] * 500)
    post = post_svc.create_post(
        title="Long Read", content=long_content, author_id=sample_author.id,
        author_name=sample_author.name, status="published",
    )
    assert post.read_time >= 2


def test_title_trimming(post_svc: PostService, sample_author):
    post = post_svc.create_post(
        title="   Trimmed   ", content="content", author_id=sample_author.id,
        author_name=sample_author.name, status="published",
    )
    assert "  " not in post.title


# ──────────────── Analytics ────────────────────────────────────────

def test_record_view(post_svc: PostService, sample_author):
    post = post_svc.create_post(
        title="Viewed", content="x", author_id=sample_author.id,
        author_name=sample_author.name, status="published",
    )
    post_svc.record_view(post.id, "192.0.2.1")
    post_svc.record_view(post.id, "192.0.2.1")  # duplicate — should be idempotent
    retrieved = post_svc.get_post_by_slug("viewed")
    assert retrieved is not None


def test_get_related_posts_same_category(post_svc: PostService, sample_author, sample_category):
    posts = []
    for i in range(4):
        p = post_svc.create_post(
            title=f"Related {i}", content="x", author_id=sample_author.id,
            author_name=sample_author.name, category_id=sample_category.id,
            category_name=sample_category.name, status="published",
        )
        posts.append(p)

    # Get related to first post (shares category with the other 3)
    related = post_svc.get_related_posts(posts[0], limit=3)
    assert len(related) == 3


# ──────────────── Tag Handling ─────────────────────────────────────

def test_tags_sanitized(post_svc: PostService, sample_author):
    post = post_svc.create_post(
        title="Tags Test", content="x", author_id=sample_author.id,
        author_name=sample_author.name, status="published", tags=["  python ", "JS!", "..."],
    )
    assert "python" in post.tags
    # Excessive chars clipped to 30
    long_tag = "a" * 50
    post2 = post_svc.create_post(
        title="Long Tag", content="x", author_id=sample_author.id,
        author_name=sample_author.name, status="published", tags=[long_tag],
    )
    assert len(post2.tags[0]) == 30
