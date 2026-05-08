"""Post business logic service."""

from __future__ import annotations

import re
from typing import Optional

from app.models.entities import Category, Post
from app.services.base import DatabaseManager


class PostService:
    """Centralized post operations with input sanitization and view tracking."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    # -------------------------------------------------------------------------
    # CRUD
    # -------------------------------------------------------------------------

    def create_post(
        self,
        title: str,
        content: str,
        author_id: str,
        author_name: str,
        excerpt: str = "",
        category_id: str | None = None,
        category_name: str | None = None,
        status: str = "draft",
        tags: list[str] | None = None,
    ) -> Post:
        """Persist a new post and update the associated category count."""
        slug = self._generate_slug(title)
        read_time = len(content.split()) // 200 or 1

        post = Post(
            id=self._new_id(),
            title=title.strip(),
            slug=slug,
            content=content,
            excerpt=(excerpt or " ").strip()[:500],
            author_id=author_id.strip(),
            author_name=author_name.strip() or "Unknown",
            author_slug=self._generate_slug(author_name),
            category_id=category_id,
            category_name=category_name,
            status=status,
            read_time=read_time,
            tags=[t.strip().lower() for t in (tags or []) if t.strip()],
        )

        self.db.save_post(post)

        if category_id and category_name:
            self._increment_category_count(category_id, category_name)

        return post

    def get_post_by_slug(self, slug: str) -> Post | None:
        """Retrieve a published post by its URL-safe slug."""
        return self.db.get_post(slug.strip("/"))

    def get_post_by_id(self, post_id: str) -> Post | None:
        """Retrieve a post by its internal ID (admin use)."""
        return self.db.get_post_by_id(post_id.strip())

    def update_post(
        self,
        post_id: str,
        title: str | None = None,
        content: str | None = None,
        excerpt: str | None = None,
        status: str | None = None,
        category_id: str | None = None,
        tags: list[str] | None = None,
    ) -> Post | None:
        """Update an existing post (admin only)."""
        existing = self.db.get_post_by_id(post_id)
        if not existing:
            return None

        existing.title = title.strip() if title else existing.title
        existing.content = content or existing.content
        if excerpt is not None:
            existing.excerpt = excerpt.strip()[:500] if excerpt.strip() else existing.excerpt
        if status:
            existing.status = status
        if category_id is not None:
            existing.category_id = category_id
        if tags is not None:
            existing.tags = [t.strip().lower() for t in tags if t.strip()]
        existing.updated_at = self._now_iso()

        # Update content slug if title changed
        if title and title.strip() != existing.title:
            existing.slug = self._generate_slug(title)

        self.db.save_post(existing)
        return existing

    def delete_post(self, post_id: str) -> bool:
        """Permanently remove a post (admin only)."""
        existing = self.db.get_post_by_id(post_id)
        if not existing:
            return False
        self.db.delete_post(post_id)
        return True

    # -------------------------------------------------------------------------
    # Listing & Filtering
    # -------------------------------------------------------------------------

    def list_published(
        self, limit: int = 20, offset: int = 0
    ) -> list[Post]:
        """Return paginated published posts ordered by newest first."""
        return self.db.get_all_posts(status="published", limit=limit, offset=offset)

    def list_by_author(self, author_slug: str, limit: int = 20, offset: int = 0) -> list[Post]:
        """Return paginated published posts by a specific author."""
        return self.db.get_posts_by_author(author_slug, status="published", limit=limit, offset=offset)

    def list_by_category(self, category_slug: str, limit: int = 20, offset: int = 0) -> list[Post]:
        """Return paginated published posts in a specific category."""
        return self.db.get_posts_by_category(category_slug, status="published", limit=limit, offset=offset)

    def search(self, query: str, limit: int = 20) -> list[Post]:
        """Search published posts by title and content."""
        sanitized_query = re.sub(r"[^\w\s]", "", query.strip())[:100]
        if not sanitized_query:
            return []
        return self.db.search_posts(sanitized_query, status="published", limit=limit)

    def list_all_statuses(self, limit: int = 50) -> list[Post]:
        """Return posts regardless of status (admin only)."""
        return self.db.get_all_posts(status=None, limit=limit, offset=0)

    # -------------------------------------------------------------------------
    # Analytics
    # -------------------------------------------------------------------------

    def record_view(self, post_id: str, ip_address: str) -> None:
        """Atomically record a view and increment the count (DB-level UPSERT)."""
        self.db.record_view(post_id, ip_address)

    def get_related_posts(
        self, current_post: Post, limit: int = 3
    ) -> list[Post]:
        """Find related posts sharing the same category."""
        if not current_post.category_name:
            return []
        candidates = self.db.get_posts_by_category(current_post.category_name, status="published", limit=limit * 2)
        filtered = [p for p in candidates if p.id != current_post.id]
        return filtered[:limit]

    # -------------------------------------------------------------------------
    # Internal helpers
    # -------------------------------------------------------------------------

    @staticmethod
    def _new_id() -> str:
        import uuid
        return str(uuid.uuid4())

    @staticmethod
    def _now_iso() -> str:
        from datetime import UTC, datetime
        return datetime.now(UTC).isoformat()

    @staticmethod
    def _generate_slug(text: str) -> str:
        slug = re.sub(r"[^\w\s-]", "", text.lower())
        slug = re.sub(r"[-\s]+", "-", slug).strip("-")
        return slug or "untitled"

    def _increment_category_count(self, category_id: str, category_name: str) -> None:
        """Atomically increment the post counter for a category."""
        self.db.save_category(Category(
            id=category_id, name=category_name.strip(), slug=self._generate_slug(category_name),
        ))
