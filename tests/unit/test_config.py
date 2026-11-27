from __future__ import annotations

import pytest

from secure_mcp_gateway.config import ClientSettings, ConfigError, ServerSettings
from tests.conftest import API_KEY, JWT_SECRET, SERVER_URL, make_env


def test_api_key_mode_loads_defaults_and_values() -> None:
    settings = ServerSettings.from_env(make_env())
    assert settings.auth_type == "api_key"
    assert settings.api_key == API_KEY
    assert settings.port == 8000
    assert settings.server_url == SERVER_URL
    assert settings.jwt_secret == JWT_SECRET  # optional in api_key mode, kept when set


def test_defaults_apply_when_optional_vars_missing() -> None:
    settings = ServerSettings.from_env({"MCP_API_KEY": API_KEY})
    assert settings.host == "127.0.0.1"
    assert settings.auth_type == "api_key"
    assert settings.jwt_secret is None
    assert settings.jwt_algorithm == "HS256"
    assert settings.jwt_issuer == "secure-mcp-gateway"


def test_jwt_mode_does_not_require_api_key() -> None:
    settings = ServerSettings.from_env(make_env(AUTH_TYPE="jwt", MCP_API_KEY=""))
    assert settings.auth_type == "jwt"
    assert settings.api_key is None


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"AUTH_TYPE": "basic"}, "AUTH_TYPE"),
        ({"MCP_API_KEY": ""}, "MCP_API_KEY is required"),
        ({"MCP_API_KEY": "short"}, "at least 32"),
        ({"AUTH_TYPE": "jwt", "JWT_SECRET": ""}, "JWT_SECRET is required"),
        ({"AUTH_TYPE": "jwt", "JWT_SECRET": "short"}, "at least 32"),
        ({"JWT_ALGORITHM": "HS512", "JWT_SECRET": "s" * 48}, "at least 64"),
        ({"JWT_ALGORITHM": "none"}, "JWT_ALGORITHM"),
        ({"JWT_ALGORITHM": "RS256"}, "JWT_ALGORITHM"),
        ({"MCP_PORT": "abc"}, "integer"),
        ({"MCP_PORT": "70000"}, "between"),
        ({"JWT_EXPIRATION_MINUTES": "0"}, "between"),
        ({"MCP_SERVER_URL": "not-a-url"}, "absolute http"),
        ({"MCP_SERVER_URL": "ftp://host/mcp"}, "absolute http"),
    ],
)
def test_invalid_config_fails_fast(overrides: dict[str, str], message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        ServerSettings.from_env(make_env(**overrides))


def test_repr_hides_secrets() -> None:
    text = repr(ServerSettings.from_env(make_env()))
    assert API_KEY not in text
    assert JWT_SECRET not in text


def test_client_settings_use_api_key_by_default() -> None:
    settings = ClientSettings.from_env(make_env())
    assert settings.token == API_KEY
    assert API_KEY not in repr(settings)


def test_client_settings_use_access_token_in_jwt_mode() -> None:
    settings = ClientSettings.from_env(make_env(AUTH_TYPE="jwt", MCP_ACCESS_TOKEN="abc.def.ghi"))
    assert settings.token == "abc.def.ghi"


def test_client_settings_require_token() -> None:
    with pytest.raises(ConfigError, match="MCP_ACCESS_TOKEN"):
        ClientSettings.from_env(make_env(AUTH_TYPE="jwt"))
