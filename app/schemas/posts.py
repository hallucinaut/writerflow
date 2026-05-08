"""Pydantic schemas for post-related request/response validation."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

MAX_TITLE_LENGTH = 200
MAX_EXCERPT_LENGTH = 500
MAX_CONTENT_LENGTH = 100_000
MIN_TITLE_LENGTH = 1


class PostCreateRequest(BaseModel):
    """Schema for creating a new post."""

    title: str = Field(..., min_length=MIN_TITLE_LENGTH, max_length=MAX_TITLE_LENGTH)
    content: str = Field(..., min_length=1, max_length=MAX_CONTENT_LENGTH)
    excerpt: str = Field("", max_length=MAX_EXCERPT_LENGTH)
    author_id: str = Field(..., min_length=1)
    author_name: str = Field("Unknown", min_length=1, max_length=100)
    category_id: str | None = None
    status: str = "draft"
    tags: list[str] = []

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < MIN_TITLE_LENGTH:
            raise ValueError("Title must not be empty after trimming")
        return cleaned

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, value: list[str]) -> list[str]:
        sanitized: list[str] = []
        for tag in value:
            trimmed = tag.strip().lower()
            cleaned = "".join(c for c in trimmed if c.isalnum() or c in {"-", "_"})
            if len(cleaned) > 30 and cleaned:
                sanitized.append(cleaned[:30])
            elif cleaned:
                sanitized.append(cleaned)
        return sanitized

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        if value not in {"draft", "published"}:
            raise ValueError("Status must be 'draft' or 'published'")
        return value


class PostUpdateRequest(BaseModel):
    """Schema for updating an existing post."""

    title: str | None = Field(None, min_length=MIN_TITLE_LENGTH, max_length=MAX_TITLE_LENGTH)
    content: str | None = Field(None, min_length=1, max_length=MAX_CONTENT_LENGTH)
    excerpt: str | None = Field(None, max_length=MAX_EXCERPT_LENGTH)
    status: str | None = None
    category_id: str | None = None
    tags: list[str] | None = None

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str | None) -> str | None:
        if value is not None and value not in {"draft", "published"}:
            raise ValueError("Status must be 'draft' or 'published'")
        return value

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        sanitized: list[str] = []
        for tag in value:
            trimmed = tag.strip().lower()
            cleaned = "".join(c for c in trimmed if c.isalnum() or c in {"-", "_"})
            if len(cleaned) > 30 and cleaned:
                sanitized.append(cleaned[:30])
            elif cleaned:
                sanitized.append(cleaned)
        return sanitized


class PostResponse(BaseModel):
    """Schema for post API responses."""

    id: str
    title: str
    slug: str
    excerpt: str
    author_id: str
    author_name: str
    author_slug: str
    category_id: str | None = None
    category_name: str | None = None
    status: str
    featured_image: str | None = None
    read_time: int
    view_count: int
    created_at: str
    updated_at: str
    published_at: str | None = None
    tags: list[str]
