"""Security utilities for authentication, token handling, and input sanitization."""

from __future__ import annotations

import hashlib
import hmac
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding as asym_padding
from cryptography.hazmat.primitives.serialization import (
    load_pem_private_key,
    load_pem_public_key,
)
from jose import JWTError, jwt as pyjwt

from app.core.config import AppSettings

ALGORITHM = "RS256"
TOKEN_EXPIRY_HOURS = 24


def encode_token(payload: dict[str, Any], expires_hours: int = TOKEN_EXPIRY_HOURS) -> str:
    """Create a signed JWT with standard claims."""
    now = datetime.now(UTC)
    scheme_payload: dict[str, Any] = {
        **payload,
        "exp": now + timedelta(hours=expires_hours),
        "iat": now,
        "type": "access",
    }
    return pyjwt.encode(scheme_payload, AppSettings.SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> dict[str, Any]:
    """Validate and decode a JWT. Returns payload or raises on invalid token."""
    return pyjwt.decode(
        token,
        AppSettings.SECRET_KEY,
        algorithms=[ALGORITHM],
        options={
            "require": ["exp", "iat", "type"],
            "verify_exp": True,
            "verify_iat": True,
        },
    )


def hash_password(password: str) -> str:
    """Hash a password using Argon2id via passlib (with PBKDF2 fallback)."""
    try:
        from passlib.context import CryptContext

        pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")
        return pwd_context.hash(password)
    except ImportError:
        salt = os.urandom(16)
        dk = hashlib.pbkdf2_hmac("sha512", password.encode(), salt, 600_000)
        return salt.hex() + dk.hex()


def verify_password(password: str, hashed: str) -> bool:
    """Verify a plaintext password against a stored hash (constant-time)."""
    try:
        from passlib.context import CryptContext

        pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")
        return pwd_context.verify(password, hashed)
    except ImportError:
        if len(hashed) < 48:
            return False
        stored_salt = bytes.fromhex(hashed[:32])
        stored_hash = hashed[32:]
        dk = hashlib.pbkdf2_hmac("sha512", password.encode(), stored_salt, 600_000)
        return hmac.compare_digest(dk.hex(), stored_hash)


def generate_csrf_token() -> str:
    """Generate a cryptographically secure CSRF token."""
    import secrets

    return secrets.token_hex(32)


def validate_csrf_token(token: str | None, secret: str) -> bool:
    """Constant-time comparison of CSRF tokens."""
    if not token:
        return False
    return hmac.compare_digest(token, secret)
