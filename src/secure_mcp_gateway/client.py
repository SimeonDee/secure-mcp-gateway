"""Reusable authenticated MCP client over Streamable HTTP.

One session is opened per ``async with`` block and reused for every call:

    async with AuthenticatedMCPClient(url, token) as client:
        tools = await client.list_tools()
"""

from __future__ import annotations

from contextlib import AsyncExitStack
from types import TracebackType
from typing import Any, Self

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.types import (
    ContentBlock,
    GetPromptResult,
    ListPromptsResult,
    ListResourcesResult,
    ReadResourceResult,
    Tool,
)
from pydantic import AnyUrl

# Match the SDK defaults: 30s connect/write/pool, 5min read for long-lived streams.
HTTP_TIMEOUT = httpx.Timeout(30.0, read=300.0)


class MCPToolError(RuntimeError):
    """Raised when the server reports a tool execution error."""


class AuthenticatedMCPClient:
    """MCP client that authenticates with a bearer token."""

    def __init__(self, server_url: str, token: str) -> None:
        if not token:
            raise ValueError("Authentication token is required")
        self.server_url = server_url
        self._headers = {"Authorization": f"Bearer {token}"}
        self._stack: AsyncExitStack | None = None
        self._session: ClientSession | None = None

    def __repr__(self) -> str:
        return f"AuthenticatedMCPClient(server_url={self.server_url!r})"

    async def __aenter__(self) -> Self:
        stack = AsyncExitStack()
        try:
            http_client: httpx.AsyncClient = await stack.enter_async_context(
                httpx.AsyncClient(headers=self._headers, timeout=HTTP_TIMEOUT)
            )
            read, write, _ = await stack.enter_async_context(
                streamable_http_client(self.server_url, http_client=http_client)
            )
            session = await stack.enter_async_context(ClientSession(read, write))
            await session.initialize()
        except BaseException:
            await stack.aclose()
            raise
        self._stack, self._session = stack, session
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        stack, self._stack, self._session = self._stack, None, None
        if stack is not None:
            await stack.aclose()

    @property
    def session(self) -> ClientSession:
        """The active session; raises if used outside ``async with``."""
        if self._session is None:
            raise RuntimeError("Client is not connected; use 'async with'")
        return self._session

    async def list_tools(self) -> list[Tool]:
        """Return the tools the server exposes."""
        return (await self.session.list_tools()).tools

    async def call_tool(
        self, tool_name: str, arguments: dict[str, Any] | None = None
    ) -> list[ContentBlock]:
        """Call ``tool_name``; raise ``MCPToolError`` if the server reports an error."""
        result = await self.session.call_tool(name=tool_name, arguments=arguments or {})
        if result.isError:
            raise MCPToolError(str(result.content))
        return result.content

    async def list_resources(self) -> ListResourcesResult:
        """Return the resources the server exposes."""
        return await self.session.list_resources()

    async def read_resource(self, uri: str) -> ReadResourceResult:
        """Read the resource at ``uri``."""
        return await self.session.read_resource(AnyUrl(uri))

    async def list_prompts(self) -> ListPromptsResult:
        """Return the prompts the server exposes."""
        return await self.session.list_prompts()

    async def get_prompt(
        self, name: str, arguments: dict[str, str] | None = None
    ) -> GetPromptResult:
        """Render prompt ``name`` with ``arguments``."""
        return await self.session.get_prompt(name=name, arguments=arguments or {})
