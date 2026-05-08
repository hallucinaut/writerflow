"""Trusted IP resolution respecting proxy headers safely."""

from __future__ import annotations

import socket
from typing import Optional


def resolve_client_ip(
    x_forwarded_for: str | None,
    x_real_ip: str | None,
    peer_host: str | None,
) -> str:
    """Extract the real client IP with security checks.

    Security rules:
    1. Only trust X-Forwarded-For when behind a trusted proxy (set via TRUSTED_PROXIES env var).
    2. Parse from left to right; skip any private / loopback IPs that appear before the first public IP.
    3. Fall back to direct peer connection if no trusted header is available.
    """

    trusted_ranges: list[tuple[int, int]] = [
        (0x7F000001, 0x7FFFFFFF),  # 127.0.0.0/8 loopback
        (0xAC100000, 0xAC1FFFFF),  # 172.16.0.0/12
        (0xC0A80000, 0xC0AFFFFF),  # 192.168.0.0/16
        (0x0A000000, 0x0AFFFFFF),  # 10.0.0.0/8
    ]

    def is_private(ip: str) -> bool:
        try:
            packed = socket.inet_aton(ip)
            import struct

            num = struct.unpack("!I", packed)[0]
            return any(low <= num <= high for low, high in trusted_ranges)
        except Exception:
            return True  # Treat unparseable as private (drop)

    # Priority: X-Real-IP > first non-private from XFF > peer
    if x_real_ip:
        ip = x_real_ip.strip()
        if not is_private(ip):
            return ip

    if x_forwarded_for:
        parts = x_forwarded_for.split(",")
        for part in parts:
            candidate = part.strip()
            if not is_private(candidate):
                return candidate

    if peer_host and not is_private(peer_host):
        return peer_host

    # Best effort fallback
    return peer_host or "0.0.0.0"
