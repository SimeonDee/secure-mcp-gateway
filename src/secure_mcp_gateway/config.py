"""Typed, validated settings loaded from environment variables.

All configuration flows through this module. Settings are immutable and validated
once at load time so misconfiguration fails fast instead of at request time.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal, cast
from urllib.parse import urlparse

AuthType = Literal["api_key", "jwt"]

AUTH_TYPES: frozenset[str] = frozenset({"api_key", "jwt"})
# Only symmetric HMAC algorithms are supported in the MVP (shared secret).
# RFC 7518 §3.2: the key must be at least as long as the hash output.
JWT_ALGORITHMS: dict[str, int] = {"HS256": 32, "HS384": 48, "HS512": 64}
MIN_SECRET_LENGTH = 32

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000
DEFAULT_SERVER_URL = "http://127.0.0.1:8000/mcp"
DEFAULT_JWT_ISSUER = "secure-mcp-gateway"
DEFAULT_JWT_ALGORITHM = "HS256"
DEFAULT_JWT_EXPIRATION_MINUTES = 60
DEFAULT_CLIENT_ID = "python-client"


class ConfigError(ValueError):
    """Raised when required configuration is missing or invalid."""


def _get(env: Mapping[str, str], key: str, default: str | None = None) -> str | None:
    value = env.get(key, default)
    if value is None:
        return None
    value = value.strip()
    return value or default


def _require(env: Mapping[str, str], key: str) -> str:
    value = _get(env, key)
    if not value:
        raise ConfigError(f"{key} is required")
    return value


def _int(env: Mapping[str, str], key: str, default: int, *, minimum: int, maximum: int) -> int:
    raw = _get(env, key)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError(f"{key} must be an integer, got {raw!r}") from exc
    if not minimum <= value <= maximum:
        raise ConfigError(f"{key} must be between {minimum} and {maximum}, got {value}")
    return value


def _url(env: Mapping[str, str], key: str, default: str) -> str:
    value = _get(env, key, default) or default
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ConfigError(f"{key} must be an absolute http(s) URL, got {value!r}")
    return value


def _secret(env: Mapping[str, str], key: str, min_length: int = MIN_SECRET_LENGTH) -> str:
    value = _require(env, key)
    if len(value.encode()) < min_length:
        raise ConfigError(f"{key} must be at least {min_length} characters")
    return value


def _auth_type(env: Mapping[str, str]) -> AuthType:
    value = _get(env, "AUTH_TYPE", "api_key") or "api_key"
    if value not in AUTH_TYPES:
        raise ConfigError(f"AUTH_TYPE must be one of {sorted(AUTH_TYPES)}, got {value!r}")
    return cast(AuthType, value)


@dataclass(frozen=True, slots=True)
class ServerSettings:
    """Settings for the MCP server and the JWT issuer."""

    host: str
    port: int
    server_url: str
    auth_type: AuthType
    api_key: str | None
    jwt_secret: str | None
    jwt_algorithm: str
    jwt_issuer: str
    jwt_expiration_minutes: int
    client_id: str

    def __repr__(self) -> str:
        # Never expose secrets in logs or tracebacks.
        return (
            f"ServerSettings(host={self.host!r}, port={self.port}, "
            f"server_url={self.server_url!r}, auth_type={self.auth_type!r})"
        )

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> ServerSettings:
        """Build and validate settings from ``env`` (defaults to ``os.environ``)."""
        env = os.environ if env is None else env
        auth_type = _auth_type(env)

        algorithm = _get(env, "JWT_ALGORITHM", DEFAULT_JWT_ALGORITHM) or DEFAULT_JWT_ALGORITHM
        if algorithm not in JWT_ALGORITHMS:
            raise ConfigError(
                f"JWT_ALGORITHM must be one of {sorted(JWT_ALGORITHMS)}, got {algorithm!r}"
            )

        return cls(
            host=_get(env, "MCP_HOST", DEFAULT_HOST) or DEFAULT_HOST,
            port=_int(env, "MCP_PORT", DEFAULT_PORT, minimum=1, maximum=65535),
            server_url=_url(env, "MCP_SERVER_URL", DEFAULT_SERVER_URL),
            auth_type=auth_type,
            api_key=_secret(env, "MCP_API_KEY") if auth_type == "api_key" else None,
            # The secret is optional in api_key mode but validated whenever present,
            # so token issuance works independently of the server's auth mode.
            jwt_secret=(
                _secret(env, "JWT_SECRET", JWT_ALGORITHMS[algorithm])
                if auth_type == "jwt" or _get(env, "JWT_SECRET")
                else None
            ),
            jwt_algorithm=algorithm,
            jwt_issuer=_get(env, "JWT_ISSUER", DEFAULT_JWT_ISSUER) or DEFAULT_JWT_ISSUER,
            jwt_expiration_minutes=_int(
                env,
                "JWT_EXPIRATION_MINUTES",
                DEFAULT_JWT_EXPIRATION_MINUTES,
                minimum=1,
                maximum=24 * 60,
            ),
            client_id=_get(env, "MCP_CLIENT_ID", DEFAULT_CLIENT_ID) or DEFAULT_CLIENT_ID,
        )


@dataclass(frozen=True, slots=True)
class ClientSettings:
    """Settings for an MCP client: where to connect and which bearer token to send."""

    server_url: str
    token: str

    def __repr__(self) -> str:
        return f"ClientSettings(server_url={self.server_url!r})"

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> ClientSettings:
        """Build settings; the token is ``MCP_ACCESS_TOKEN`` (jwt) or ``MCP_API_KEY``."""
        env = os.environ if env is None else env
        token_var = "MCP_ACCESS_TOKEN" if _auth_type(env) == "jwt" else "MCP_API_KEY"
        return cls(
            server_url=_url(env, "MCP_SERVER_URL", DEFAULT_SERVER_URL),
            token=_require(env, token_var),
        )
