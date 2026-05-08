"""Pydantic schemas for author-related validation."""

from pydantic import BaseModel, Field


class AuthorResponse(BaseModel):
    """Schema for author API responses."""

    id: str
    name: str
    slug: str
    bio: str
