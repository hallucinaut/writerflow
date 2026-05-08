"""Public API route definitions (v1)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.schemas.posts import PostResponse
from app.schemas.authors import AuthorResponse
from app.schemas.categories import CategoryResponse
from app.services.post_service import PostService
from app.services.author_service import AuthorService
from app.services.category_service import CategoryService


router = APIRouter()


@router.get("/posts", response_model=list[PostResponse])
async def list_posts(
    request: Request,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> list[dict]:
    """List published posts."""
    post_svc = PostService(request.app.state.db)
    posts = post_svc.list_published(limit=limit, offset=offset)
    return [p.__dict__ for p in posts]


@router.get("/posts/{slug}", response_model=PostResponse)
async def get_post(
    slug: str,
    request: Request,
) -> JSONResponse | dict:
    """Retrieve a single post by slug."""
    db = request.app.state.db
    post = PostService(db).get_post_by_slug(slug)
    if not post:
        return JSONResponse({"error": "Post not found"}, status_code=404)
    return PostResponse(
        id=post.id, title=post.title, slug=post.slug, excerpt=post.excerpt,
        author_id=post.author_id, author_name=post.author_name, author_slug=post.author_slug,
        category_id=post.category_id, category_name=post.category_name, status=post.status,
        featured_image=post.featured_image, read_time=post.read_time,
        view_count=post.view_count, created_at=post.created_at, updated_at=post.updated_at,
        published_at=post.published_at, tags=post.tags or [],
    ).model_dump()


@router.get("/categories", response_model=list[CategoryResponse])
async def list_categories(request: Request) -> list[dict]:
    """List all categories."""
    cat_svc = CategoryService(request.app.state.db)
    return [c.__dict__ for c in cat_svc.list_all()]


@router.get("/authors", response_model=list[AuthorResponse])
async def list_authors(request: Request) -> list[dict]:
    """List all authors."""
    auth_svc = AuthorService(request.app.state.db)
    return [a.__dict__ for a in auth_svc.list_all()]


@router.get("/search")
async def search_posts(
    request: Request,
    query: str = Query(..., min_length=1, max_length=100),
    limit: int = Query(10, ge=1, le=50),
) -> list[dict]:
    """Search published posts."""
    post_svc = PostService(request.app.state.db)
    return [p.__dict__ for p in post_svc.search(query, limit=limit)]
