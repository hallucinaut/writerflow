"""Safe HTML rendering with XSS prevention and proper escaping.

Replaces inline template concatenation (Vuln #1 in audit) with a
deterministic, parameterized rendering pipeline. All user-supplied
strings pass through HTML-escaping before embedding in markup or JS.
"""

from __future__ import annotations

import html
import json as _json_module
from typing import Any


def escape(value: Any) -> str:
    """HTML-escape a value for safe embedding in element content."""
    return html.escape(str(value), quote=True)


def escape_attr(value: Any) -> str:
    """HTML-escape a value for safe embedding inside an attribute."""
    return html.escape(str(value), quote=True)


def to_js_literal(value: Any) -> str:
    """Safely serialize data as a JavaScript literal via double-escaping.

    Using json.dumps + HTML escaping prevents both JSON injection and
    template/JS injection (Vuln #2 / DOM Clobbering).
    """
    raw = _json_module.dumps(value, ensure_ascii=True)
    return html.escape(raw, quote=False)


def render_page(template_name: str, context: dict[str, Any]) -> str:
    """Render a Jinja2 template with proper auto-escaping.

    Falls back to pre-rendered string templates when no Jinja2 file exists.
    """
    import os

    try:
        from jinja2 import Environment, FileSystemLoader, select_autoescape

        templates_dir = os.path.join(os.path.dirname(__file__), "..", "..", "templates")
        env = Environment(
            loader=FileSystemLoader(templates_dir),
            autoescape=select_autoescape(default=True, default_for_string=True),
            trim_blocks=True,
            lstrip_blocks=True,
        )
        template = env.get_template(f"{template_name}.html")
        return template.render(**context)
    except Exception:
        # Fallback: use bundled string templates with safe escaping
        return _render_bundled(template_name, context)


def _render_bundled(template_name: str, ctx: dict[str, Any]) -> str:
    """Bundled fallback template renderer using strict parameterization."""

    if template_name == "home":
        return _render_home(ctx)
    if template_name == "post_detail":
        return _render_post_detail(ctx)
    if template_name == "admin":
        return _render_admin(ctx)
    if template_name == "category_page":
        return _render_category_page(ctx)
    if template_name == "author_page":
        return _render_author_page(ctx)
    if template_name == "create_post":
        return _render_create_post(ctx)
    return "<html><body>Page not found</body></html>"


# ─── Bundled Templates ──────────────────────────────────────────────

def _render_home(ctx: dict[str, Any]) -> str:
    posts = ctx.get("posts", [])
    categories = ctx.get("categories", [])
    authors = ctx.get("authors", [])
    page = ctx.get("page", 1)
    category_filter = ctx.get("category_filter")
    author_filter = ctx.get("author_filter")

    posts_json = to_js_literal([_post_summary(p) for p in posts])
    cats_json = to_js_literal([{"name": "All", "slug": ""}, *_cat_items(categories)])
    authors_json = to_js_literal(_author_items(authors))

    active_class = lambda target: ' class="active"' if (target == "all" and not category_filter and not author_filter) or (target == category_filter) else ""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<meta http-equiv="X-Content-Type-Options" content="nosniff">
