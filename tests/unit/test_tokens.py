from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime

import jwt
import pytest

from secure_mcp_gateway.auth import MCPTokenVerifier
from secure_mcp_gateway.config import ConfigError, ServerSettings
from secure_mcp_gateway.tokens import generate_access_token
from tests.conftest import JWT_SECRET, SERVER_URL


def test_token_contains_expected_claims(jwt_settings: ServerSettings) -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    token = generate_access_token(jwt_settings, "agent", ["mcp:read", "mcp:write"], 10, now=now)
    claims = jwt.decode(
        token,
        JWT_SECRET,
        algorithms=["HS256"],
        audience=SERVER_URL,
        options={"verify_exp": False, "verify_nbf": False, "verify_iat": False},
    )
    assert claims["sub"] == "agent"
    assert claims["iss"] == "test-issuer"
    assert claims["aud"] == SERVER_URL
    assert claims["scope"] == "mcp:read mcp:write"
    assert claims["exp"] - claims["iat"] == 600
    assert claims["nbf"] == claims["iat"]


def test_default_expiration_comes_from_settings(jwt_settings: ServerSettings) -> None:
    token = generate_access_token(jwt_settings, "agent", [])
    claims = jwt.decode(token, options={"verify_signature": False})
    assert claims["exp"] - claims["iat"] == jwt_settings.jwt_expiration_minutes * 60


async def test_issued_token_round_trips_through_verifier(jwt_settings: ServerSettings) -> None:
    for algorithm in ("HS256", "HS384", "HS512"):
        settings = replace(jwt_settings, jwt_algorithm=algorithm)
        token = generate_access_token(settings, "agent", ["mcp:read"])
        access = await MCPTokenVerifier(settings).verify_token(token)
        assert access is not None
        assert access.client_id == "agent"


def test_requires_secret(api_key_settings: ServerSettings) -> None:
    with pytest.raises(ConfigError, match="JWT_SECRET"):
        generate_access_token(replace(api_key_settings, jwt_secret=None), "agent", [])


@pytest.mark.parametrize(("client_id", "minutes"), [("", 10), ("agent", 0), ("agent", -1)])
def test_rejects_invalid_arguments(
    jwt_settings: ServerSettings, client_id: str, minutes: int
) -> None:
    with pytest.raises(ValueError, match="must"):
        generate_access_token(jwt_settings, client_id, [], minutes)
