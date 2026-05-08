"""Author business logic service."""

from __future__ import annotations

from typing import Optional

from app.models.entities import Author
from app.services.base import DatabaseManager


class AuthorService:
    """Centralized author operations."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def get_by_slug(self, slug: str) -> Author | None:
        return self.db.get_author(slug.strip("/"))

    def get_by_id(self, author_id: str) -> Author | None:
        return self.db.get_author_by_id(author_id.strip())

    def list_all(self) -> list[Author]:
        return self.db.get_all_authors()
