"""JWT access-token issuance.

Keep this and the signing secret on a trusted host, never on an untrusted client.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import jwt

from secure_mcp_gateway.config import ConfigError, ServerSettings


def generate_access_token(
    settings: ServerSettings,
    client_id: str,
    scopes: Sequence[str],
    expiration_minutes: int | None = None,
    *,
    now: datetime | None = None,
) -> str:
    """Return a signed JWT for ``client_id`` with ``scopes``, audience-bound to the server."""
    if not settings.jwt_secret:
        raise ConfigError("JWT_SECRET is required to issue tokens")
    if not client_id:
        raise ValueError("client_id must not be empty")
    minutes = settings.jwt_expiration_minutes if expiration_minutes is None else expiration_minutes
    if minutes <= 0:
        raise ValueError("expiration_minutes must be positive")

    issued_at = now or datetime.now(UTC)
    payload = {
        "sub": client_id,
        "iss": settings.jwt_issuer,
        "aud": settings.server_url,
        "scope": " ".join(scopes),
        "iat": issued_at,
        "nbf": issued_at,
        "exp": issued_at + timedelta(minutes=minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
