"""Category business logic service."""

from __future__ import annotations

from app.models.entities import Category
from app.services.base import DatabaseManager


class CategoryService:
    """Centralized category operations."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def get_by_slug(self, slug: str) -> Category | None:
        return self.db.get_category(slug.strip("/"))

    def list_all(self) -> list[Category]:
        return self.db.get_all_categories()
