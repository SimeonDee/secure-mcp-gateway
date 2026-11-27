"""Cryptographically secure secret generation for API keys and JWT signing keys."""

from __future__ import annotations

import secrets
import string

from secure_mcp_gateway.config import MIN_SECRET_LENGTH

# URL-safe and .env-safe: no quotes, spaces, '#', '$' or '=' to escape.
ALPHABET = string.ascii_letters + string.digits + "-_"
DEFAULT_LENGTH = 64
MAX_LENGTH = 1024


def generate_secret(length: int = DEFAULT_LENGTH) -> str:
    """Return a random secret of exactly ``length`` characters from ``ALPHABET``."""
    if not MIN_SECRET_LENGTH <= length <= MAX_LENGTH:
        raise ValueError(f"length must be between {MIN_SECRET_LENGTH} and {MAX_LENGTH}")
    return "".join(secrets.choice(ALPHABET) for _ in range(length))
