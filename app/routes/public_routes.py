"""Public-facing routes: home, post detail, categories, authors, search."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse
from markdown import markdown as md_convert
from markupsafe import Markup

from app.core.html_renderer import render_page, to_js_literal
from app.schemas.posts import PostResponse
from app.services.author_service import AuthorService
from app.services.category_service import CategoryService
from app.services.post_service import PostService
from app.services.base import DatabaseManager

router = APIRouter()


def _get_db(request: Request) -> DatabaseManager:
    return request.app.state.db


def _get_post_service(db: DatabaseManager = Depends(_get_db)) -> PostService:
    return PostService(db)


def _get_author_service(db: DatabaseManager = Depends(_get_db)) -> AuthorService:
    return AuthorService(db)


def _get_category_service(db: DatabaseManager = Depends(_get_db)) -> CategoryService:
    return CategoryService(db)


# ─── Pages ──────────────────────────────────────────────────────────

@router.get("/", response_class=HTMLResponse)
async def index(
    request: Request,
    page: int = Query(1, ge=1),
    category: Optional[str] = Query(None),
    author: Optional[str] = Query(None),
    post_svc: PostService = Depends(_get_post_service),
    cat_svc: CategoryService = Depends(_get_category_service),
    auth_svc: AuthorService = Depends(_get_author_service),
) -> HTMLResponse:
    """Home page – paginated blog feed with optional filtering."""
    limit = 10
    offset = (page - 1) * limit

    if category:
        posts = post_svc.list_by_category(category, limit=limit, offset=offset)
    elif author:
        posts = post_svc.list_by_author(author, limit=limit, offset=offset)
    else:
        posts = post_svc.list_published(limit=limit, offset=offset)

    return HTMLResponse(
        content=render_page("home", {
            "posts": posts,
            "categories": cat_svc.list_all(),
            "authors": auth_svc.list_all(),
            "page": page,
            "category_filter": category,
            "author_filter": author,
            "site_title": "WriterFlow",
        })
    )


@router.get("/post/{slug}", response_class=HTMLResponse)
async def post_detail(
    request: Request,
    slug: str,
    x_forwarded_for: Optional[str] = Header(None),
    x_real_ip: Optional[str] = Header(None),
    post_svc: PostService = Depends(_get_post_service),
    cat_svc: CategoryService = Depends(_get_category_service),
    auth_svc: AuthorService = Depends(_get_author_service),
) -> HTMLResponse:
    """Post detail page with view tracking."""
    from app.core.real_ip import resolve_client_ip

    post = post_svc.get_post_by_slug(slug)
    if not post:
        return HTMLResponse("<h1>Post not found</h1>", status_code=404)

    # Record view (idempotent via DB-level INSERT OR IGNORE)
    client_ip = resolve_client_ip(x_forwarded_for, x_real_ip, request.client.host if request.client else None)
    post_svc.record_view(post.id, client_ip)

    content_html = Markup(md_convert(post.content))
    related = post_svc.get_related_posts(post, limit=3)

    return HTMLResponse(
        content=render_page("post_detail", {
            "post": post,
            "content_html": str(content_html),
            "related": related,
            "site_title": "WriterFlow",
        })
    )


@router.get("/category/{category_slug}", response_class=HTMLResponse)
async def category_page(
    request: Request,
    category_slug: str,
    page: int = Query(1, ge=1),
    post_svc: PostService = Depends(_get_post_service),
) -> HTMLResponse:
    """Category listing page."""
    limit = 10
    offset = (page - 1) * limit
    posts = post_svc.list_by_category(category_slug, limit=limit, offset=offset)

    cat_name = category_slug.replace("-", " ").title()

    return HTMLResponse(
        content=render_page("category_page", {
            "posts": posts,
            "category_name": cat_name,
            "site_title": "WriterFlow",
        })
    )


@router.get("/author/{author_slug}", response_class=HTMLResponse)
async def author_page(
    request: Request,
    author_slug: str,
    page: int = Query(1, ge=1),
    post_svc: PostService = Depends(_get_post_service),
    auth_svc: AuthorService = Depends(_get_author_service),
) -> HTMLResponse:
    """Author profile page."""
    limit = 10
    offset = (page - 1) * limit
    posts = post_svc.list_by_author(author_slug, limit=limit, offset=offset)
    author = auth_svc.get_by_slug(author_slug)

    return HTMLResponse(
        content=render_page("author_page", {
            "posts": posts,
            "author_name": author.name if author else author_slug.replace("-", " ").title(),
            "author_bio": author.bio if author else "",
            "site_title": "WriterFlow",
        })
    )


# ─── Public API ─────────────────────────────────────────────────────

@router.get("/api/posts")
async def api_list_posts(
    post_svc: PostService = Depends(_get_post_service),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> list[PostResponse]:
    """Public API – list published posts."""
    posts = post_svc.list_published(limit=limit, offset=offset)
    return [
        PostResponse(
            id=p.id, title=p.title, slug=p.slug, excerpt=p.excerpt,
            author_id=p.author_id, author_name=p.author_name, author_slug=p.author_slug,
            category_id=p.category_id, category_name=p.category_name, status=p.status,
            featured_image=p.featured_image, read_time=p.read_time,
            view_count=p.view_count, created_at=p.created_at, updated_at=p.updated_at,
            published_at=p.published_at, tags=p.tags or [],
        ) for p in posts
    ]


@router.get("/api/posts/{slug}")
async def api_get_post(
    slug: str,
    post_svc: PostService = Depends(_get_post_service),
) -> JSONResponse:
    """Public API – retrieve a single published post."""
    post = post_svc.get_post_by_slug(slug)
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


@router.get("/api/categories")
async def api_list_categories(
    cat_svc: CategoryService = Depends(_get_category_service),
) -> list[dict[str, object]]:
    """Public API – list all categories."""
    cats = cat_svc.list_all()
    return [{"id": c.id, "name": c.name, "slug": c.slug, "post_count": c.post_count} for c in cats]


@router.get("/api/authors")
async def api_list_authors(
    auth_svc: AuthorService = Depends(_get_author_service),
) -> list[dict[str, str]]:
    """Public API – list all authors."""
    authors = auth_svc.list_all()
    return [{"id": a.id, "name": a.name, "slug": a.slug, "bio": a.bio} for a in authors]


@router.get("/api/search")
async def api_search(
    query: str = Query(..., min_length=1, max_length=100),
    limit: int = Query(10, ge=1, le=50),
    post_svc: PostService = Depends(_get_post_service),
) -> list[dict[str, object]]:
    """Public API – search published posts."""
    posts = post_svc.search(query, limit=limit)
    return [p.__dict__ for p in posts]


@router.get("/health")
async def health_check() -> dict[str, str]:
    """Public endpoint – service health check."""
    return {"status": "healthy", "service": "writerflow"}
