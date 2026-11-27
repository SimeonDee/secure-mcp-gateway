"""Secure MCP Gateway: an authenticated Model Context Protocol server and client."""

__version__ = "0.1.0"


def main() -> None:
    """Console entry point: run the MCP server."""
    from secure_mcp_gateway.cli import run_server

    run_server()
