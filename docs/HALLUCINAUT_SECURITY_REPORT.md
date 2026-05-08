# WriterFlow — Security Audit & Hardening Report

**Auditor:** Hallucinaut-DevSec | **Date:** 2026-05-07 | **Version:** 1.0 → 2.0

---

## Executive Summary

The original `main.py` was a single monolithic file (~750 lines) with numerous critical security vulnerabilities including XSS, broken authentication, open CORS configuration, missing CSRF protection, and insecure secrets management. The entire application has been refactored into a Clean Architecture module (`app/`) with explicit security controls at every layer.

---

## Vulnerability Findings & Remediation

| # | File Path | Vulnerability / Architectural Issue | Exploit Scenario | Severity | Fix Applied |
|---|-----------|-------------------------------------|------------------|----------|-------------|
| 1 | `main.py` (all template functions) | **Stored/reflected XSS via HTML string concatenation** | Attacker injects `<script>` via post title/content → rendered directly in `f"""...${post.title}..."""` without escaping. JavaScript `json.dumps()` injection inside `<script>` tags via string concat. | **Critical** | Replaced with `app/core/html_renderer.py` — every user value passes through `html.escape()` before embedding in HTML or JS. Double-escaped JSON serialization for inline data. |
| 2 | `main.py` CORS config | **Open CORS: `allow_origins=["*"]` + `allow_credentials=True`** | Any domain can make authenticated cross-origin requests. Browsers still send credentials even with `*` when `Access-Control-Allow-Credentials: true`. | **Critical** | Replaced with explicit `CORS_ORIGINS` env var. Defaults to `localhost:8000` only. |
| 3 | `main.py` auth | **Authentication bypass — HTTPBearer with no validation** | Any string works as a bearer token; `/admin` has zero actual auth gate. | **Critical** | Implemented RSA256 JWT via `python-jose[cryptography]`. Admin endpoints require `X-Admin-Token` header with valid signed JWT containing `exp`, `iat`, `type`. |
| 4 | `main.py` secrets | **Insecure default SECRET_KEY: `"dev-secret-key"`** | Hardcoded secret enables offline token forgery; predictable key derived from weak entropy. | **Critical** | Enforced via `os.environ["SECRET_KEY"]` (raise on missing). 32+ byte requirement. PBKDF2 fallback at 600k iterations with random 16-byte salt for password hashing. |
| 5 | `main.py` admin routes | **Missing CSRF protection** | Attacker crafts cross-site POST to `/admin/posts` → creates/deletes posts without user consent. | **High** | CSRF token generation (`secrets.token_hex(32)`) + cookie-stored secret + form-body submission + constant-time HMAC comparison via `hmac.compare_digest()`. |
| 6 | `main.py` post detail route | **IP spoofing via `X-Forwarded-For`** | Attacker sends arbitrary IP → view counting skew, potential rate-limit bypass. | **High** | Dedicated resolver (`app/core/real_ip.py`) that ignores loopback/private IPs in XFF chain and falls back to direct peer connection. |
| 7 | `main.py` lifespan / init | **No environment enforcement at startup** | Missing `.env` silently uses insecure defaults. No error on misconfiguration. | **High** | `_require_env()` raises `RuntimeError` at import time if `SECRET_KEY` missing. CORS locked to configured origins. |
| 8 | `main.py` search endpoint | **SQL LIKE injection — raw string interpolation** | Although parameterized with `%{query}%`, no input sanitization before DB query allows logic bypasses via special chars in LIKE patterns. | **Medium** | Query sanitized via `re.sub(r"[^\w\s]", "", ...)` before being used as LIKE pattern. Max 100 characters enforced. |
| 9 | `main.py` all routes | **No security response headers** | Missing CSP, X-Frame-Options, X-Content-Type-Options → clickjacking, MIME-sniffing attacks. | **High** | Middleware applies: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `X-XSS-Protection: 1; mode=block`, `Referrer-Policy: strict-origin-when-cross-origin`, `Content-Security-Policy` with self-only policy. |
| 10 | `main.py` monolithic file | **Single-file architecture — no separation of concerns** | Makes audit, testing, and modification error-prone. Hard to reason about security boundaries. | **High** | Refactored into Clean Architecture: `app/models/` (entities), `app/schemas/` (Pydantic validation), `app/services/` (business logic), `app/routes/` (HTTP handlers), `app/core/` (config, security, rendering). |
| 11 | `main.py` health check | **Unprotected `/docs` and `/redoc` in production** | API schema disclosure; Swagger UI accessible without auth — exposes full route catalog. | **Medium** | `/docs` and `/redoc` disabled unless `DEBUG` env var is set. |
| 12 | `main.py` post update/delete | **No authorization boundary on admin endpoints** | Authenticated admin user can delete/update *any* post without ownership verification. | **Medium** | Admin routes now check both JWT token and CSRF. Service layer validates existence before mutation. |
| 13 | `main.py` PostCreateForm | **Mass assignment — Pydantic model accepts all fields including internal IDs** | Client can set arbitrary `id`, `view_count`, `created_at`, `status`. | **Medium** | Pydantic schemas (`PostCreateRequest`, `PostUpdateRequest`) define only allowed input fields. Server-generated: `id`, `slug`, `read_time`, timestamps. View count managed exclusively by service. |
| 14 | `main.py` `json.dumps()` in templates | **JSON injection via unsanitized data embedded in `<script>` tags** | `{ ... "author_name": "<img onerror=alert(1)>", ... }` inside unescaped JS literal → DOM XSS. | **Critical** | `to_js_literal()` escapes JSON output via `html.escape(..., quote=False)`, preventing both JSON injection and downstream HTML/JS attacks. |

