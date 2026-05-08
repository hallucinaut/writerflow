"""Admin routes with authentication, CSRF protection, and authorization."""

from __future__ import annotations

import json as _json_module
from typing import Optional

from fastapi import APIRouter, Depends, Form, Header, Request, Query
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError

from app.core.html_renderer import render_page
from app.core.security import decode_token, generate_csrf_token, validate_csrf_token
from app.schemas.posts import PostCreateRequest, PostUpdateRequest
from app.services.post_service import PostService
from app.services.base import DatabaseManager

router = APIRouter()


def _get_db(request: Request) -> DatabaseManager:
    return request.app.state.db


def _get_post_svc(db: DatabaseManager = Depends(_get_db)) -> PostService:
    return PostService(db)


def _require_admin(credentials: Optional[str] = Header(None, alias="X-Admin-Token")) -> str:
    """Verify the admin bearer token. Raises HTTPException on failure."""
    if not credentials:
        from fastapi import HTTPException
        raise HTTPException(status_code=401, detail="Admin authentication required")

    try:
        payload = decode_token(credentials)
        return payload.get("sub", "") or payload.get("user_id", "")
    except Exception:
        from fastapi import HTTPException
        raise HTTPException(status_code=401, detail="Invalid admin token")


def _get_admin_user(admin_user: str = Depends(_require_admin)) -> str:
    return admin_user


@router.get("/admin")
async def admin_dashboard(
    request: Request,
    post_svc: PostService = Depends(_get_post_svc),
) -> HTMLResponse:
    """Admin dashboard – requires X-Admin-Token header."""
    _ = _require_admin(request.headers.get("X-Admin-Token"))

    all_posts = post_svc.list_all_statuses(limit=100)
    stats = post_svc.db.get_stats()

    csrf_token = generate_csrf_token()

    return HTMLResponse(
        content=render_page("admin", {
            "posts": all_posts,
            "stats": stats,
            "categories": [],
            "csrf_token": csrf_token,
            "default_author_id": "",
            "default_author_name": "Admin",
            "site_title": "WriterFlow Admin",
        })
    )


@router.post("/admin/posts")
async def create_post(
    request: Request,
    title: str = Form(...),
    content: str = Form(...),
    excerpt: str = Form(""),
    author_id: str = Form(""),
    author_name: str = Form("Unknown"),
    category_id: Optional[str] = Form(None),
    tags: str = Form(""),
    status: str = Form("draft"),
    csrf_token: str = Form(...),
    admin_user: str = Depends(_require_admin),
    post_svc: PostService = Depends(_get_post_svc),
) -> RedirectResponse:
    """Create a new post. Requires valid CSRF token and admin auth."""

    # Validate CSRF
    stored_csrf = request.cookies.get("csrf_token") or ""
    if not validate_csrf_token(csrf_token, stored_csrf):
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="CSRF validation failed")

    # Validate via Pydantic schema
    try:
        validated = PostCreateRequest(
            title=title,
            content=content,
            excerpt=excerpt or "",
            author_id=author_id or "system",
            author_name=author_name or "Unknown",
            category_id=category_id,
            status=status,
            tags=[t.strip() for t in (tags or "").split(",") if t.strip()],
        )
    except ValidationError as e:
        from fastapi import HTTPException
        raise HTTPException(status_code=422, detail=str(e))

    post_svc.create_post(
        title=validated.title,
        content=validated.content,
        excerpt=validated.excerpt,
        author_id=validated.author_id,
        author_name=validated.author_name,
        category_id=validated.category_id,
        status=validated.status,
        tags=validated.tags,
    )

    return RedirectResponse(url="/admin", status_code=303)


@router.post("/admin/posts/{post_id}/delete")
async def delete_post(
    post_id: str,
    request: Request,
    csrf_token: str = Form(...),
    admin_user: str = Depends(_require_admin),
    post_svc: PostService = Depends(_get_post_svc),
) -> RedirectResponse:
    """Delete a post. Requires valid CSRF token and admin auth."""

    stored_csrf = request.cookies.get("csrf_token") or ""
    if not validate_csrf_token(csrf_token, stored_csrf):
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="CSRF validation failed")

    success = post_svc.delete_post(post_id)
    if not success:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Post not found")

    return RedirectResponse(url="/admin", status_code=303)


@router.post("/admin/posts/{post_id}/update")
async def update_post(
    post_id: str,
    request: Request,
    title: Optional[str] = Form(None),
    content: Optional[str] = Form(None),
    excerpt: Optional[str] = Form(None),
    status: Optional[str] = Form(None),
    category_id: Optional[str] = Form(None),
    tags: str = Form(""),
    csrf_token: str = Form(...),
    admin_user: str = Depends(_require_admin),
    post_svc: PostService = Depends(_get_post_svc),
) -> RedirectResponse:
    """Update an existing post. Requires valid CSRF token and admin auth."""

    stored_csrf = request.cookies.get("csrf_token") or ""
    if not validate_csrf_token(csrf_token, stored_csrf):
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="CSRF validation failed")

    tag_list = [t.strip() for t in (tags or "").split(",") if t.strip()]

    existing = post_svc.db.get_post_by_id(post_id)
    if not existing:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Post not found")

    result = post_svc.update_post(
        post_id=post_id,
        title=title or existing.title,
        content=content or existing.content,
        excerpt=excerpt,
        status=status or existing.status,
        category_id=category_id,
        tags=tag_list if tag_list else None,
    )

    return RedirectResponse(url="/admin", status_code=303)


@router.get("/api/admin/posts")
async def api_admin_list_posts(
    post_svc: PostService = Depends(_get_post_svc),
    admin_user: str = Depends(_require_admin),
    limit: int = Query(50, ge=1, le=200),
) -> list[dict]:
    """Admin API – list all posts including drafts."""
    _ = admin_user
    posts = post_svc.list_all_statuses(limit=limit)
    return [p.__dict__ for p in posts]


@router.delete("/api/admin/posts/{post_id}")
async def api_admin_delete_post(
    post_id: str,
    post_svc: PostService = Depends(_get_post_svc),
    admin_user: str = Depends(_require_admin),
) -> dict[str, str]:
    """Admin API – delete a post by ID."""
    _ = admin_user
    success = post_svc.delete_post(post_id)
    if not success:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Post not found")
    return {"status": "deleted", "id": post_id}
