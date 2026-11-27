from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest

from secure_mcp_gateway.auth import API_KEY_CLIENT_ID, MCPTokenVerifier
from secure_mcp_gateway.config import ConfigError, ServerSettings
from secure_mcp_gateway.tokens import generate_access_token
from tests.conftest import API_KEY, JWT_SECRET, SERVER_URL


def _encode(claims: dict[str, Any], secret: str = JWT_SECRET, algorithm: str = "HS256") -> str:
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": "agent-1",
        "iss": "test-issuer",
        "aud": SERVER_URL,
        "scope": "mcp:read",
        "iat": now,
        "exp": now + timedelta(minutes=5),
    }
    payload.update(claims)
    return jwt.encode({k: v for k, v in payload.items() if v is not None}, secret, algorithm)


# --- API key -----------------------------------------------------------------


async def test_valid_api_key_is_accepted(api_key_settings: ServerSettings) -> None:
    token = await MCPTokenVerifier(api_key_settings).verify_token(API_KEY)
    assert token is not None
    assert token.client_id == API_KEY_CLIENT_ID
    assert token.scopes == ["mcp:read", "mcp:write"]
    assert token.resource == SERVER_URL


@pytest.mark.parametrize("candidate", ["", "wrong-key", API_KEY + "x", API_KEY[:-1]])
async def test_invalid_or_missing_api_key_is_rejected(
    api_key_settings: ServerSettings, candidate: str
) -> None:
    assert await MCPTokenVerifier(api_key_settings).verify_token(candidate) is None


async def test_jwt_is_rejected_in_api_key_mode(api_key_settings: ServerSettings) -> None:
    token = generate_access_token(api_key_settings, "agent", ["mcp:read"])
    assert await MCPTokenVerifier(api_key_settings).verify_token(token) is None


def test_verifier_requires_secret_for_mode(api_key_settings: ServerSettings) -> None:
    with pytest.raises(ConfigError, match="MCP_API_KEY"):
        MCPTokenVerifier(replace(api_key_settings, api_key=None))
    with pytest.raises(ConfigError, match="JWT_SECRET"):
        MCPTokenVerifier(replace(api_key_settings, auth_type="jwt", jwt_secret=None))


# --- JWT ---------------------------------------------------------------------


async def test_valid_jwt_is_accepted(jwt_settings: ServerSettings) -> None:
    token = await MCPTokenVerifier(jwt_settings).verify_token(
        _encode({"scope": "mcp:read mcp:write"})
    )
    assert token is not None
    assert token.client_id == "agent-1"
    assert token.subject == "agent-1"
    assert token.scopes == ["mcp:read", "mcp:write"]
    assert token.resource == SERVER_URL
    assert token.expires_at is not None


async def test_missing_scope_claim_yields_no_scopes(jwt_settings: ServerSettings) -> None:
    token = await MCPTokenVerifier(jwt_settings).verify_token(_encode({"scope": None}))
    assert token is not None
    assert token.scopes == []


@pytest.mark.parametrize(
    "token",
    [
        pytest.param(_encode({"exp": datetime.now(UTC) - timedelta(seconds=1)}), id="expired"),
        pytest.param(
            _encode({"nbf": datetime.now(UTC) + timedelta(minutes=5)}), id="not-yet-valid"
        ),
        pytest.param(_encode({}, secret="x" * 48), id="wrong-signature"),
        pytest.param(_encode({}, algorithm="HS512"), id="wrong-algorithm"),
        pytest.param(_encode({"iss": "someone-else"}), id="wrong-issuer"),
        pytest.param(_encode({"aud": "http://other/mcp"}), id="wrong-audience"),
        pytest.param(_encode({"exp": None}), id="missing-exp"),
        pytest.param(_encode({"iat": None}), id="missing-iat"),
        pytest.param(_encode({"sub": None}), id="missing-sub"),
        pytest.param(_encode({"iss": None}), id="missing-iss"),
        pytest.param(_encode({"aud": None}), id="missing-aud"),
        pytest.param(_encode({"scope": ["mcp:read"]}), id="non-string-scope"),
        pytest.param(_encode({"sub": ""}), id="empty-sub"),
        pytest.param("not-a-jwt", id="garbage"),
        pytest.param("", id="empty"),
    ],
)
async def test_invalid_jwt_is_rejected(jwt_settings: ServerSettings, token: str) -> None:
    assert await MCPTokenVerifier(jwt_settings).verify_token(token) is None


async def test_unsigned_jwt_is_rejected(jwt_settings: ServerSettings) -> None:
    unsigned = jwt.encode(
        {"sub": "a", "iss": "test-issuer", "aud": SERVER_URL, "iat": 0, "exp": 2**31},
        key="",
        algorithm="none",
    )
    assert await MCPTokenVerifier(jwt_settings).verify_token(unsigned) is None


async def test_api_key_is_rejected_in_jwt_mode(jwt_settings: ServerSettings) -> None:
    assert await MCPTokenVerifier(jwt_settings).verify_token(API_KEY) is None


async def test_configured_algorithm_is_honoured(jwt_settings: ServerSettings) -> None:
    settings = replace(jwt_settings, jwt_algorithm="HS512")
    verifier = MCPTokenVerifier(settings)
    assert await verifier.verify_token(_encode({}, algorithm="HS512")) is not None
    assert await verifier.verify_token(_encode({}, algorithm="HS256")) is None
