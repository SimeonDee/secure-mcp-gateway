"""Client tests with the transport and session faked (no network)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from mcp.types import CallToolResult, ContentBlock, TextContent

from secure_mcp_gateway import client as client_module
from secure_mcp_gateway.client import AuthenticatedMCPClient, MCPToolError

URL = "http://127.0.0.1:8000/mcp"


@pytest.fixture
def fake_session(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Patch the transport and ClientSession; return the session mock."""
    session = MagicMock()
    session.initialize = AsyncMock()
    seen: dict[str, Any] = {}

    @asynccontextmanager
    async def fake_transport(
        url: str, *, http_client: httpx.AsyncClient
    ) -> AsyncIterator[tuple[object, object, object]]:
        seen["url"] = url
        seen["headers"] = dict(http_client.headers)
        yield object(), object(), object()

    @asynccontextmanager
    async def fake_client_session(read: object, write: object) -> AsyncIterator[MagicMock]:
        yield session

    monkeypatch.setattr(client_module, "streamable_http_client", fake_transport)
    monkeypatch.setattr(client_module, "ClientSession", fake_client_session)
    session.seen = seen
    return session


def test_requires_token() -> None:
    with pytest.raises(ValueError, match="token"):
        AuthenticatedMCPClient(URL, "")


def test_repr_hides_token() -> None:
    assert "secret-token" not in repr(AuthenticatedMCPClient(URL, "secret-token"))


async def test_session_unavailable_outside_context() -> None:
    with pytest.raises(RuntimeError, match="not connected"):
        await AuthenticatedMCPClient(URL, "t").list_tools()


async def test_connects_once_with_bearer_header(fake_session: MagicMock) -> None:
    tools, resources, resource, prompts, prompt = (MagicMock() for _ in range(5))
    fake_session.list_tools = AsyncMock(return_value=MagicMock(tools=tools))
    fake_session.list_resources = AsyncMock(return_value=resources)
    fake_session.read_resource = AsyncMock(return_value=resource)
    fake_session.list_prompts = AsyncMock(return_value=prompts)
    fake_session.get_prompt = AsyncMock(return_value=prompt)

    async with AuthenticatedMCPClient(URL, "tok") as client:
        assert await client.list_tools() is tools
        assert await client.list_resources() is resources
        assert await client.read_resource("config://server") is resource
        assert await client.list_prompts() is prompts
        assert await client.get_prompt("summarize", {"text": "x"}) is prompt

    fake_session.initialize.assert_awaited_once()
    assert fake_session.seen["url"] == URL
    assert fake_session.seen["headers"]["authorization"] == "Bearer tok"
    fake_session.get_prompt.assert_awaited_once_with(name="summarize", arguments={"text": "x"})
    with pytest.raises(RuntimeError):
        _ = client.session  # closed after exit


async def test_call_tool_returns_content(fake_session: MagicMock) -> None:
    content: list[ContentBlock] = [TextContent(type="text", text="40")]
    fake_session.call_tool = AsyncMock(return_value=CallToolResult(content=content))
    async with AuthenticatedMCPClient(URL, "tok") as client:
        assert await client.call_tool("add", {"a": 1}) == content
        await client.call_tool("get_server_time")
    fake_session.call_tool.assert_awaited_with(name="get_server_time", arguments={})


async def test_call_tool_raises_on_error(fake_session: MagicMock) -> None:
    error = CallToolResult(content=[TextContent(type="text", text="denied")], isError=True)
    fake_session.call_tool = AsyncMock(return_value=error)
    async with AuthenticatedMCPClient(URL, "tok") as client:
        with pytest.raises(MCPToolError, match="denied"):
            await client.call_tool("create_record")


async def test_failed_initialize_cleans_up(fake_session: MagicMock) -> None:
    fake_session.initialize = AsyncMock(side_effect=ConnectionError("down"))
    client = AuthenticatedMCPClient(URL, "tok")
    with pytest.raises(ConnectionError):
        await client.__aenter__()
    with pytest.raises(RuntimeError):
        _ = client.session
