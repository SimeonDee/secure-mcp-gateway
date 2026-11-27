"""Bearer-token verification for the MCP server (API key or JWT)."""

from __future__ import annotations

import logging
import secrets

import jwt
from mcp.server.auth.provider import AccessToken

from secure_mcp_gateway.config import ConfigError, ServerSettings

logger = logging.getLogger(__name__)

SCOPE_READ = "mcp:read"
SCOPE_WRITE = "mcp:write"
API_KEY_CLIENT_ID = "api-key-client"
API_KEY_SCOPES: tuple[str, ...] = (SCOPE_READ, SCOPE_WRITE)
REQUIRED_JWT_CLAIMS: tuple[str, ...] = ("exp", "iat", "sub", "iss", "aud")


class MCPTokenVerifier:
    """Verifies bearer tokens; implements the MCP SDK ``TokenVerifier`` protocol.

    Every returned ``AccessToken`` carries ``resource=server_url`` so the SDK can
    enforce that the token was issued for this server (RFC 8707).
    """

    def __init__(self, settings: ServerSettings) -> None:
        if settings.auth_type == "api_key" and not settings.api_key:
            raise ConfigError("MCP_API_KEY is required when AUTH_TYPE=api_key")
        if settings.auth_type == "jwt" and not settings.jwt_secret:
            raise ConfigError("JWT_SECRET is required when AUTH_TYPE=jwt")
        self._settings = settings

    async def verify_token(self, token: str) -> AccessToken | None:
        """Return access info for a valid token, otherwise ``None`` (→ HTTP 401)."""
        if not token:
            return None
        if self._settings.auth_type == "api_key":
            return self._verify_api_key(token)
        return self._verify_jwt(token)

    def _verify_api_key(self, token: str) -> AccessToken | None:
        expected = self._settings.api_key
        if expected is None or not secrets.compare_digest(token.encode(), expected.encode()):
            logger.info("Rejected API key")
            return None
        return AccessToken(
            token=token,
            client_id=API_KEY_CLIENT_ID,
            scopes=list(API_KEY_SCOPES),
            expires_at=None,
            resource=self._settings.server_url,
        )

    def _verify_jwt(self, token: str) -> AccessToken | None:
        secret = self._settings.jwt_secret
        if secret is None:
            return None
        try:
            payload = jwt.decode(
                token,
                secret,
                algorithms=[self._settings.jwt_algorithm],
                audience=self._settings.server_url,
                issuer=self._settings.jwt_issuer,
                options={"require": list(REQUIRED_JWT_CLAIMS)},
            )
        except jwt.InvalidTokenError as exc:
            logger.info("Rejected JWT: %s", type(exc).__name__)
            return None

        scope = payload.get("scope", "")
        subject = payload.get("sub")
        if not isinstance(scope, str) or not isinstance(subject, str) or not subject:
            logger.info("Rejected JWT: malformed sub/scope claim")
            return None

        return AccessToken(
            token=token,
            client_id=subject,
            scopes=scope.split(),
            expires_at=int(payload["exp"]),
            resource=self._settings.server_url,
            subject=subject,
        )
