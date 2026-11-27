"""Command-line entry points: server, demo client, token issuer, secret generator and
auth-header helper.

This is the only module that loads ``.env`` and writes to stdout.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
from collections.abc import Sequence

from dotenv import find_dotenv, load_dotenv

from secure_mcp_gateway.auth import API_KEY_SCOPES
from secure_mcp_gateway.client import AuthenticatedMCPClient
from secure_mcp_gateway.config import ClientSettings, ConfigError, ServerSettings
from secure_mcp_gateway.keygen import DEFAULT_LENGTH, generate_secret
from secure_mcp_gateway.server import build_server
from secure_mcp_gateway.tokens import generate_access_token

logger = logging.getLogger("secure_mcp_gateway")


def _load_env() -> None:
    # Load .env from the working directory; real env vars take precedence.
    load_dotenv(find_dotenv(usecwd=True))
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )


def run_server() -> None:
    """Start the MCP server over Streamable HTTP."""
    _load_env()
    try:
        settings = ServerSettings.from_env()
    except ConfigError as exc:
        sys.exit(f"Configuration error: {exc}")
    logger.info("Starting %s (auth=%s)", settings.server_url, settings.auth_type)
    build_server(settings).run(transport="streamable-http")


async def demo_client(settings: ClientSettings) -> None:
    """List tools, call a few and list resources against ``settings.server_url``."""
    async with AuthenticatedMCPClient(settings.server_url, settings.token) as client:
        print("Available tools:")
        for tool in await client.list_tools():
            print(f"- {tool.name}: {tool.description}")
        print("\nadd(25, 15):", await client.call_tool("add", {"a": 25, "b": 15}))
        print("\nUser profile:", await client.call_tool("get_user_profile"))
        resources = await client.list_resources()
        print("\nResources:", [str(r.uri) for r in resources.resources])


def run_client() -> None:
    """Run the demo client."""
    _load_env()
    try:
        settings = ClientSettings.from_env()
    except ConfigError as exc:
        sys.exit(f"Configuration error: {exc}")
    asyncio.run(demo_client(settings))


def issue_token(argv: Sequence[str] | None = None) -> None:
    """Print a signed JWT access token to stdout."""
    _load_env()
    parser = argparse.ArgumentParser(description="Issue a JWT access token.")
    parser.add_argument("--client-id", help="Token subject (default: MCP_CLIENT_ID)")
    parser.add_argument("--scopes", nargs="+", default=list(API_KEY_SCOPES), help="Granted scopes")
    parser.add_argument("--minutes", type=int, help="Lifetime (default: JWT_EXPIRATION_MINUTES)")
    args = parser.parse_args(argv)
    try:
        settings = ServerSettings.from_env()
        token = generate_access_token(
            settings, args.client_id or settings.client_id, args.scopes, args.minutes
        )
    except (ConfigError, ValueError) as exc:
        sys.exit(f"Error: {exc}")
    print(token)


SECRET_VARS: tuple[str, ...] = ("MCP_API_KEY", "JWT_SECRET")


def make_secret(argv: Sequence[str] | None = None) -> None:
    """Print random secrets to paste into ``.env`` (never reads or writes ``.env``)."""
    parser = argparse.ArgumentParser(
        description="Generate random secrets for .env. Prints only; never touches .env."
    )
    parser.add_argument(
        "-l", "--length", type=int, default=DEFAULT_LENGTH, help="Characters per secret"
    )
    parser.add_argument("-n", "--count", type=int, default=1, help="Number of secrets")
    parser.add_argument(
        "--env",
        action="store_true",
        help=f"Print ready-to-paste lines for {', '.join(SECRET_VARS)}",
    )
    args = parser.parse_args(argv)
    if args.count < 1:
        parser.error("--count must be at least 1")
    try:
        if args.env:
            lines = [f"{var}={generate_secret(args.length)}" for var in SECRET_VARS]
        else:
            lines = [generate_secret(args.length) for _ in range(args.count)]
    except ValueError as exc:
        parser.error(str(exc))
    print("\n".join(lines))


def _resolve_bearer_token() -> str:
    """Token for the configured auth mode; in jwt mode without MCP_ACCESS_TOKEN, mint one."""
    if (
        os.environ.get("AUTH_TYPE", "").strip() == "jwt"
        and not os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    ):
        settings = ServerSettings.from_env()
        return generate_access_token(settings, settings.client_id, API_KEY_SCOPES)
    return ClientSettings.from_env().token


def print_auth_headers() -> None:
    """Print ``{"Authorization": "Bearer <token>"}`` as JSON (for ``.mcp.json`` headersHelper).

    Reads ``.env`` from the working directory. Only the JSON goes to stdout; errors go to
    stderr with a non-zero exit, so a misconfiguration fails the connection loudly.
    """
    load_dotenv(find_dotenv(usecwd=True))
    try:
        token = _resolve_bearer_token()
    except (ConfigError, ValueError) as exc:
        sys.exit(f"Error: {exc}")
    print(json.dumps({"Authorization": f"Bearer {token}"}))
