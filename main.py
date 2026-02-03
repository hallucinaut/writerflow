"""
WriterFlow - Article Reader & Blog Platform

A clean article reading platform with:
- Markdown blog posts
- Pagination
- Author support
- Categories
- Read time estimation
- Clean, minimalist UI
"""

from __future__ import annotations
import os
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, field
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, HTTPException, Query, Form, UploadFile, File, Depends, Header
from fastapi.responses import HTMLResponse, FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field, field_validator
from dotenv import load_dotenv
import markdown
import bleach
import aiofiles
import asyncio

# Load environment
load_dotenv()

# ============================================================================
# Configuration
# ============================================================================

class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key")
    BASE_URL = os.getenv("BASE_URL", "http://localhost:8000")
    DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./writerflow.db")
    MEDIA_DIR = Path("media")
    MEDIA_DIR.mkdir(exist_ok=True)
    STATIC_DIR = Path("static")
    STATIC_DIR.mkdir(exist_ok=True)

# ============================================================================
# Data Models
# ============================================================================

@dataclass
class Author:
    """Author model"""
    id: str
    name: str
    slug: str
    bio: str
    avatar: Optional[str] = None
    created_at: str

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Author':
        return cls(**data)

@dataclass
class Category:
    """Category model"""
    id: str
    name: str
    slug: str
    post_count: int

@dataclass
class Post:
    """Post model"""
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
    status: str = "published"  # draft, published
    featured_image: Optional[str] = None
    read_time: int  # minutes
    view_count: int = 0
    created_at: str
    updated_at: str
    published_at: Optional[str] = None
    tags: List[str] = field(default_factory=list)

    @property
    def url(self) -> str:
        return f"{Config.BASE_URL}/post/{self.slug}"

    @property
    def author_url(self) -> str:
        return f"{Config.BASE_URL}/author/{self.author_slug}"

    @property
    def is_published(self) -> bool:
        return self.status == "published"

    @property
    def can_edit(self) -> bool:
        return self.status != "published"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "slug": self.slug,
            "excerpt": self.excerpt,
            "author_id": self.author_id,
            "author_name": self.author_name,
            "author_slug": self.author_slug,
            "category_id": self.category_id,
            "category_name": self.category_name,
            "status": self.status,
            "featured_image": self.featured_image,
            "read_time": self.read_time,
            "view_count": self.view_count,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "published_at": self.published_at,
            "tags": self.tags
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Post':
        return cls(**data)

class CreatePostForm(BaseModel):
    """Form model for creating posts"""
    title: str
    content: str
    excerpt: str
    author_id: str
    category_id: Optional[str] = None
    tags: str = ""

class UpdatePostForm(BaseModel):
    """Form model for updating posts"""
    title: str
    content: str
    excerpt: str
    status: str
    category_id: Optional[str] = None
    tags: str = ""

# ============================================================================
# Database Manager
# ============================================================================

