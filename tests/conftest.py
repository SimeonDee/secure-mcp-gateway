"""Shared fixtures. Tests never read the real ``.env``; all settings are built here."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from mcp.server.auth.provider import AccessToken

from secure_mcp_gateway.config import ServerSettings

API_KEY = "k" * 48
JWT_SECRET = "s" * 64
SERVER_URL = "http://127.0.0.1:8000/mcp"


def make_env(**overrides: str) -> dict[str, str]:
    """Return a valid environment mapping with ``overrides`` applied."""
    env = {
        "MCP_HOST": "127.0.0.1",
        "MCP_PORT": "8000",
        "MCP_SERVER_URL": SERVER_URL,
        "AUTH_TYPE": "api_key",
        "MCP_API_KEY": API_KEY,
        "JWT_SECRET": JWT_SECRET,
        "JWT_ALGORITHM": "HS256",
        "JWT_ISSUER": "test-issuer",
        "JWT_EXPIRATION_MINUTES": "60",
        "MCP_CLIENT_ID": "test-client",
    }
    env.update(overrides)
    return env


@pytest.fixture
def api_key_settings() -> ServerSettings:
    return ServerSettings.from_env(make_env())


@pytest.fixture
def jwt_settings() -> ServerSettings:
    return ServerSettings.from_env(make_env(AUTH_TYPE="jwt"))


@pytest.fixture
def authenticate(monkeypatch: pytest.MonkeyPatch) -> Callable[[list[str]], AccessToken]:
    """Make the current request appear authenticated with the given scopes."""
    from secure_mcp_gateway import server

    def _set(scopes: list[str]) -> AccessToken:
        token = AccessToken(token="t", client_id="tester", scopes=scopes)
        monkeypatch.setattr(server, "get_access_token", lambda: token)
        return token

    return _set
