"""Security-focused tests: auth tokens, CSRF, password hashing, IP resolution."""

import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest
from jose import JWTError

from app.core.security import (
    decode_token,
    encode_token,
    generate_csrf_token,
    hash_password,
    verify_password,
    validate_csrf_token,
)
from app.core.real_ip import resolve_client_ip


# ───────────────── Token Operations ─────────────────────────────────

def test_encode_decode_roundtrip():
    import os
    os.environ.setdefault("SECRET_KEY", "0123456789abcdef0123456789abcdef")

    payload = {"user_id": "abc-123", "role": "admin"}
    token = encode_token(payload)
    decoded = decode_token(token)
    assert decoded["user_id"] == "abc-123"
    assert decoded["role"] == "admin"
    assert decoded["type"] == "access"


def test_token_expiration():
    """Tokens must not be accepted past expiry."""
    import os
    from jose import JWTError
    os.environ.setdefault("SECRET_KEY", "0123456789abcdef0123456789abcdef")

    payload = {"user_id": "expired-user"}
    token = encode_token(payload, expires_hours=0)  # effectively expired
    with pytest.raises(JWTError):
        decode_token(token)


def test_invalid_token_raises():
    os.environ.setdefault("SECRET_KEY", "0123456789abcdef0123456789abcdef")
    with pytest.raises(JWTError):
        decode_token("invalid.token.value")


def test_wrong_secret_denies():
    """Token signed with one secret should fail under another."""
    os.environ["SECRET_KEY"] = "original-secret-key-0123456789abcdef"
    token = encode_token({"user_id": "test"})

    os.environ["SECRET_KEY"] = "different-secret-key-0987654321fedcba"
    from jose import JWTError
    with pytest.raises(JWTError):
        decode_token(token)


# ──────────────── Password Hashing ──────────────────────────────────

def test_hash_verify_roundtrip():
    pw = "My $ecure P@ssw0rd!"
    h = hash_password(pw)
    assert verify_password(pw, h)
    assert not verify_password("wrong-password", h)


def test_weak_password_still_works_for_testing():
    """The system should handle short passwords even though enforcement would happen upstream."""
    h = hash_password("123")
    assert verify_password("123", h)


# ──────────────── CSRF Tokens ──────────────────────────────────────

def test_csrf_token_is_unpredictable():
    t1 = generate_csrf_token()
    t2 = generate_csrf_token()
    assert len(t1) == 64  # 32 bytes hex
    assert t1 != t2


def test_validate_csrf_token_valid():
    token = generate_csrf_token()
    assert validate_csrf_token(token, token) is True


def test_validate_csrf_token_invalid():
    assert validate_csrf_token("invalid", "different") is False


def test_validate_csrf_token_none_fails():
    assert validate_csrf_token(None, "anything") is False


# ──────────────── Real IP Resolution ───────────────────────────────

def test_x_forwarded_for_first_public_ip():
    ip = resolve_client_ip("198.51.100.5, 10.0.0.1", None, None)
    assert ip == "198.51.100.5"


def test_x_forwarded_for_skips_private_ips():
    ip = resolve_client_ip("10.0.0.1, 203.0.113.42", None, None)
    assert ip == "203.0.113.42"


def test_x_real_ip_trusted_when_public():
    ip = resolve_client_ip(None, "198.51.100.7", None)
    assert ip == "198.51.100.7"


def test_peer_host_used_as_fallback():
    ip = resolve_client_ip(None, None, "198.51.100.9")
    assert ip == "198.51.100.9"


def test_loopback_dropped_from_xff():
    """Loopback IPs are never promoted as client IP."""
    ip = resolve_client_ip("127.0.0.1", None, "198.51.100.1")
    assert ip == "198.51.100.1"


def test_unparseable_header_ignored():
    ip = resolve_client_ip("not-an-ip", None, "198.51.100.2")
    assert ip == "198.51.100.2"
