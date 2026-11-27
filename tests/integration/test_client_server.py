"""End-to-end: real server on a free localhost port, real client over Streamable HTTP."""

from __future__ import annotations

import asyncio
import socket
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
import pytest
import uvicorn
from mcp.types import TextContent

from secure_mcp_gateway.client import AuthenticatedMCPClient, MCPToolError
from secure_mcp_gateway.config import ServerSettings
from secure_mcp_gateway.server import build_server
from secure_mcp_gateway.tokens import generate_access_token
from tests.conftest import API_KEY, make_env

pytestmark = pytest.mark.integration


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port: int = sock.getsockname()[1]
        return port


@asynccontextmanager
async def running_server(auth_type: str) -> AsyncIterator[ServerSettings]:
    """Run the gateway in-process on a free port for the duration of the block."""
    port = _free_port()
    settings = ServerSettings.from_env(
        make_env(
            AUTH_TYPE=auth_type,
            MCP_PORT=str(port),
            MCP_SERVER_URL=f"http://127.0.0.1:{port}/mcp",
        )
    )
    app = build_server(settings).streamable_http_app()
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="on")
    )
    task = asyncio.create_task(server.serve())
    try:
        for _ in range(100):
            if server.started:
                break
            await asyncio.sleep(0.05)
        else:
            raise RuntimeError("server did not start")
        yield settings
    finally:
        server.should_exit = True
        await task


def _text(content: object) -> str:
    assert isinstance(content, list)
    block = content[0]
    assert isinstance(block, TextContent)
    return block.text


async def test_api_key_end_to_end() -> None:
    async with (
        running_server("api_key") as settings,
        AuthenticatedMCPClient(settings.server_url, API_KEY) as client,
    ):
        names = {tool.name for tool in await client.list_tools()}
        assert {"add", "multiply", "get_user_profile", "create_record"} <= names
        assert _text(await client.call_tool("add", {"a": 25, "b": 15})) == "40.0"
        assert "api-key-client" in _text(await client.call_tool("get_user_profile"))
        assert "simulated" in _text(
            await client.call_tool("create_record", {"name": "n", "value": "v"})
        )
        resource = await client.read_resource("config://server")
        assert resource.contents
        prompt = await client.get_prompt("summarize", {"text": "hello"})
        assert prompt.messages


async def test_jwt_scopes_are_enforced_end_to_end() -> None:
    async with running_server("jwt") as settings:
        read_only = generate_access_token(settings, "reader", ["mcp:read"])
        async with AuthenticatedMCPClient(settings.server_url, read_only) as client:
            assert "reader" in _text(await client.call_tool("get_user_profile"))
            with pytest.raises(MCPToolError, match="mcp:write"):
                await client.call_tool("create_record", {"name": "n", "value": "v"})


@pytest.mark.parametrize("auth_type", ["api_key", "jwt"])
async def test_unauthenticated_requests_get_401(auth_type: str) -> None:
    async with running_server(auth_type) as settings:
        no_scope = generate_access_token(settings, "nobody", []) if auth_type == "jwt" else None
        async with httpx.AsyncClient() as http:
            assert (await http.post(settings.server_url, json={})).status_code == 401
            bad = {"Authorization": "Bearer invalid-token"}
            assert (await http.post(settings.server_url, json={}, headers=bad)).status_code == 401
            if no_scope:
                headers = {"Authorization": f"Bearer {no_scope}"}
                response = await http.post(settings.server_url, json={}, headers=headers)
                assert response.status_code == 403


async def test_token_for_another_server_is_rejected() -> None:
    async with running_server("jwt") as settings:
        other = ServerSettings.from_env(
            make_env(AUTH_TYPE="jwt", MCP_SERVER_URL="http://127.0.0.1:1/mcp")
        )
        token = generate_access_token(other, "agent", ["mcp:read"])
        async with httpx.AsyncClient() as http:
            headers = {"Authorization": f"Bearer {token}"}
            response = await http.post(settings.server_url, json={}, headers=headers)
            assert response.status_code == 401