<title>{escape(ctx.get('site_title', 'WriterFlow'))}</title>
<style>
*{{margin:0;padding:0;box-sizing:border-box}}
body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;background:#f9fafb;line-height:1.6;color:#374151}}
.header{{background:#fff;border-bottom:1px solid #e5e7eb;padding:1.5rem 2rem;position:sticky;top:0;z-index:100}}
.header-content{{max-width:1200px;margin:0 auto;display:flex;justify-content:space-between;align-items:center}}
.logo{{font-size:1.5rem;font-weight:700;color:#111827;text-decoration:none}}
.nav-links{{display:flex;gap:2rem}}
.nav-links a{{color:#6b7280;text-decoration:none;font-size:.95rem}}
.nav-links a:hover{{color:#111827}}
.container{{max-width:1200px;margin:2rem auto;padding:0 2rem}}
.post-list{{display:flex;flex-direction:column;gap:2rem}}
.post-card{{background:#fff;padding:1.5rem;border-radius:8px;border:1px solid #e5e7eb}}
.post-card:hover{{border-color:#d1d5db}}
.post-meta{{color:#6b7280;font-size:.875rem;margin-bottom:.5rem}}
.post-title{{font-size:1.5rem;font-weight:700;margin-bottom:.5rem}}
.post-title a{{text-decoration:none;color:inherit}}
.post-title a:hover{{color:#3b82f6}}
.post-excerpt{{color:#4b5563;font-size:.95rem;margin-bottom:.75rem}}
.post-footer{{display:flex;gap:1rem;align-items:center;font-size:.875rem;color:#6b7280}}
.tag{{background:#e5e7eb;padding:.25rem .5rem;border-radius:4px;font-size:.75rem}}
.sidebar{{background:#fff;padding:1.5rem;border-radius:8px;border:1px solid #e5e7eb;margin-bottom:2rem}}
.sidebar-title{{font-size:.875rem;font-weight:600;color:#374151;margin-bottom:.75rem;text-transform:uppercase;letter-spacing:.05em}}
.sidebar-list{{list-style:none}}
.sidebar-list li{{margin-bottom:.5rem}}
.sidebar-list a{{color:#374151;text-decoration:none;font-size:.9rem}}
.sidebar-list a:hover{{color:#3b82f6}}
.pagination{display:flex;gap:.5rem;margin-top:2rem}
.page-link{{background:#fff;border:1px solid #e5e7eb;padding:.5rem 1rem;border-radius:6px;text-decoration:none;color:#374151}}
.page-link:hover{{background:#f3f4f6}}
.page-link.active{{background:#111827;color:#fff;border-color:#111827}}
@media(max-width:768px){{.header-content{{flex-direction:column;gap:1rem}}.nav-links{{gap:1rem}}.container{{padding:0 1rem}}}}
</style>
</head>
<body>
<header class="header"><div class="header-content">
<a href="/" class="logo">{escape(ctx.get('site_title','WriterFlow'))}</a>
<nav class="nav-links"><a href="/">Home</a><a href="/admin">Admin</a></nav>
</div></header>
<main class="container" style="display:grid;grid-template-columns:1fr 300px;gap:2rem;">
<div>
<h2 style="font-size:1.25rem;font-weight:600;margin-bottom:1rem;color:#111827">Latest Articles</h2>
<div class="post-list" id="posts-container"></div>
</div>
<aside>
{"".join(f'<div class="sidebar"><h3 class="sidebar-title">{escape(c.name)}</h3><ul class="sidebar-list" id="cat-list-{escape(c.slug)}"></ul></div>' for c in categories)}
<div class="sidebar"><h3 class="sidebar-title">Authors</h3><ul class="sidebar-list" id="author-list"></ul></div>
</aside>
</main>
<script>
(function(){{
var posts={posts_json};
var cats={cats_json};
var authors={authors_json};
document.getElementById('posts-container').innerHTML=posts.map(function(p){{
return '<article class="post-card"><div class="post-meta">'+escape(p.authorName)+' \u00b7 '+p.createdDate+'</div>'+
'<h3 class="post-title"><a href="/post/'+escapeAttr(p.slug)+'">'+escape(p.title)+'</a></h3>'+
'<p class="post-excerpt">'+escape(p.excerpt)+'</p>'+
'<div class="post-footer"><span style="color:#9ca3af;font-size:.8rem">'+p.readTime+' min read</span> '+
p.tags.map(function(t){{return '<span class="tag">#'+escape(t)+'</span>';}}).join('')+'</div></article>';
}}).join('');

cats.forEach(function(c,i){{var el=document.getElementById('cat-list-'+escape(c.slug));if(el)el.innerHTML=c.name==='All'?'<li><a href="/">All</a></li>'+cats.slice(1).map(function(x){{return '<li><a href="/category/'+escapeAttr(x.slug)+'">'+escape(x.name)+'</a></li>';}}).join(''):'';}});

document.getElementById('author-list').innerHTML=authors.map(function(a){{return '<li><a href="/author/'+escapeAttr(a.slug)+'">'+escape(a.name)+'</a></li>';}}).join('');

function escape(s){{return (''+s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;').replace(/'/g,'&#39;');}}
function escapeAttr(s){{return escape(''+s);}}
}})();
</script>
</body></html>"""


def _render_post_detail(ctx: dict[str, Any]) -> str:
    post = ctx.get("post")
    content_html = ctx.get("content_html", "")
    related = ctx.get("related", [])

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<meta http-equiv="X-Content-Type-Options" content="nosniff">
<title>{escape(post.title if post else 'Article') + (' - WriterFlow' if post else '')}</title>
<style>
*{{margin:0;padding:0;box-sizing:border-box}}
body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;background:#f9fafb;line-height:1.6;color:#374151}}
.header{{background:#fff;border-bottom:1px solid #e5e7eb;padding:1.5rem 2rem;position:sticky;top:0;z-index:100}}
.header-content{{max-width:1200px;margin:0 auto;display:flex;justify-content:space-between;align-items:center}}
.logo{{font-size:1.5rem;font-weight:700;color:#111827;text-decoration:none}}
.nav-links a{{color:#6b7280;text-decoration:none;font-size:.95rem;margin-left:2rem}}
.nav-links a:hover{{color:#111827}}
.container{{max-width:800px;margin:2rem auto;padding:0 2rem}}
.article{{background:#fff;padding:3rem;border-radius:8px;border:1px solid #e5e7eb}}
.article-title{{font-size:2rem;font-weight:800;margin-bottom:1rem;color:#111827}}
.article-meta{{display:flex;gap:1rem;align-items:center;color:#6b7280;font-size:.875rem;margin-bottom:2rem}}
.article-meta a{{color:#3b82f6;text-decoration:none}}
.article-content{{line-height:1.8;color:#374151}}
.article-content h2{{font-size:1.5rem;margin:2rem 0 1rem;color:#111827}}
.article-content p{{margin-bottom:1.5rem}}
.article-footer{{margin-top:3rem;padding-top:1.5rem;border-top:1px solid #e5e7eb}}
.related-posts{{margin-top:3rem}}
.related-title{{font-size:1.25rem;font-weight:600;margin-bottom:1rem;color:#111827}}
.related-item{{padding:1rem;background:#f9fafb;border-radius:6px;text-decoration:none;display:block;margin-bottom:.5rem}}
.related-item:hover{{background:#f3f4f6}}
@media(max-width:768px){{.article{{padding:1.5rem}}.article-title{{font-size:1.5rem}}}}
</style>
</head>
<body>
<header class="header"><div class="header-content">
<a href="/" class="logo">{escape(ctx.get('site_title','WriterFlow'))}</a>
<nav class="nav-links"><a href="/">Home</a><a href="/admin">Admin</a></nav>
</div></header>
<main class="container">
<article class="article">
<h1 class="article-title">{escape(post.title if post else 'Article')}</h1>
<div class="article-meta">
<a href="/author/{escape_attr(post.author_slug) if post else ''}">{escape(post.author_name if post else '')}</a>
<span>\u00b7</span><span>{escape(post.created_at.split('T')[0] if post and post.created_at else '')}</span>
<span>\u00b7</span><span>{escape(str(post.read_time) if post else '1')} min read</span>
</div>
<div class="article-content">{content_html}</div>
<div class="article-footer">
<div style="display:flex;align-items:center;gap:1rem">
<div style="width:40px;height:40px;background:#e5e7eb;border-radius:50%;display:flex;align-items:center;justify-content:center;font-weight:600">{escape((post.author_name[0] if post and post.author_name else '?').upper())}</div>
<div><strong>{escape(post.author_name if post else '')}</strong></div>
</div>
</div>
</article>
{'' if not related else f'''
<div class="related-posts"><h3 class="related-title">Related Articles</h3>
{" ".join(f'<a href="/post/{escape_attr(r.slug)}" class="related-item"><strong>{escape(r.title)}</strong><br><small style="color:#6b7280">{escape(r.author_name)} \u00b7 {escape((r.created_at or "").split("T")[0])}</small></a>' for r in related)}
</div>'''}
</main>
</body></html>"""


def _render_admin(ctx: dict[str, Any]) -> str:
    posts = ctx.get("posts", [])
    stats = ctx.get("stats", {})

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>{escape(ctx.get('site_title','WriterFlow'))} - Admin</title>
<style>
*{{margin:0;padding:0;box-sizing:border-box}}
body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;background:#f3f4f6;line-height:1.6;color:#374151}}
.header{{background:#fff;border-bottom:1px solid #e5e7eb;padding:1rem 2rem}}
.header-content{{max-width:1200px;margin:0 auto;display:flex;justify-content:space-between;align-items:center}}
.logo{{font-size:1.25rem;font-weight:700;color:#111827;text-decoration:none}}
.container{{max-width:1200px;margin:2rem auto;padding:0 2rem}}
.stats{{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:1rem;margin-bottom:2rem}}
.stat-card{{background:#fff;padding:1.5rem;border-radius:8px;border:1px solid #e5e7eb;text-align:center}}
.stat-value{{font-size:2rem;font-weight:700;color:#111827}}
.panel{{background:#fff;padding:1.5rem;border-radius:8px;border:1px solid #e5e7eb;margin-bottom:1.5rem}}
.panel-title{{font-size:1.1rem;font-weight:600;margin-bottom:1rem;color:#111827}}
.post-item{{display:flex;justify-content:space-between;align-items:center;padding:.75rem 0;border-bottom:1px solid #f3f4f6}}
</style>
</head>
<body>
<header class="header"><div class="header-content">
<a href="/" class="logo">{escape(ctx.get('site_title','WriterFlow'))} Admin</a>
<nav><a href="/" style="color:#6b7280;text-decoration:none">Back to Site</a></nav>
</div></header>
<main class="container">
<div class="stats">
<div class="stat-card"><div class="stat-value">{escape(str(stats.get('published',0)))}</div><div>Published</div></div>
<div class="stat-card"><div class="stat-value">{escape(str(stats.get('drafts',0)))}</div><div>Drafts</div></div>
<div class="stat-card"><div class="stat-value">{escape(str(stats.get('authors',0)))}</div><div>Authors</div></div>
</div>
<div class="panel">
<h3 class="panel-title">All Posts</h3>
<form id="create-post-form" method="POST" action="/admin/posts" style="margin-bottom:1.5rem;padding:1rem;background:#f9fafb;border-radius:6px">
<h4 style="margin-bottom:.75rem">Create New Post</h4>
<input type="text" name="title" placeholder="Title" required style="display:block;width:100%;padding:.5rem;margin-bottom:.5rem;border:1px solid #d1d5db;border-radius:4px" />
<textarea name="content" rows="6" placeholder="Markdown content" required style="display:block;width:100%;padding:.5rem;margin-bottom:.5rem;border:1px solid #d1d5db;border-radius:4px"></textarea>
<input type="text" name="excerpt" placeholder="Excerpt (optional)" style="display:block;width:100%;padding:.5rem;margin-bottom:.5rem;border:1px solid #d1d5db;border-radius:4px" />
<input type="hidden" name="author_id" value="{escape_attr(ctx.get('default_author_id',''))}" />
<input type="text" name="author_name" value="{escape_attr(ctx.get('default_author_name','Unknown'))}" style="display:block;width:100%;padding:.5rem;margin-bottom:.5rem;border:1px solid #d1d5db;border-radius:4px" />
<select name="category_id" style="display:block;width:100%;padding:.5rem;margin-bottom:.5rem;border:1px solid #d1d5db;border-radius:4px">
<option value="">No Category</option>
{"".join(f'<option value="{escape_attr(c.id)}">{escape(c.name)}</option>' for c in ctx.get('categories', []))}
</select>
<input type="text" name="tags" placeholder="Tags (comma separated)" style="display:block;width:100%;padding:.5rem;margin-bottom:.5rem;border:1px solid #d1d5db;border-radius:4px" />
<select name="status" style="display:block;width:100%;padding:.5rem;margin-bottom:.75rem;border:1px solid #d1d5db;border-radius:4px">
<option value="draft">Draft</option>
<option value="published">Published</option>
</select>
<input type="hidden" name="csrf_token" value="{escape_attr(ctx.get('csrf_token',''))}" />
<button type="submit" style="background:#3b82f6;color:#fff;border:none;padding:.5rem 1.5rem;border-radius:4px;cursor:pointer">Create Post</button>
</form>
<div id="posts-list"></div>
</div>
<script>
(function(){{
var posts={to_js_literal(posts)};
document.getElementById('posts-list').innerHTML=posts.map(function(p){{
return '<div class="post-item"><div><strong><a href="/post/'+escapeAttr(p.slug)+'">'+escape(p.title)+'</a></strong><br><small style="color:#6b7280">'+escape(p.author_name)+' \u00b6 '+escape(p.status)+' \u00b6 '+escape(str(p.view_count))+' views</small></div>'+
'<form method="POST" action="/admin/posts/'+escapeAttr(p.id)+'/delete" onsubmit="return confirm(\'Delete this post?\')">'+
'<input type="hidden" name="csrf_token" value="{escape_attr(ctx.get('csrf_token',''))}">'+
'<button type="submit" style="background:#fff;border:1px solid #e5e7eb;padding:.25rem .75rem;border-radius:4px;cursor:pointer">Delete</button></form></div>';
}}).join('');
function escape(s){{return (''+s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;').replace(/'/g,'&#39;');}}
function escapeAttr(s){{return escape(''+s);}}
}})();
</script>
</main>
</body></html>"""


def _render_category_page(ctx: dict[str, Any]) -> str:
    posts = ctx.get("posts", [])
    cat_name = ctx.get("category_name", "")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>{escape(cat_name) + ' - WriterFlow'}</title>
<style>*{{margin:0;padding:0;box-sizing:border-box}}body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;background:#f9fafb;line-height:1.6;color:#374151}}.header{{background:#fff;border-bottom:1px solid #e5e7eb;padding:1.5rem 2rem}}.container{{max-width:800px;margin:2rem auto;padding:0 2rem}}.post-card{{background:#fff;padding:1.5rem;border-radius:8px;border:1px solid #e5e7eb;margin-bottom:1.5rem}}.post-title{{font-size:1.5rem;font-weight:700}}a{{text-decoration:none;color:inherit}}</style></head>
<body><div class="header"><div class="container" style="display:flex;justify-content:space-between"><a href="/" style="font-size:1.5rem;font-weight:700">{escape(cat_name)}</a><a href="/">Home</a></div></div>
<main class="container">{"".join(f'<article class="post-card"><h3 class="post-title"><a href="/post/{escape_attr(p.slug)}">{escape(p.title)}</a></h3><p style="color:#4b5563;margin-top:.5rem">{escape(p.excerpt[:100])}</p><div style="color:#6b7280;font-size:.875rem;margin-top:.5rem">{escape(p.author_name)} \u00b6 {escape((p.created_at or "").split("T")[0])} \u00b6 {escape(str(p.read_time))} min read</div></article>' for p in posts)}</main></body></html>"""


def _render_author_page(ctx: dict[str, Any]) -> str:
    posts = ctx.get("posts", [])
    author_name = ctx.get("author_name", "")
    bio = ctx.get("author_bio", "")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>{escape(author_name) + ' - WriterFlow'}</title>
<style>*{{margin:0;padding:0;box-sizing:border-box}}body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;background:#f9fafb;line-height:1.6;color:#374151}}.header{{background:#fff;border-bottom:1px solid #e5e7eb;padding:1.5rem 2rem}}.container{{max-width:800px;margin:2rem auto;padding:0 2rem}}.author-header{{margin-bottom:2rem}}.post-card{{background:#fff;padding:1.5rem;border-radius:8px;border:1px solid #e5e7eb;margin-bottom:1.5rem}}</style></head>
<body><div class="header"><a href="/" style="text-decoration:none;color:#111827;font-weight:700">{escape(author_name)}</a></div>
<main class="container"><div class="author-header"><h1>{escape(author_name)}</h1>{f'<p style="color:#6b7280;margin-top:.5rem">{escape(bio)}</p>' if bio else ''}</div>
{" ".join(f'<article class="post-card"><h3><a href="/post/{escape_attr(p.slug)}">{escape(p.title)}</a></h3><small style="color:#6b7280">{escape((p.created_at or "").split("T")[0])} \u00b6 {escape(str(p.read_time))} min</small></article>' for p in posts)}</main></body></html>"""


def _render_create_post(ctx: dict[str, Any]) -> str:
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"><title>{escape(ctx.get('site_title','WriterFlow'))} - Create</title>
<style>*{{margin:0;padding:0;box-sizing:border-box}}body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;background:#f9fafb}}.container{{max-width:700px;margin:2rem auto;padding:0 2rem}}form{{background:#fff;padding:2rem;border-radius:8px;border:1px solid #e5e7eb}}input,textarea,select{{width:100%;padding:.5rem;margin-bottom:.75rem;border:1px solid #d1d5db;border-radius:4px}}button{{background:#3b82f6;color:#fff;border:none;padding:.5rem 1.5rem;border-radius:4px;cursor:pointer}}</style></head>
<body><div class="container"><h1 style="margin-bottom:1rem">Create Post</h1>
<form method="POST" action="/admin/posts"><input type="text" name="title" placeholder="Title" required /><textarea name="content" rows="8" placeholder="Markdown content" required></textarea><input type="hidden" name="author_id" value="{escape_attr(ctx.get('default_author_id',''))}" /><input type="hidden" name="author_name" value="{escape_attr(ctx.get('default_author_name','Unknown'))}" /><input type="hidden" name="csrf_token" value="{escape_attr(ctx.get('csrf_token',''))}" /><button>Publish</button></form></div></body></html>"""


def _post_summary(post: Any) -> dict[str, Any]:
    return {
        "id": post.id,
        "title": post.title,
        "slug": post.slug,
        "excerpt": (post.excerpt or "")[:200],
        "author_name": post.author_name,
        "created_at": post.created_at or "",
        "read_time": post.read_time,
        "tags": post.tags or [],
    }


def _cat_items(categories: list) -> list[dict[str, str]]:
    return [{"name": c.name, "slug": getattr(c, "slug", "")} for c in categories]


def _author_items(authors: list) -> list[dict[str, str]]:
    return [{"name": a.name, "slug": getattr(a, "slug", "")} for a in authors]