class WriterFlowDatabase:
    """SQLite database for WriterFlow"""

    def __init__(self, db_path: str):
        self.db_path = Path(db_path)
        self._init_db()

    def _init_db(self):
        """Initialize database schema"""
        with self._get_connection() as conn:
            # Authors table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS authors (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    slug TEXT UNIQUE NOT NULL,
                    bio TEXT,
                    avatar TEXT,
                    created_at TEXT NOT NULL
                )
            """)
            # Categories table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS categories (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    slug TEXT UNIQUE NOT NULL,
                    post_count INTEGER DEFAULT 0
                )
            """)
            # Posts table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS posts (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    slug TEXT UNIQUE NOT NULL,
                    content TEXT NOT NULL,
                    excerpt TEXT,
                    author_id TEXT NOT NULL,
                    author_name TEXT NOT NULL,
                    author_slug TEXT NOT NULL,
                    category_id TEXT,
                    category_name TEXT,
                    status TEXT DEFAULT 'published',
                    featured_image TEXT,
                    read_time INTEGER DEFAULT 0,
                    view_count INTEGER DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    published_at TEXT,
                    tags TEXT
                )
            """)
            # Views table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS post_views (
                    post_id TEXT,
                    ip_address TEXT,
                    viewed_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (post_id, ip_address)
                )
            """)
            # Search index
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_posts_slug ON posts(slug)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_posts_status ON posts(status)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_posts_author ON posts(author_id)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_posts_category ON posts(category_id)
            """)

    @contextmanager
    def _get_connection(self):
        """Context manager for database connections"""
        import sqlite3
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def save_author(self, author: Author):
        """Save author"""
        with self._get_connection() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO authors
                (id, name, slug, bio, avatar, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                author.id, author.name, author.slug, author.bio, author.avatar, author.created_at
            ))

    def get_author(self, author_slug: str) -> Optional[Author]:
        """Get author by slug"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM authors WHERE slug = ?", (author_slug,))
            row = cursor.fetchone()
            if not row:
                return None
            return Author.from_dict(dict(row))

    def get_author_by_id(self, author_id: str) -> Optional[Author]:
        """Get author by ID"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM authors WHERE id = ?", (author_id,))
            row = cursor.fetchone()
            if not row:
                return None
            return Author.from_dict(dict(row))

    def get_all_authors(self) -> List[Author]:
        """Get all authors"""
        authors = []
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM authors ORDER BY created_at DESC")
            rows = cursor.fetchall()
            for row in rows:
                authors.append(Author.from_dict(dict(row)))
        return authors

    def save_category(self, category: Category):
        """Save category"""
        with self._get_connection() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO categories
                (id, name, slug, post_count)
                VALUES (?, ?, ?, ?)
            """, (category.id, category.name, category.slug, category.post_count))

    def get_category(self, category_slug: str) -> Optional[Category]:
        """Get category by slug"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM categories WHERE slug = ?", (category_slug,))
            row = cursor.fetchone()
            if not row:
                return None
            return Category(id=row["id"], name=row["name"], slug=row["slug"], post_count=row["post_count"])

    def get_all_categories(self) -> List[Category]:
        """Get all categories"""
        categories = []
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM categories ORDER BY name")
            rows = cursor.fetchall()
            for row in rows:
                categories.append(Category(id=row["id"], name=row["name"], slug=row["slug"], post_count=row["post_count"]))
        return categories

    def save_post(self, post: Post):
        """Save post"""
        with self._get_connection() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO posts
                (id, title, slug, content, excerpt, author_id, author_name, author_slug,
                 category_id, category_name, status, featured_image, read_time, view_count,
                 created_at, updated_at, published_at, tags)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                post.id, post.title, post.slug, post.content, post.excerpt, post.author_id,
                post.author_name, post.author_slug, post.category_id, post.category_name,
                post.status, post.featured_image, post.read_time, post.view_count,
                post.created_at, post.updated_at, post.published_at, ",".join(post.tags) if post.tags else None
            ))

    def get_post(self, slug: str) -> Optional[Post]:
        """Get post by slug"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM posts WHERE slug = ?", (slug,))
            row = cursor.fetchone()
            if not row:
                return None
            return Post.from_dict(dict(row))

    def get_post_by_id(self, post_id: str) -> Optional[Post]:
        """Get post by ID"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM posts WHERE id = ?", (post_id,))
            row = cursor.fetchone()
            if not row:
                return None
            return Post.from_dict(dict(row))

    def get_all_posts(self, status: str = "published", limit: int = 20, offset: int = 0) -> List[Post]:
        """Get all posts"""
        posts = []
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM posts
                WHERE status = ?
                ORDER BY created_at DESC
                LIMIT ? OFFSET ?
            """, (status, limit, offset))
            rows = cursor.fetchall()
            for row in rows:
                tags = row["tags"].split(",") if row["tags"] else []
                posts.append(Post(
                    id=row["id"], title=row["title"], slug=row["slug"],
                    content=row["content"], excerpt=row["excerpt"],
                    author_id=row["author_id"], author_name=row["author_name"], author_slug=row["author_slug"],
                    category_id=row["category_id"], category_name=row["category_name"],
                    status=row["status"], featured_image=row["featured_image"],
                    read_time=row["read_time"], view_count=row["view_count"],
                    created_at=row["created_at"], updated_at=row["updated_at"],
                    published_at=row["published_at"], tags=tags
                ))
        return posts

    def get_posts_by_author(self, author_slug: str, status: str = "published", limit: int = 20, offset: int = 0) -> List[Post]:
        """Get posts by author"""
        posts = []
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM posts
                WHERE author_slug = ? AND status = ?
                ORDER BY created_at DESC
                LIMIT ? OFFSET ?
            """, (author_slug, status, limit, offset))
            rows = cursor.fetchall()
            for row in rows:
                tags = row["tags"].split(",") if row["tags"] else []
                posts.append(Post(
                    id=row["id"], title=row["title"], slug=row["slug"],
                    content=row["content"], excerpt=row["excerpt"],
                    author_id=row["author_id"], author_name=row["author_name"], author_slug=row["author_slug"],
                    category_id=row["category_id"], category_name=row["category_name"],
                    status=row["status"], featured_image=row["featured_image"],
                    read_time=row["read_time"], view_count=row["view_count"],
                    created_at=row["created_at"], updated_at=row["updated_at"],
                    published_at=row["published_at"], tags=tags
                ))
        return posts

    def get_posts_by_category(self, category_slug: str, status: str = "published", limit: int = 20, offset: int = 0) -> List[Post]:
        """Get posts by category"""
        posts = []
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM posts
                WHERE category_slug = ? AND status = ?
                ORDER BY created_at DESC
                LIMIT ? OFFSET ?
            """, (category_slug, status, limit, offset))
            rows = cursor.fetchall()
            for row in rows:
                tags = row["tags"].split(",") if row["tags"] else []
                posts.append(Post(
                    id=row["id"], title=row["title"], slug=row["slug"],
                    content=row["content"], excerpt=row["excerpt"],
                    author_id=row["author_id"], author_name=row["author_name"], author_slug=row["author_slug"],
                    category_id=row["category_id"], category_name=row["category_name"],
                    status=row["status"], featured_image=row["featured_image"],
                    read_time=row["read_time"], view_count=row["view_count"],
                    created_at=row["created_at"], updated_at=row["updated_at"],
                    published_at=row["published_at"], tags=tags
                ))
        return posts

    def search_posts(self, query: str, status: str = "published", limit: int = 20) -> List[Post]:
        """Search posts"""
        posts = []
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM posts
                WHERE status = ? AND (title LIKE ? OR content LIKE ?)
                ORDER BY created_at DESC
                LIMIT ?
            """, (status, f"%{query}%", f"%{query}%", limit))
            rows = cursor.fetchall()
            for row in rows:
                tags = row["tags"].split(",") if row["tags"] else []
                posts.append(Post(
                    id=row["id"], title=row["title"], slug=row["slug"],
                    content=row["content"], excerpt=row["excerpt"],
                    author_id=row["author_id"], author_name=row["author_name"], author_slug=row["author_slug"],
                    category_id=row["category_id"], category_name=row["category_name"],
                    status=row["status"], featured_image=row["featured_image"],
                    read_time=row["read_time"], view_count=row["view_count"],
                    created_at=row["created_at"], updated_at=row["updated_at"],
                    published_at=row["published_at"], tags=tags
                ))
        return posts

    def update_post_view_count(self, post_id: str, ip_address: str):
        """Update view count"""
        with self._get_connection() as conn:
            conn.execute("""
                UPDATE posts SET view_count = view_count + 1
                WHERE id = ?
            """, (post_id,))

    def record_view(self, post_id: str, ip_address: str):
        """Record a view"""
        with self._get_connection() as conn:
            conn.execute("""
                INSERT OR IGNORE INTO post_views (post_id, ip_address)
                VALUES (?, ?)
            """, (post_id, ip_address))

    def get_post_count(self, status: str = "published") -> int:
        """Get post count"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM posts WHERE status = ?", (status,))
            return cursor.fetchone()[0]

    def get_category_post_count(self, category_slug: str) -> int:
        """Get post count by category"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT COUNT(*) FROM posts
                WHERE category_slug = ? AND status = 'published'
            """, (category_slug,))
            return cursor.fetchone()[0]

    def get_author_post_count(self, author_slug: str) -> int:
        """Get post count by author"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT COUNT(*) FROM posts
                WHERE author_slug = ? AND status = 'published'
            """, (author_slug,))
            return cursor.fetchone()[0]

    def delete_post(self, post_id: str):
        """Delete post"""
        with self._get_connection() as conn:
            conn.execute("DELETE FROM posts WHERE id = ?", (post_id,))

    def get_stats(self) -> Dict[str, int]:
        """Get statistics"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM authors")
            authors = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM posts WHERE status = 'published'")
            published = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM posts WHERE status = 'draft'")
            drafts = cursor.fetchone()[0]
            return {"authors": authors, "published": published, "drafts": drafts}

# ============================================================================
# Helper Functions
# ============================================================================

def generate_slug(text: str) -> str:
    """Generate slug from text"""
    slug = re.sub(r"[^\w\s-]", "", text.lower())
    slug = re.sub(r"[-\s]+", "-", slug).strip("-")
    return slug

def calculate_read_time(content: str) -> int:
    """Calculate read time in minutes"""
    words = content.split()
    return max(1, len(words) // 200)

def markdown_to_html(content: str) -> tuple[str, str]:
    """Convert markdown to HTML and get excerpt"""
    # Convert markdown to HTML
    html = markdown.markdown(content)

    # Extract excerpt (first 150 words)
    words = content.split()[:150]
    excerpt = " ".join(words) + "..." if len(words) < len(content.split()) else content

    return html, excerpt

def sanitize_html(html: str) -> str:
    """Sanitize HTML to prevent XSS"""
    # Remove potentially dangerous tags
    allowed_tags = [
        "p", "br", "strong", "em", "ul", "ol", "li", "a", "h1", "h2", "h3",
        "blockquote", "code", "pre", "hr", "div", "span", "ul", "ol", "li"
    ]
    return bleach.clean(html, tags=allowed_tags, strip=True)

# ============================================================================
# FastAPI App
# ============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan events"""
    db = WriterFlowDatabase(Config.DATABASE_URL.replace("sqlite:///", ""))
    app.state.db = db
    yield
    # Cleanup
    if hasattr(app.state, 'db'):
        del app.state.db

