"""Domain entities for WriterFlow blog platform."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Optional


@dataclass(frozen=False)
class Author:
    """Author entity representing a content creator."""

    id: str
    name: str
    slug: str
    bio: str
    avatar: Optional[str] = None
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    @classmethod
    def create(cls, name: str, bio: str, slug: Optional[str] = None) -> "Author":
        import uuid

        return cls(
            id=str(uuid.uuid4()),
            name=name.strip(),
            slug=(slug or generate_slug(name)).strip("-"),
            bio=bio.strip(),
        )


@dataclass(frozen=False)
class Category:
    """Category entity for organizing posts."""

    id: str
    name: str
    slug: str
    post_count: int = 0

    @classmethod
    def create(cls, name: str, slug: Optional[str] = None) -> "Category":
        import uuid

        return cls(
            id=str(uuid.uuid4()),
            name=name.strip(),
            slug=(slug or generate_slug(name)).strip("-"),
        )


@dataclass(frozen=False)
class Post:
    """Post entity representing a blog article."""

    id: str
    title: str
    slug: str
    content: str
    excerpt: str
    author_id: str
    author_name: str
    author_slug: str
    category_id: Optional[str] = None
    category_name: Optional[str] = None
    status: str = "published"
    featured_image: Optional[str] = None
    read_time: int = 0
    view_count: int = 0
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    published_at: Optional[str] = None
    tags: list[str] = field(default_factory=list)

    @property
    def is_published(self) -> bool:
        return self.status == "published"


def generate_slug(text: str) -> str:
    """Generate URL-safe slug from arbitrary text."""
    slug = re.sub(r"[^\w\s-]", "", text.lower())
    slug = re.sub(r"[-\s]+", "-", slug).strip("-")
    return slug or "untitled"


def calculate_read_time(content: str) -> int:
    """Estimate reading time in minutes (200 wpm standard)."""
    word_count = len(content.split())
    return max(1, word_count // 200)
