"""Pydantic schemas for category-related validation."""

from pydantic import BaseModel, Field


class CategoryResponse(BaseModel):
    """Schema for category API responses."""

    id: str
    name: str
    slug: str
    post_count: int = 0