app = FastAPI(
    title="WriterFlow",
    description="A clean article reader and blog platform",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

security = HTTPBearer()

# ============================================================================
# Routes
# ============================================================================

@app.get("/", response_class=HTMLResponse)
async def index(request: Request, page: int = Query(1, ge=1), category: Optional[str] = Query(None), author: Optional[str] = Query(None)):
    """Home page - blog feed"""
    db = app.state.db
    limit = 10
    offset = (page - 1) * limit
    posts = []

    if category:
        posts = db.get_posts_by_category(category, status="published", limit=limit, offset=offset)
    elif author:
        posts = db.get_posts_by_author(author, status="published", limit=limit, offset=offset)
    else:
        posts = db.get_all_posts(status="published", limit=limit, offset=offset)

    # Get categories
    categories = db.get_all_categories()

    # Get authors
    authors = db.get_all_authors()

    return HTMLResponse(content=get_home_html(posts, categories, authors, page, category, author))

@app.get("/category/{category_slug}", response_class=HTMLResponse)
async def category_page(request: Request, category_slug: str, page: int = Query(1, ge=1)):
    """Category page"""
    db = app.state.db
    limit = 10
    offset = (page - 1) * limit
    posts = db.get_posts_by_category(category_slug, status="published", limit=limit, offset=offset)
    categories = db.get_all_categories()
    authors = db.get_all_authors()

    return HTMLResponse(content=get_category_html(posts, categories, authors, page, category_slug))

@app.get("/author/{author_slug}", response_class=HTMLResponse)
async def author_page(request: Request, author_slug: str, page: int = Query(1, ge=1)):
    """Author page"""
    db = app.state.db
    limit = 10
    offset = (page - 1) * limit
    posts = db.get_posts_by_author(author_slug, status="published", limit=limit, offset=offset)
    categories = db.get_all_categories()
    authors = db.get_all_authors()

    return HTMLResponse(content=get_author_html(posts, categories, authors, page, author_slug))

@app.get("/post/{slug}", response_class=HTMLResponse)
async def post_detail(request: Request, slug: str, x_forwarded_for: Optional[str] = Header(None)):
    """Post detail page"""
    db = app.state.db
    post = db.get_post(slug)

    if not post:
        raise HTTPException(status_code=404, detail="Post not found")

    # Record view
    ip = x_forwarded_for.split(",")[0] if x_forwarded_for else request.client.host
    db.record_view(post.id, ip)
    db.update_post_view_count(post.id, ip)

    # Get related posts
    related = db.get_posts_by_category(post.category_name or "", status="published", limit=5, offset=0)
    related = [p for p in related if p.id != post.id][:3]

    # Get categories and authors
    categories = db.get_all_categories()
    authors = db.get_all_authors()

    return HTMLResponse(content=get_post_html(post, related, categories, authors))

@app.get("/api/posts", response_model=List[Dict[str, Any]])
async def api_posts(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
    """API: Get posts"""
    db = app.state.db
    posts = db.get_all_posts(status="published", limit=limit, offset=offset)
    return [p.to_dict() for p in posts]

@app.get("/api/posts/{slug}", response_model=Dict[str, Any])
async def api_post(slug: str):
    """API: Get post by slug"""
    db = app.state.db
    post = db.get_post(slug)
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    return post.to_dict()

@app.get("/api/categories", response_model=List[Dict[str, Any]])
async def api_categories():
    """API: Get categories"""
    db = app.state.db
    categories = db.get_all_categories()
    return [{"id": c.id, "name": c.name, "slug": c.slug, "post_count": c.post_count} for c in categories]

@app.get("/api/authors", response_model=List[Dict[str, Any]])
async def api_authors():
    """API: Get authors"""
    db = app.state.db
    authors = db.get_all_authors()
    return [{"id": a.id, "name": a.name, "slug": a.slug, "bio": a.bio} for a in authors]

@app.get("/api/search", response_model=List[Dict[str, Any]])
async def api_search(query: str, limit: int = Query(10, ge=1, le=50)):
    """API: Search posts"""
    db = app.state.db
    posts = db.search_posts(query, status="published", limit=limit)
    return [p.to_dict() for p in posts]

@app.get("/health")
async def health_check():
    """Health check"""
    return {"status": "healthy", "service": "writerflow"}

# ============================================================================
# Admin Routes
# ============================================================================

@app.get("/admin", response_class=HTMLResponse)
async def admin(request: Request, credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Admin dashboard"""
    db = app.state.db
    posts = db.get_all_posts(limit=50)
    categories = db.get_all_categories()
    authors = db.get_all_authors()
    stats = db.get_stats()

    return HTMLResponse(content=get_admin_html(posts, categories, authors, stats))

@app.post("/admin/posts", response_class=HTMLResponse)
async def create_post(request: Request, credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Create post"""
    form = await request.form()
    db = app.state.db

    # Save new post
    post_id = str(uuid.uuid4())
    slug = generate_slug(form.get("title", "Untitled"))
    read_time = calculate_read_time(form.get("content", ""))

    post = Post(
        id=post_id,
        title=form.get("title", ""),
        slug=slug,
        content=form.get("content", ""),
        excerpt=form.get("excerpt", ""),
        author_id=form.get("author_id", ""),
        author_name=form.get("author_name", "Unknown"),
        author_slug=generate_slug(form.get("author_name", "Unknown")),
        category_id=form.get("category_id"),
        category_name=None,
        status=form.get("status", "draft"),
        read_time=read_time,
        view_count=0,
        created_at=datetime.now().isoformat(),
        updated_at=datetime.now().isoformat(),
        published_at=None,
        tags=form.get("tags", "").split(",") if form.get("tags") else []
    )

    # Update category post count
    if post.category_id:
        cat = db.get_category(post.category_id)
        if cat:
            db.update_category_post_count = cat.post_count + 1

    db.save_post(post)

    return RedirectResponse(url="/admin", status_code=303)

@app.post("/admin/posts/{post_id}/delete")
async def delete_post(post_id: str, credentials: HTTPAuthorizationCredentials = Depends(security), request: Request = None):
    """Delete post"""
    db = app.state.db
    db.delete_post(post_id)
    return RedirectResponse(url="/admin", status_code=303)

# ============================================================================
# HTML Templates
# ============================================================================

def get_home_html(posts, categories, authors, page, category_filter, author_filter):
    """Generate home page HTML"""
    return """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>WriterFlow - Articles</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #f9fafb; line-height: 1.6; color: #374151; }
        .header { background: white; border-bottom: 1px solid #e5e7eb; padding: 1.5rem 2rem; position: sticky; top: 0; z-index: 100; }
        .header-content { max-width: 1200px; margin: 0 auto; display: flex; justify-content: space-between; align-items: center; }
        .logo { font-size: 1.5rem; font-weight: 700; color: #111827; text-decoration: none; }
        .nav-links { display: flex; gap: 2rem; }
        .nav-links a { color: #6b7280; text-decoration: none; font-size: 0.95rem; }
        .nav-links a:hover { color: #111827; }
        .container { max-width: 1200px; margin: 2rem auto; padding: 0 2rem; }
        .section { margin-bottom: 3rem; }
        .section-title { font-size: 1.25rem; font-weight: 600; margin-bottom: 1rem; color: #111827; }
        .post-list { display: flex; flex-direction: column; gap: 2rem; }
        .post-card { background: white; padding: 1.5rem; border-radius: 8px; border: 1px solid #e5e7eb; transition: border-color 0.2s; }
        .post-card:hover { border-color: #d1d5db; }
        .post-meta { color: #6b7280; font-size: 0.875rem; margin-bottom: 0.5rem; }
        .post-title { font-size: 1.5rem; font-weight: 700; margin-bottom: 0.5rem; color: #111827; }
        .post-title a { text-decoration: none; color: inherit; }
        .post-title a:hover { color: #3b82f6; }
        .post-excerpt { color: #4b5563; font-size: 0.95rem; margin-bottom: 0.75rem; }
        .post-footer { display: flex; gap: 1rem; align-items: center; font-size: 0.875rem; color: #6b7280; }
        .tag { background: #e5e7eb; padding: 0.25rem 0.5rem; border-radius: 4px; }
        .pagination { display: flex; gap: 0.5rem; margin-top: 2rem; }
        .page-link { background: white; border: 1px solid #e5e7eb; padding: 0.5rem 1rem; border-radius: 6px; text-decoration: none; color: #374151; }
        .page-link:hover { background: #f3f4f6; }
        .page-link.active { background: #111827; color: white; border-color: #111827; }
        .sidebar { background: white; padding: 1.5rem; border-radius: 8px; border: 1px solid #e5e7eb; }
        .sidebar-section { margin-bottom: 2rem; }
        .sidebar-title { font-size: 0.875rem; font-weight: 600; color: #374151; margin-bottom: 0.75rem; text-transform: uppercase; letter-spacing: 0.05em; }
        .sidebar-list { list-style: none; }
        .sidebar-list li { margin-bottom: 0.5rem; }
        .sidebar-list a { color: #374151; text-decoration: none; font-size: 0.9rem; }
        .sidebar-list a:hover { color: #3b82f6; }
        .read-time { color: #9ca3af; font-size: 0.8rem; }
        @media (max-width: 768px) {
            .header-content { flex-direction: column; gap: 1rem; }
            .nav-links { gap: 1rem; }
            .container { padding: 0 1rem; }
        }
    </style>
</head>
<body>
    <header class="header">
        <div class="header-content">
            <a href="/" class="logo">WriterFlow</a>
            <nav class="nav-links">
                <a href="/">Home</a>
                <a href="/admin" style="color: #6b7280;">Admin</a>
            </nav>
        </div>
    </header>
    <main class="container">
        <div style="display: grid; grid-template-columns: 1fr 300px; gap: 2rem;">
            <div>
                <div class="section">
                    <h2 class="section-title">Latest Articles</h2>
                    <div class="post-list">
                        <!-- Posts rendered here -->
                        <script>
                            const posts = """ + json.dumps([p.to_dict() for p in posts]) + """;
                            const container = document.querySelector('.post-list');
                            container.innerHTML = posts.map(post => `
                                <article class="post-card">
                                    <div class="post-meta">${post.author_name} · ${post.created_at.split('T')[0]}</div>
                                    <h3 class="post-title"><a href="/post/${post.slug}">${post.title}</a></h3>
                                    <p class="post-excerpt">${post.excerpt}</p>
                                    <div class="post-footer">
                                        <span class="read-time">${post.read_time} min read</span>
                                        ${post.tags.map(tag => `<span class="tag">#${tag}</span>`).join('')}
                                    </div>
                                </article>
                            `).join('');
                        </script>
                    </div>
                </div>
            </div>
            <aside>
                <div class="sidebar">
                    <div class="sidebar-section">
                        <h3 class="sidebar-title">Categories</h3>
                        <ul class="sidebar-list">
                            <li><a href="/"><script>
                                const categories = """ + json.dumps([{"name": "All", "slug": ""}] + categories) + """;
                                const catContainer = document.querySelector('.sidebar-list');
                                catContainer.innerHTML = categories.map(cat => `
                                    <li><a href="/category/${cat.slug}">${cat.name}</a></li>
                                `).join('');
                            </script></a></li>
                        </ul>
                    </div>
                    <div class="sidebar-section">
                        <h3 class="sidebar-title">Authors</h3>
                        <ul class="sidebar-list">
                            <script>
                                const authors = """ + json.dumps(authors) + """;
                                const authorContainer = document.querySelector('.sidebar-list');
                                authorContainer.innerHTML = authors.map(author => `
                                    <li><a href="/author/${author.slug}">${author.name}</a></li>
                                `).join('');
                            </script>
                        </ul>
                    </div>
                </div>
            </aside>
        </div>
    </main>
</body>
</html>
"""

def get_post_html(post, related, categories, authors):
    """Generate post detail HTML"""
    content_html = sanitize_html(markdown.markdown(post.content))
    return f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{post.title} - WriterFlow</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #f9fafb; line-height: 1.6; color: #374151; }}
        .header {{ background: white; border-bottom: 1px solid #e5e7eb; padding: 1.5rem 2rem; position: sticky; top: 0; z-index: 100; }}
        .header-content {{ max-width: 1200px; margin: 0 auto; display: flex; justify-content: space-between; align-items: center; }}
        .logo {{ font-size: 1.5rem; font-weight: 700; color: #111827; text-decoration: none; }}
        .container {{ max-width: 800px; margin: 2rem auto; padding: 0 2rem; }}
        .article {{ background: white; padding: 3rem; border-radius: 8px; border: 1px solid #e5e7eb; }}
        .article-title {{ font-size: 2rem; font-weight: 800; margin-bottom: 1rem; color: #111827; }}
        .article-meta {{ display: flex; gap: 1rem; align-items: center; color: #6b7280; font-size: 0.875rem; margin-bottom: 2rem; }}
        .article-meta a {{ color: #3b82f6; text-decoration: none; }}
        .article-meta a:hover {{ text-decoration: underline; }}
        .article-content {{ line-height: 1.8; color: #374151; }}
        .article-content h2 {{ font-size: 1.5rem; margin: 2rem 0 1rem; color: #111827; }}
        .article-content p {{ margin-bottom: 1.5rem; }}
        .article-footer {{ margin-top: 3rem; padding-top: 1.5rem; border-top: 1px solid #e5e7eb; display: flex; justify-content: space-between; align-items: center; }}
        .author-info {{ display: flex; gap: 1rem; align-items: center; }}
        .author-avatar {{ width: 40px; height: 40px; background: #e5e7eb; border-radius: 50%; display: flex; align-items: center; justify-content: center; font-weight: 600; color: #374151; }}
        .author-info div {{ display: flex; flex-direction: column; }}
        .author-name {{ font-weight: 600; color: #111827; }}
        .author-bio {{ font-size: 0.875rem; color: #6b7280; }}
        .related-posts {{ margin-top: 3rem; }}
        .related-title {{ font-size: 1.25rem; font-weight: 600; margin-bottom: 1rem; color: #111827; }}
        .related-list {{ display: grid; gap: 1rem; }}
        .related-item {{ padding: 1rem; background: #f9fafb; border-radius: 6px; text-decoration: none; color: inherit; display: block; }}
        .related-item:hover {{ background: #f3f4f6; }}
        .related-meta {{ font-size: 0.875rem; color: #6b7280; }}
        .related-title {{ font-size: 1rem; font-weight: 600; margin: 0.25rem 0; color: #111827; }}
        @media (max-width: 768px) {{
            .article {{ padding: 1.5rem; }}
            .article-title {{ font-size: 1.5rem; }}
        }}
    </style>
</head>
<body>
    <header class="header">
        <div class="header-content">
            <a href="/" class="logo">WriterFlow</a>
            <nav class="nav-links">
                <a href="/">Home</a>
                <a href="/admin" style="color: #6b7280;">Admin</a>
            </nav>
        </div>
    </header>
    <main class="container">
        <article class="article">
            <h1 class="article-title">${post.title}</h1>
            <div class="article-meta">
                <a href="/author/${post.author_slug}">${post.author_name}</a>
                <span>·</span>
                <span>${post.created_at.split('T')[0]}</span>
                <span>·</span>
                <span>${post.read_time} min read</span>
                <span>·</span>
                <span>${post.view_count} views</span>
            </div>
            <div class="article-content">
                ${content_html}
            </div>
            <div class="article-footer">
                <div class="author-info">
                    <div class="author-avatar">${post.author_name[0].upper()}</div>
                    <div>
                        <span class="author-name">${post.author_name}</span>
                    </div>
                </div>
            </div>
        </article>
        ${f'''
        <div class="related-posts">
            <h3 class="related-title">Related Articles</h3>
            <div class="related-list">
                {"".join(f'''
                <a href="/post/{r.slug}" class="related-item">
                    <div class="related-meta">${r.author_name} · ${r.created_at.split('T')[0]}</div>
                    <div class="related-title">${r.title}</div>
                </a>
                ''' for r in related)}
            </div>
        </div>
        ''' if related else ''}
    </main>
</body>
</html>
"""

def get_admin_html(posts, categories, authors, stats):
    """Generate admin HTML"""
    return """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Admin - WriterFlow</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #f3f4f6; line-height: 1.6; color: #374151; }
        .header { background: white; border-bottom: 1px solid #e5e7eb; padding: 1rem 2rem; }
        .header-content { max-width: 1200px; margin: 0 auto; display: flex; justify-content: space-between; align-items: center; }
        .logo { font-size: 1.25rem; font-weight: 700; color: #111827; text-decoration: none; }
        .nav-links { display: flex; gap: 1.5rem; }
        .nav-links a { color: #6b7280; text-decoration: none; }
        .container { max-width: 1200px; margin: 2rem auto; padding: 0 2rem; }
        .stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem; margin-bottom: 2rem; }
        .stat-card { background: white; padding: 1.5rem; border-radius: 8px; border: 1px solid #e5e7eb; text-align: center; }
        .stat-value { font-size: 2rem; font-weight: 700; color: #111827; }
        .stat-label { color: #6b7280; font-size: 0.875rem; }
        .content-grid { display: grid; grid-template-columns: 2fr 1fr; gap: 2rem; }
        .panel { background: white; padding: 1.5rem; border-radius: 8px; border: 1px solid #e5e7eb; }
        .panel-title { font-size: 1.1rem; font-weight: 600; margin-bottom: 1rem; color: #111827; }
        .post-item { display: flex; justify-content: space-between; align-items: center; padding: 0.75rem 0; border-bottom: 1px solid #f3f4f6; }
        .post-item:last-child { border-bottom: none; }
        .post-info h4 { font-size: 0.95rem; margin-bottom: 0.25rem; }
        .post-info p { font-size: 0.8rem; color: #6b7280; }
        .post-actions button { background: white; border: 1px solid #e5e7eb; padding: 0.25rem 0.75rem; border-radius: 4px; cursor: pointer; font-size: 0.875rem; }
        .post-actions button:hover { background: #f3f4f6; }
        .tag { display: inline-block; background: #e5e7eb; color: #374151; padding: 0.25rem 0.5rem; border-radius: 4px; font-size: 0.75rem; margin-right: 0.25rem; }
        @media (max-width: 768px) { .content-grid { grid-template-columns: 1fr; } .header-content { flex-direction: column; gap: 1rem; } }
    </style>
</head>
<body>
    <header class="header">
        <div class="header-content">
            <a href="/" class="logo">WriterFlow</a>
            <nav class="nav-links">
                <a href="/">Home</a>
                <a href="/admin" style="color: #111827;">Admin</a>
            </nav>
        </div>
    </header>
    <main class="container">
        <div class="stats">
            <div class="stat-card">
                <div class="stat-value">${stats['published']}</div>
                <div class="stat-label">Published</div>
            </div>
            <div class="stat-card">
                <div class="stat-value">${stats['drafts']}</div>
                <div class="stat-label">Drafts</div>
            </div>
            <div class="stat-card">
                <div class="stat-value">${stats['authors']}</div>
                <div class="stat-label">Authors</div>
            </div>
        </div>
        <div class="content-grid">
            <div class="panel">
                <div class="panel-title">Recent Posts</div>
                <script>
                    const posts = """ + json.dumps([p.to_dict() for p in posts]) + """;
                    const container = document.querySelector('.panel');
                    const postHTML = posts.map(post => `
                        <div class="post-item">
                            <div class="post-info">
                                <h4><a href="/post/${post.slug}">${post.title}</a></h4>
                                <p>${post.author_name} · ${post.status} · ${post.view_count} views</p>
                            </div>
                            <div class="post-actions">
                                <a href="/post/${post.slug}" style="margin-right:0.5rem;text-decoration:none;color:#3b82f6;">Edit</a>
                                <form action="/admin/posts/${post.id}/delete" method="post" onsubmit="return confirm('Delete this post?')">
                                    <button type="submit">Delete</button>
                                </form>
                            </div>
                        </div>
                    `).join('');
                    container.innerHTML += postHTML;
                </script>
            </div>
            <div class="panel">
                <div class="panel-title">Categories</div>
                <ul class="sidebar-list">
                    <script>
                        const categories = """ + json.dumps(categories) + """;
                        const catContainer = document.querySelector('.panel');
                        catContainer.innerHTML += categories.map(cat => `
                            <li style="padding:0.5rem 0;border-bottom:1px solid #f3f4f6;">${cat.name}</li>
                        `).join('');
                    </script>
                </ul>
            </div>
        </div>
    </main>
</body>
</html>
"""

# ============================================================================
# JSON Imports
# ============================================================================

import json

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
