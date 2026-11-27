"""CLI entry-point tests. ``load_dotenv`` is disabled so the real ``.env`` is never read."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock

import jwt
import pytest

from secure_mcp_gateway import cli, main
from secure_mcp_gateway.auth import MCPTokenVerifier
from secure_mcp_gateway.config import ServerSettings
from tests.conftest import API_KEY, make_env


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "load_dotenv", lambda *_args, **_kwargs: None)
    for key in make_env() | {"MCP_ACCESS_TOKEN": ""}:
        monkeypatch.delenv(key, raising=False)


def _set_env(monkeypatch: pytest.MonkeyPatch, **overrides: str) -> None:
    for key, value in make_env(**overrides).items():
        monkeypatch.setenv(key, value)


def test_issue_token_prints_jwt(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _set_env(monkeypatch, AUTH_TYPE="jwt")
    cli.issue_token(["--client-id", "agent", "--scopes", "mcp:read", "--minutes", "5"])
    claims = jwt.decode(capsys.readouterr().out.strip(), options={"verify_signature": False})
    assert claims["sub"] == "agent"
    assert claims["scope"] == "mcp:read"


def test_issue_token_defaults_client_id(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _set_env(monkeypatch)
    cli.issue_token([])
    claims = jwt.decode(capsys.readouterr().out.strip(), options={"verify_signature": False})
    assert claims["sub"] == "test-client"
    assert claims["scope"] == "mcp:read mcp:write"


def test_issue_token_exits_without_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_env(monkeypatch, JWT_SECRET="")
    with pytest.raises(SystemExit, match="JWT_SECRET"):
        cli.issue_token([])


def test_run_server_builds_and_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_env(monkeypatch)
    app = MagicMock()
    monkeypatch.setattr(cli, "build_server", MagicMock(return_value=app))
    main()
    app.run.assert_called_once_with(transport="streamable-http")


def test_run_server_exits_on_bad_config(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_env(monkeypatch, AUTH_TYPE="oauth")
    with pytest.raises(SystemExit, match="Configuration error"):
        cli.run_server()


def test_run_client_exits_without_token(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_env(monkeypatch, MCP_API_KEY="")
    with pytest.raises(SystemExit, match="MCP_API_KEY"):
        cli.run_client()


def test_run_client_runs_demo(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _set_env(monkeypatch)
    tool = MagicMock(description="Add two numbers.")
    tool.name = "add"
    resource = MagicMock(uri="config://server")
    fake = MagicMock()
    fake.__aenter__ = AsyncMock(return_value=fake)
    fake.__aexit__ = AsyncMock(return_value=None)
    fake.list_tools = AsyncMock(return_value=[tool])
    fake.call_tool = AsyncMock(return_value=["ok"])
    fake.list_resources = AsyncMock(return_value=MagicMock(resources=[resource]))
    monkeypatch.setattr(cli, "AuthenticatedMCPClient", MagicMock(return_value=fake))

    cli.run_client()

    out = capsys.readouterr().out
    assert "- add: Add two numbers." in out
    assert "config://server" in out


# --- Auth header helper (.mcp.json headersHelper) -----------------------------


def _headers(capsys: pytest.CaptureFixture[str]) -> dict[str, str]:
    cli.print_auth_headers()
    headers: dict[str, str] = json.loads(capsys.readouterr().out)
    return headers


def test_headers_use_api_key(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _set_env(monkeypatch)
    assert _headers(capsys) == {"Authorization": f"Bearer {API_KEY}"}


def test_headers_use_access_token_in_jwt_mode(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _set_env(monkeypatch, AUTH_TYPE="jwt", MCP_ACCESS_TOKEN="given.jwt.token")
    assert _headers(capsys) == {"Authorization": "Bearer given.jwt.token"}


async def test_headers_mint_verifiable_jwt_when_no_token(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _set_env(monkeypatch, AUTH_TYPE="jwt")
    token = _headers(capsys)["Authorization"].removeprefix("Bearer ")
    settings = ServerSettings.from_env(make_env(AUTH_TYPE="jwt"))
    access = await MCPTokenVerifier(settings).verify_token(token)
    assert access is not None
    assert access.client_id == "test-client"


def test_headers_exit_without_credentials(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _set_env(monkeypatch, MCP_API_KEY="")
    with pytest.raises(SystemExit, match="MCP_API_KEY"):
        cli.print_auth_headers()
    assert capsys.readouterr().out == ""
