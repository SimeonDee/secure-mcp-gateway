"""Server tests that go through FastMCP's registry: names, schemas and validation included."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
from typing import Any

import pytest
import requests
from mcp.server.auth.provider import AccessToken
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from secure_mcp_gateway import __version__
from secure_mcp_gateway.config import ServerSettings
from secure_mcp_gateway.server import REQUEST_TIMEOUT_SECONDS, SERVER_NAME, build_server

Authenticate = Callable[[list[str]], AccessToken]

EXPECTED_TOOLS = {
    "add",
    "multiply",
    "get_server_time",
    "get_fake_api_posts",
    "get_currency_rate",
    "convert_currency",
    "get_user_profile",
    "create_record",
}


@pytest.fixture
def app(api_key_settings: ServerSettings) -> FastMCP:
    return build_server(api_key_settings)


async def call(app: FastMCP, name: str, arguments: dict[str, Any] | None = None) -> Any:
    """Call a registered tool and return its structured result."""
    result = await app.call_tool(name, arguments or {})
    assert isinstance(result, tuple)
    _, structured = result
    assert isinstance(structured, dict)
    return structured.get("result", structured)


# --- Registration ------------------------------------------------------------


async def test_registers_tools_resources_and_prompts(app: FastMCP) -> None:
    assert {t.name for t in await app.list_tools()} == EXPECTED_TOOLS
    assert [str(r.uri) for r in await app.list_resources()] == ["config://server"]
    assert [p.name for p in await app.list_prompts()] == ["summarize"]


async def test_tool_schema_comes_from_signature_and_docstring(app: FastMCP) -> None:
    tools = {t.name: t for t in await app.list_tools()}
    assert tools["add"].description == "Add two numbers."
    assert tools["create_record"].inputSchema["required"] == ["name", "value"]


def test_auth_is_configured(app: FastMCP) -> None:
    assert app.settings.auth is not None
    assert app.settings.auth.required_scopes == ["mcp:read"]
    assert app.settings.auth.validate_token_resource is True


def test_each_call_builds_an_independent_server(api_key_settings: ServerSettings) -> None:
    assert build_server(api_key_settings) is not build_server(api_key_settings)


# --- Tools -------------------------------------------------------------------


async def test_math_tools(app: FastMCP) -> None:
    assert await call(app, "add", {"a": 25, "b": 15}) == 40
    assert await call(app, "multiply", {"a": 2.5, "b": 4}) == 10


async def test_invalid_arguments_are_rejected(app: FastMCP) -> None:
    with pytest.raises(ToolError):
        await call(app, "add", {"a": "not-a-number", "b": 1})


async def test_server_time_is_utc_iso(app: FastMCP) -> None:
    result = await call(app, "get_server_time")
    assert result["timezone"] == "UTC"
    assert datetime.fromisoformat(result["timestamp"]).utcoffset() is not None


async def test_user_profile_returns_identity(app: FastMCP, authenticate: Authenticate) -> None:
    authenticate(["mcp:read"])
    assert await call(app, "get_user_profile") == {
        "client_id": "tester",
        "scopes": ["mcp:read"],
        "authenticated": True,
    }


async def test_user_profile_requires_authentication(app: FastMCP) -> None:
    with pytest.raises(ToolError, match="Authentication required"):
        await call(app, "get_user_profile")


async def test_create_record_with_write_scope(app: FastMCP, authenticate: Authenticate) -> None:
    authenticate(["mcp:read", "mcp:write"])
    assert await call(app, "create_record", {"name": "n", "value": "v"}) == {
        "status": "simulated",
        "name": "n",
        "value": "v",
        "created_by": "tester",
    }


async def test_create_record_denied_without_write_scope(
    app: FastMCP, authenticate: Authenticate
) -> None:
    authenticate(["mcp:read"])
    with pytest.raises(ToolError, match="mcp:write"):
        await call(app, "create_record", {"name": "n", "value": "v"})


async def test_create_record_denied_without_authentication(app: FastMCP) -> None:
    with pytest.raises(ToolError, match="Authentication required"):
        await call(app, "create_record", {"name": "n", "value": "v"})


# --- Currency tools ----------------------------------------------------------

RATE_BASE_URL = "https://api.frankfurter.dev/v2/rate"


class FakeResponse:
    """Minimal stand-in for ``requests.Response``."""

    def __init__(self, payload: Any = None, status_code: int = 200) -> None:
        self.payload = payload
        self.status_code = status_code
        self.text = "upstream error body"

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} Error", response=self)

    def json(self) -> Any:
        return self.payload


@pytest.fixture
def fake_get(monkeypatch: pytest.MonkeyPatch) -> Callable[..., list[str]]:
    """Patch ``requests.get`` used by the server; return the list of requested URLs."""

    def _install(response: FakeResponse | None = None, error: Exception | None = None) -> list[str]:
        urls: list[str] = []

        def _get(url: str, timeout: float | None = None) -> FakeResponse:
            assert timeout == REQUEST_TIMEOUT_SECONDS, "outbound requests must time out"
            urls.append(url)
            if error is not None:
                raise error
            assert response is not None
            return response

        monkeypatch.setattr(requests, "get", _get)
        return urls

    return _install


async def test_currency_rate_builds_url_and_returns_data(
    app: FastMCP, fake_get: Callable[..., list[str]]
) -> None:
    payload = {"date": "2024-05-15", "base": "EUR", "quote": "CHF", "rate": 0.98}
    urls = fake_get(FakeResponse(payload))
    result = await call(
        app,
        "get_currency_rate",
        {"source_currency": "eur", "destination_currency": "chf", "the_date": "2024-05-15"},
    )
    expected_url = f"{RATE_BASE_URL}/eur/chf?from=2024-05-15"
    assert urls == [expected_url]
    assert result == {"url": expected_url, "data": payload}


async def test_currency_rate_defaults_to_ngn_usd_today(
    app: FastMCP, fake_get: Callable[..., list[str]]
) -> None:
    urls = fake_get(FakeResponse({"rate": 0.0006}))
    result = await call(app, "get_currency_rate")
    expected_url = f"{RATE_BASE_URL}/ngn/usd?from={date.today().isoformat()}"
    assert urls == [expected_url]
    assert result["data"] == {"rate": 0.0006}


async def test_currency_rate_reports_http_error(
    app: FastMCP, fake_get: Callable[..., list[str]]
) -> None:
    fake_get(FakeResponse(status_code=404))
    result = await call(app, "get_currency_rate", {"source_currency": "xxx"})
    assert result == {
        "status": "http-error",
        "status_code": 404,
        "message": "upstream error body",
    }


async def test_currency_rate_reports_network_error(
    app: FastMCP, fake_get: Callable[..., list[str]]
) -> None:
    fake_get(error=requests.ConnectionError("connection refused"))
    result = await call(app, "get_currency_rate")
    assert result == {"status": "error", "message": "connection refused"}


async def test_currency_rate_rejects_invalid_date(
    app: FastMCP, fake_get: Callable[..., list[str]]
) -> None:
    urls = fake_get(FakeResponse({}))
    with pytest.raises(ToolError):
        await call(app, "get_currency_rate", {"the_date": "not-a-date"})
    assert urls == []


async def test_convert_currency_multiplies_and_rounds(app: FastMCP) -> None:
    result = await call(
        app,
        "convert_currency",
        {
            "base_currency": "EUR",
            "quote_currency": "CHF",
            "conversion_rate": 0.98123,
            "amount": 200,
            "the_date": "2024-05-15",
        },
    )
    assert result == {
        "date": "2024-05-15",
        "from": "EUR",
        "to": "CHF",
        "rate": 0.98123,
        "amount": 200,
        "converted_amount": 196.25,
    }


async def test_convert_currency_defaults(app: FastMCP) -> None:
    result = await call(app, "convert_currency")
    assert result == {
        "date": date.today().isoformat(),
        "from": None,
        "to": None,
        "rate": 0.0,
        "amount": 0.0,
        "converted_amount": 0.0,
    }


async def test_convert_currency_rejects_non_numeric_amount(app: FastMCP) -> None:
    with pytest.raises(ToolError):
        await call(app, "convert_currency", {"conversion_rate": 1.5, "amount": "lots"})


async def test_http_error_without_response_is_reported(
    app: FastMCP, fake_get: Callable[..., list[str]]
) -> None:
    fake_get(error=requests.HTTPError("bad gateway"))
    result = await call(app, "get_currency_rate")
    assert result == {"status": "http-error", "message": "bad gateway"}


# --- Resources and prompts ---------------------------------------------------


async def test_server_configuration_resource(app: FastMCP) -> None:
    contents = list(await app.read_resource("config://server"))
    assert [c.content for c in contents] == [f"{SERVER_NAME} v{__version__}"]


async def test_summarize_prompt(app: FastMCP) -> None:
    result = await app.get_prompt("summarize", {"text": "hello"})
    assert len(result.messages) == 1
    content = result.messages[0].content
    assert content.type == "text"
    assert content.text.endswith("hello")
