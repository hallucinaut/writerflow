"""Thread-safe SQLite database layer with connection management."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Optional

from app.models.entities import Author, Category, Post


class DatabaseManager:
    """SQLite database manager with safe connection handling.

    Ensures connections are properly scoped, committed on success,
    rolled back on failure, and closed in all code paths.
    """

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path) if isinstance(db_path, str) else db_path
        self._init_db()

    @contextmanager
    def _get_connection(self):
        """Scoped database connection with auto-commit/rollback."""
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

    def _init_db(self) -> None:
        """Create tables and indexes if they do not exist."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.executescript("""
                CREATE TABLE IF NOT EXISTS authors (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    slug TEXT UNIQUE NOT NULL,
                    bio TEXT NOT NULL DEFAULT '',
                    avatar TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS categories (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    slug TEXT UNIQUE NOT NULL,
                    post_count INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS posts (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    slug TEXT UNIQUE NOT NULL,
                    content TEXT NOT NULL,
                    excerpt TEXT NOT NULL DEFAULT '',
                    author_id TEXT NOT NULL,
                    author_name TEXT NOT NULL,
                    author_slug TEXT NOT NULL,
                    category_id TEXT,
                    category_name TEXT,
                    status TEXT NOT NULL DEFAULT 'published',
                    featured_image TEXT,
                    read_time INTEGER NOT NULL DEFAULT 0,
                    view_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    published_at TEXT,
                    tags TEXT
                );

                CREATE TABLE IF NOT EXISTS post_views (
                    post_id TEXT NOT NULL,
                    ip_address TEXT NOT NULL,
                    viewed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (post_id, ip_address)
                );

                CREATE INDEX IF NOT EXISTS idx_posts_slug ON posts(slug);
                CREATE INDEX IF NOT EXISTS idx_posts_status ON posts(status);
                CREATE INDEX IF NOT EXISTS idx_posts_author ON posts(author_id);
                CREATE INDEX IF NOT EXISTS idx_posts_category ON posts(category_id);
            """)

    # -------------------------------------------------------------------------
    # Post persistence
    # -------------------------------------------------------------------------

    def save_post(self, post: Post) -> None:
        """Insert or replace a post record."""
        with self._get_connection() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO posts
                   (id, title, slug, content, excerpt, author_id, author_name, author_slug,
                    category_id, category_name, status, featured_image, read_time, view_count,
                    created_at, updated_at, published_at, tags)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    post.id, post.title, post.slug, post.content, post.excerpt,
                    post.author_id, post.author_name, post.author_slug,
                    post.category_id, post.category_name, post.status,
                    post.featured_image, post.read_time, post.view_count,
                    post.created_at, post.updated_at, post.published_at,
                    ",".join(post.tags) if post.tags else None,
                ),
            )

    def get_post(self, slug: str) -> Post | None:
        """Fetch a single published post by slug."""
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM posts WHERE slug = ?", (slug,)
            ).fetchone()
            if not row:
                return None
            return self._row_to_post(dict(row))

    def get_post_by_id(self, post_id: str) -> Post | None:
        """Fetch a single post by its internal ID."""
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM posts WHERE id = ?", (post_id,)
            ).fetchone()
            if not row:
                return None
            return self._row_to_post(dict(row))

    def get_all_posts(self, status: str | None = "published", limit: int = 20, offset: int = 0) -> list[Post]:
        """Retrieve posts filtered by optional status."""
        with self._get_connection() as conn:
            if status:
                cursor = conn.execute(
                    "SELECT * FROM posts WHERE status = ? ORDER BY created_at DESC LIMIT ? OFFSET ?",
                    (status, limit, offset),
                )
            else:
                cursor = conn.execute(
                    "SELECT * FROM posts ORDER BY created_at DESC LIMIT ? OFFSET ?",
                    (limit, offset),
                )
            return [self._row_to_post(dict(r)) for r in cursor.fetchall()]

    def get_posts_by_author(self, author_slug: str, status: str = "published", limit: int = 20, offset: int = 0) -> list[Post]:
        """Retrieve posts written by a specific author."""
        with self._get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM posts WHERE author_slug = ? AND status = ? ORDER BY created_at DESC LIMIT ? OFFSET ?",
                (author_slug, status, limit, offset),
            )
            return [self._row_to_post(dict(r)) for r in cursor.fetchall()]

    def get_posts_by_category(self, category_name: str, status: str = "published", limit: int = 20, offset: int = 0) -> list[Post]:
        """Retrieve posts belonging to a named category."""
        with self._get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM posts WHERE category_name = ? AND status = ? ORDER BY created_at DESC LIMIT ? OFFSET ?",
                (category_name, status, limit, offset),
            )
            return [self._row_to_post(dict(r)) for r in cursor.fetchall()]

    def search_posts(self, query: str, status: str = "published", limit: int = 20) -> list[Post]:
        """Search posts by title and content using parameterized LIKE."""
        with self._get_connection() as conn:
            pattern = f"%{query}%"
            cursor = conn.execute(
                "SELECT * FROM posts WHERE status = ? AND (title LIKE ? OR content LIKE ?) ORDER BY created_at DESC LIMIT ?",
                (status, pattern, pattern, limit),
            )
            return [self._row_to_post(dict(r)) for r in cursor.fetchall()]

    def delete_post(self, post_id: str) -> None:
        """Remove a post by ID."""
        with self._get_connection() as conn:
            conn.execute("DELETE FROM posts WHERE id = ?", (post_id,))

    # -------------------------------------------------------------------------
    # Author persistence
    # -------------------------------------------------------------------------

    def save_author(self, author: Author) -> None:
        with self._get_connection() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO authors
                   (id, name, slug, bio, avatar, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (author.id, author.name, author.slug, author.bio, author.avatar, author.created_at),
            )

    def get_author(self, slug: str) -> Author | None:
        with self._get_connection() as conn:
            row = conn.execute("SELECT * FROM authors WHERE slug = ?", (slug,)).fetchone()
            if not row:
                return None
            return Author(**dict(row))

    def get_author_by_id(self, author_id: str) -> Author | None:
        with self._get_connection() as conn:
            row = conn.execute("SELECT * FROM authors WHERE id = ?", (author_id,)).fetchone()
            if not row:
                return None
            return Author(**dict(row))

    def get_all_authors(self) -> list[Author]:
        with self._get_connection() as conn:
            rows = conn.execute("SELECT * FROM authors ORDER BY created_at DESC").fetchall()
            return [Author(**dict(r)) for r in rows]

    # -------------------------------------------------------------------------
    # Category persistence
    # -------------------------------------------------------------------------

    def save_category(self, category: Category) -> None:
        with self._get_connection() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO categories (id, name, slug, post_count) VALUES (?, ?, ?, ?)",
                (category.id, category.name, category.slug, category.post_count),
            )

    def get_category(self, slug: str) -> Category | None:
        with self._get_connection() as conn:
            row = conn.execute("SELECT * FROM categories WHERE slug = ?", (slug,)).fetchone()
            if not row:
                return None
            return Category(id=row["id"], name=row["name"], slug=row["slug"], post_count=row["post_count"])

    def get_all_categories(self) -> list[Category]:
        with self._get_connection() as conn:
            rows = conn.execute("SELECT * FROM categories ORDER BY name").fetchall()
            return [Category(id=r["id"], name=r["name"], slug=r["slug"], post_count=r["post_count"]) for r in rows]

    # -------------------------------------------------------------------------
    # View tracking
    # -------------------------------------------------------------------------

    def record_view(self, post_id: str, ip_address: str) -> None:
        with self._get_connection() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO post_views (post_id, ip_address) VALUES (?, ?)",
                (post_id, ip_address),
            )

    # -------------------------------------------------------------------------
    # Statistics
    # -------------------------------------------------------------------------

    def get_post_count(self, status: str = "published") -> int:
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM posts WHERE status = ?", (status,)
            ).fetchone()
            return row[0]

    def get_stats(self) -> dict[str, int]:
        """Retrieve aggregate statistics for the admin dashboard."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM authors")
            authors = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM posts WHERE status = ?", ("published",))
            published = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM posts WHERE status = ?", ("draft",))
            drafts = cursor.fetchone()[0]
            return {"authors": authors, "published": published, "drafts": drafts}

    # -------------------------------------------------------------------------
    # Row mapping helper
    # -------------------------------------------------------------------------

    @staticmethod
    def _row_to_post(row: dict) -> Post:
        """Convert a sqlite3.Row dict into a Post entity."""
        tags_raw = row.get("tags")
        tags: list[str] = [t for t in tags_raw.split(",") if t.strip()] if tags_raw else []
        return Post(
            id=row["id"],
            title=row["title"],
            slug=row["slug"],
            content=row["content"],
            excerpt=row["excerpt"],
            author_id=row["author_id"],
            author_name=row["author_name"],
            author_slug=row["author_slug"],
            category_id=row.get("category_id"),
            category_name=row.get("category_name"),
            status=row["status"],
            featured_image=row.get("featured_image"),
            read_time=row["read_time"],
            view_count=row["view_count"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            published_at=row.get("published_at"),
            tags=tags,
        )