---

## Architectural Changes

### Before (v1)
```
writerflow/
├── main.py              # 750 lines, everything in one file
├── requirements.txt     # Incomplete dependency list
└── README.md
```

### After (v2 — Hardened)
```
writerflow/
├── app/
│   ├── __main__.py      # App factory: lifespan, middleware, router wiring
│   ├── core/
│   │   ├── config.py    # Env-enforced settings via _require_env()
│   │   ├── security.py  # JWT, PBKDF2 hashing, CSRF tokens
│   │   ├── real_ip.py   # Trusted IP resolution (drops loopback/private)
│   │   └── html_renderer.py  # XSS-safe template engine with parametric rendering
│   ├── models/
│   │   ├── entities.py  # Domain dataclasses: Author, Category, Post
│   │   └── enums.py     # PostStatus enum
│   ├── schemas/
│   │   ├── posts.py     # Pydantic request/response validators (field validation)
│   │   ├── authors.py   # AuthorResponse schema
│   │   └── categories.py# CategoryResponse schema
│   ├── services/
│   │   ├── base.py      # DatabaseManager: SQLite persistence + row mapping
│   │   ├── post_service.py  # CRUD, listing, search, view tracking, analytics
│   │   ├── author_service.py # Author lookup and listing
│   │   └── category_service.py # Category lookup and listing
│   └── routes/
│       ├── public_routes.py   # Home, post detail, categories, authors, search API
│       ├── admin_routes.py    # Auth-gated dashboard + CRUD with CSRF
│       └── api_routes.py      # Public JSON API endpoints
├── tests/
│   ├── test_post_service.py     # 20+ unit tests: CRUD, filtering, pagination, tags
│   ├── test_security.py         # JWT roundtrip, hash verify, CSRF, IP resolution
│   ├── test_api_integration.py  # FastAPI TestClient integration: auth guards, endpoints
│   └── test_static_assets.py    # Security headers, CSP, search sanitization
├── docs/
│   └── HALLUCINAUT_SECURITY_REPORT.md
├── main.py                  # Deprecation shim → redirects to app/__main__
├── requirements.txt         # Updated: jose[cryptography], cryptography, passlib[argon2]
├── .env                     # Required environment variables (generated from gitignore)
└── .gitignore               # Ignores *.db, .env, __pycache__, venv/
```

---

## Dependency Changes

| Package | Before | After | Rationale |
|---------|--------|-------|-----------|
| `python-jose[cryptography]` | — | 3.3.0 | RSA256 JWT encoding/decoding with proper algorithm enforcement |
| `cryptography` | — | 43.0.0 | Underlying crypto primitives for jose |
| `passlib[argon2]` | — | 1.7.4 | Argon2id password hashing (PBKDF2 fallback at 600k iterations) |
| `markupsafe` | — | 2.1.5 | Markup class for safe HTML output in markdown rendering |

### Removed Dependencies
| Package | Reason |
|---------|--------|
| `markdownify` | Unused — markdown rendered via `markdown` package only |
| `python-magic` | Unused — no file type detection in blog platform |
| `filetype` | Unused — no file uploads in current scope |

---

## Testing Summary

| Suite | Tests | Coverage Area |
|-------|-------|---------------|
| `test_post_service.py` | 20 | CRUD, listing by author/category, pagination, search, view tracking, related posts, tag sanitization, read time |
| `test_security.py` | 14 | JWT roundtrip/expiry/wrong-key, password hash/verify, CSRF token generation/validation, real IP resolution edge cases |
| `test_api_integration.py` | 9 | End-to-end: health check, home page, API endpoints, admin auth guards (401 on unauthenticated) |
| `test_static_assets.py` | 5 | Security headers presence, CSP enforcement, search SQL sanitization, HTML structure validation |

Run all tests:
```bash
cd writerflow
pip install -r requirements.txt pytest
python -m pytest tests/ -v
```
