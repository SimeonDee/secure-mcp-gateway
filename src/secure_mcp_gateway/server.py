"""Authenticated FastMCP server: tools, resources and prompts with scope checks."""

from datetime import UTC, date, datetime
from typing import Any

import requests
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.fastmcp import FastMCP
from pydantic import AnyHttpUrl
from requests import HTTPError

from secure_mcp_gateway import __version__
from secure_mcp_gateway.auth import SCOPE_READ, SCOPE_WRITE, MCPTokenVerifier
from secure_mcp_gateway.config import ServerSettings

SERVER_NAME = "Secure MCP Gateway"
REQUEST_TIMEOUT_SECONDS = 10.0


def require_scope(scope: str) -> AccessToken:
    """Return the caller's token, or raise ``PermissionError`` if it lacks ``scope``."""
    token = get_access_token()
    if token is None:
        raise PermissionError("Authentication required")
    if scope not in token.scopes:
        raise PermissionError(f"Missing required scope: {scope}")
    return token


def build_server(settings: ServerSettings) -> FastMCP:
    """Create the FastMCP app wired to ``settings``; every request needs ``mcp:read``.

    A factory (not a module-level app) so importing this module has no side effects and
    each settings object gets its own server, e.g. api_key and jwt servers side by side.
    """
    server_url = AnyHttpUrl(settings.server_url)
    mcp = FastMCP(
        name=SERVER_NAME,
        host=settings.host,
        port=settings.port,
        stateless_http=True,
        json_response=True,
        token_verifier=MCPTokenVerifier(settings),
        auth=AuthSettings(
            # MVP has no separate authorization server; the gateway is its own issuer.
            issuer_url=server_url,
            resource_server_url=server_url,
            required_scopes=[SCOPE_READ],
            validate_token_resource=True,
        ),
    )

    def make_api_request(url: str) -> dict[str, Any]:
        """Utility function to make an api request."""
        try:
            response = requests.get(url=url, timeout=REQUEST_TIMEOUT_SECONDS)
            response.raise_for_status()
            data = response.json()
            return {"url": url, "data": data}
        except HTTPError as http_error:
            error_response = http_error.response
            if error_response is None:
                return {"status": "http-error", "message": str(http_error)}
            return {
                "status": "http-error",
                "status_code": error_response.status_code,
                "message": error_response.text,
            }
        except Exception as e:
            return {"status": "error", "message": f"{str(e)}"}

    # --- Tools ---------------------------------------------------------------

    @mcp.tool()
    async def add(a: float, b: float) -> float:
        """Add two numbers."""
        return a + b

    @mcp.tool()
    async def multiply(a: float, b: float) -> float:
        """Multiply two numbers."""
        return a * b

    @mcp.tool()
    async def get_server_time() -> dict[str, str]:
        """Return the current server time."""
        return {"timestamp": datetime.now(UTC).isoformat(), "timezone": "UTC"}

    @mcp.tool()
    async def get_fake_api_posts(url: str = "") -> dict[str, Any]:
        """Connects to an external API and fetches post data from there."""
        return make_api_request(url)

    @mcp.tool()
    async def get_currency_rate(
        source_currency: str | None = None,
        destination_currency: str | None = None,
        the_date: date | None = None,
    ) -> dict[str, Any]:
        """Returns currency conversion rate between two currencies for a given date.

        Args:
            source_currency (str): The currency code to convert from e.g. usd, eur, ngn, etc.
            destination_currency (str): The currency code to convert to e.g. usd, eur, ngn, etc.
            the_date (date): The date to get the rate for (YYYY-MM-DD); defaults to today.
        """
        base_url = "https://api.frankfurter.dev/v2/rate"
        base_curr = source_currency if source_currency is not None else "ngn"
        quote_curr = destination_currency if destination_currency is not None else "usd"
        rate_date = (the_date if the_date is not None else date.today()).isoformat()

        url = f"{base_url}/{base_curr}/{quote_curr}?from={rate_date}"
        return make_api_request(url)

    @mcp.tool()
    async def convert_currency(
        base_currency: str | None = None,
        quote_currency: str | None = None,
        conversion_rate: float = 0.0,
        amount: float = 0.0,
        the_date: date | None = None,
    ) -> dict[str, Any]:
        """Convert amount from one base_currency to another quote_currency
        using the rate provided.

        Args:

            base_currency (str): The currency code to convert from
                        e.g. usd, eur, ngn, etc.
            quote_currency (str): The currency code to convert to
                        e.g. usd, eur, ngn, etc.
            conversion_rate (float): The conversion rate to use.
            amount (float): The amount to be converted.

        Returns:
            float: A dict of the form below {
                {
                    "date": "2024-05-15",
                    "from": "EUR",
                    "to": "CHF",
                    "rate": 0.98,
                    "amount": 200,
                    "converted_amount": 196
                }
        """

        converted_amount = round(conversion_rate * amount, 2)

        return {
            "date": the_date if the_date else date.today(),
            "from": base_currency,
            "to": quote_currency,
            "rate": conversion_rate,
            "amount": amount,
            "converted_amount": converted_amount,
        }

    @mcp.tool()
    async def get_user_profile() -> dict[str, Any]:
        """Return the authenticated client's identity."""
        token = require_scope(SCOPE_READ)
        return {"client_id": token.client_id, "scopes": token.scopes, "authenticated": True}

    @mcp.tool()
    async def create_record(name: str, value: str) -> dict[str, str]:
        """Demonstrate a write operation requiring write access (not persisted)."""
        token = require_scope(SCOPE_WRITE)
        return {"status": "simulated", "name": name, "value": value, "created_by": token.client_id}

    # --- Resources -----------------------------------------------------------

    @mcp.resource("config://server")
    def get_server_configuration() -> str:
        """Return public server configuration."""
        return f"{SERVER_NAME} v{__version__}"

    # --- Prompts -------------------------------------------------------------

    @mcp.prompt()
    def summarize(text: str) -> str:
        """Generate a summarization prompt."""
        return f"Summarize the following text:\n\n{text}"

    return mcp
