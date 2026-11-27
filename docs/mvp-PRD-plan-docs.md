# **Python MCP server connection with authentication**

Below is an implementation of the **Model Context Protocol (MCP)** using Python, covering both an authenticated MCP server and an MCP client that connects to it and executes tools.

The implementation uses:

- **MCP Python SDK** — server and client implementation.
- **FastMCP** — tool registration and server management.
- **Streamable HTTP** — remote client-server communication.
- **Bearer token authentication** — secure access to the MCP server.
- **JWT** — an alternative authentication mechanism with token expiration.
- **Python asyncio** — asynchronous communication.

## **1. System architecture**

![alt text](assets/MVP-System-Architecture.png)

## **2. Project structure**

```
authenticated-mcp/
├── server.py
├── client.py
├── auth.py
├── generate_token.py
├── requirements.txt
├── .env
└── .gitignore
```

## **3. Install dependencies**

Create a virtual environment:

```
python -m venv .venv
source .venv/bin/activate
```

**requirements.txt**

```
mcp[cli]>=1.12,<2
python-dotenv
PyJWT
uvicorn
```

Install the dependencies:

```
pip install -r requirements.txt
```

## **4. Environment variables**

Create a `.env` file:

```
MCP_HOST=127.0.0.1
MCP_PORT=8000
MCP_SERVER_URL=http://127.0.0.1:8000/mcp

MCP_API_KEY=replace-with-generated-api-key

JWT_SECRET=replace-with-generated-jwt-secret
JWT_ALGORITHM=HS256
JWT_EXPIRATION_MINUTES=60
JWT_ISSUER=authenticated-mcp
MCP_CLIENT_ID=python-client

AUTH_TYPE=api_key
```

Generate secure random secrets using Python:

```
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Run this twice to generate separate values for the API key and JWT secret.

**.gitignore**

```
.env
.venv/
__pycache__/
*.pyc
```

## **5. Implement authentication**

The authentication layer supports two authentication methods:

- API key authentication using constant-time comparison.
- JWT authentication with signature, issuer, audience, permissions and expiration validation.

**auth.py**

```python

import os
import secrets
import jwt

from dotenv import load_dotenv
from mcp.server.auth.provider import AccessToken, TokenVerifier

load_dotenv()


class MCPTokenVerifier(TokenVerifier):

    def __init__(self):
        self.auth_type = os.getenv("AUTH_TYPE", "api_key")
        self.api_key = os.getenv("MCP_API_KEY")
        self.jwt_secret = os.getenv("JWT_SECRET")
        self.jwt_issuer = os.environ["JWT_ISSUER"]
        self.audience = os.environ["MCP_SERVER_URL"]

        if self.auth_type not in {"api_key", "jwt"}:
            raise ValueError("Unsupported authentication type")

        if self.auth_type == "api_key" and not self.api_key:
            raise ValueError("MCP_API_KEY is required")

        if self.auth_type == "jwt" and not self.jwt_secret:
            raise ValueError("JWT_SECRET is required")

    async def verify_token(
        self, token: str
    ) -> AccessToken | None:

        if self.auth_type == "api_key":
            return self.verify_api_key(token)

        if self.auth_type == "jwt":
            return self.verify_jwt(token)

        return None

    def verify_api_key(
        self, token: str
    ) -> AccessToken | None:

        if not secrets.compare_digest(
            token.encode(), self.api_key.encode()
        ):
            return None

        return AccessToken(
            token=token,
            client_id="api-key-client",
            scopes=["mcp:read", "mcp:write"],
            expires_at=None,
        )

    def verify_jwt(
        self, token: str
    ) -> AccessToken | None:

        try:
            payload = jwt.decode(
                token,
                self.jwt_secret,
                algorithms=["HS256"],
                audience=self.audience,
                issuer=self.jwt_issuer,
                options={
                    "require": [
                        "exp", "iat", "sub",
                        "iss", "aud",
                    ]
                },
            )

            scope = payload.get("scope", "")

            if not isinstance(scope, str):
                return None

            return AccessToken(
                token=token,
                client_id=payload["sub"],
                scopes=scope.split(),
                expires_at=int(payload["exp"]),
            )

        except (jwt.InvalidTokenError, ValueError, TypeError):
            return None
```

The MCP Python SDK provides a `TokenVerifier` interface that allows an MCP server to validate incoming access tokens before granting access to protected resources.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://github.com\&sz=32)

GitHub+1



## **6. Implement the authenticated MCP server**

**server.py**

```python

import os

from datetime import datetime, timezone
from dotenv import load_dotenv
from pydantic import AnyHttpUrl

from mcp.server.fastmcp import FastMCP
from mcp.server.auth.settings import AuthSettings
from mcp.server.auth.middleware.auth_context import get_access_token

from auth import MCPTokenVerifier

load_dotenv()

SERVER_URL = os.environ["MCP_SERVER_URL"]

mcp = FastMCP(
    name="Authenticated MCP Server",
    host=os.getenv("MCP_HOST", "127.0.0.1"),
    port=int(os.getenv("MCP_PORT", "8000")),
    stateless_http=True,
    json_response=True,
    token_verifier=MCPTokenVerifier(),
    auth=AuthSettings(
        issuer_url=AnyHttpUrl(SERVER_URL),
        resource_server_url=AnyHttpUrl(SERVER_URL),
        required_scopes=["mcp:read"],
    ),
)


@mcp.tool()
async def add(a: float, b: float) -> float:
    """Add two numbers."""
    return a + b


@mcp.tool()
async def multiply(a: float, b: float) -> float:
    """Multiply two numbers."""
    return a * b


@mcp.tool()
async def get_server_time() -> dict:
    """Return the current server time."""

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "timezone": "UTC",
    }


@mcp.tool()
async def get_user_profile() -> dict:
    """Return the authenticated client's identity."""

    token = get_access_token()

    if token is None:
        raise PermissionError("Authentication required")

    return {
        "client_id": token.client_id,
        "scopes": token.scopes,
        "authenticated": True,
    }


@mcp.tool()
async def create_record(name: str, value: str) -> dict:
    """Demonstrate a write operation requiring write access."""

    token = get_access_token()

    if token is None or "mcp:write" not in token.scopes:
        raise PermissionError("Write permission required")

    # Replace this with an actual database operation.

    return {
        "status": "simulated",
        "name": name,
        "value": value,
        "created_by": token.client_id,
    }


@mcp.resource("config://server")
def get_server_configuration() -> str:
    """Return public server configuration."""

    return "Authenticated MCP Server v1.0"


@mcp.prompt()
def summarize(text: str) -> str:
    """Generate a summarization prompt."""

    return f"Summarize the following text:\n\n{text}"


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
```

This server exposes tools, resources and prompts while requiring authentication. It also demonstrates scope-based authorization for write operations.

## **7. Implement a reusable MCP client**

This client can connect to your MCP server or another remote MCP server that accepts bearer tokens.

**client.py**

```python

import os
import asyncio

from contextlib import asynccontextmanager
from dotenv import load_dotenv

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

load_dotenv()


class AuthenticatedMCPClient:

    def __init__(self, server_url: str, token: str):

        if not token:
            raise ValueError("Authentication token is required")

        self.server_url = server_url
        self.headers = {
            "Authorization": f"Bearer {token}",
        }

    @asynccontextmanager
    async def connect(self):

        async with streamablehttp_client(
            url=self.server_url,
            headers=self.headers,
        ) as (read_stream, write_stream, _):

            async with ClientSession(
                read_stream,
                write_stream,
            ) as session:

                await session.initialize()

                yield session

    async def list_tools(self):

        async with self.connect() as session:
            response = await session.list_tools()
            return response.tools

    async def call_tool(
        self,
        tool_name: str,
        arguments: dict | None = None,
    ):

        async with self.connect() as session:

            result = await session.call_tool(
                name=tool_name,
                arguments=arguments or {},
            )

            if result.isError:
                raise RuntimeError(str(result.content))

            return result.content

    async def list_resources(self):

        async with self.connect() as session:
            return await session.list_resources()

    async def read_resource(self, uri: str):

        async with self.connect() as session:
            return await session.read_resource(uri)

    async def list_prompts(self):

        async with self.connect() as session:
            return await session.list_prompts()

    async def get_prompt(
        self,
        name: str,
        arguments: dict | None = None,
    ):

        async with self.connect() as session:
            return await session.get_prompt(
                name=name,
                arguments=arguments or {},
            )


async def main():

    auth_type = os.getenv("AUTH_TYPE", "api_key")

    token = (
        os.getenv("MCP_ACCESS_TOKEN")
        if auth_type == "jwt"
        else os.getenv("MCP_API_KEY")
    )

    client = AuthenticatedMCPClient(
        server_url=os.environ["MCP_SERVER_URL"],
        token=token,
    )

    # Discover available tools.
    tools = await client.list_tools()

    print("\nAvailable tools:")

    for tool in tools:
        print(f"- {tool.name}: {tool.description}")

    # Execute an MCP tool.
    result = await client.call_tool(
        "add",
        {"a": 25, "b": 15},
    )

    print("\nAddition result:", result)

    # Retrieve authenticated client information.
    profile = await client.call_tool("get_user_profile")

    print("\nUser profile:", profile)

    # Discover resources.
    resources = await client.list_resources()

    print("\nResources:", resources)


if __name__ == "__main__":
    asyncio.run(main())
```

## **8. Run the MCP server and client**

Open two terminals.

**Terminal 1 — Start the server**

```
python server.py
```

The server will be available at:

```
http://127.0.0.1:8000/mcp
```

**Terminal 2 — Start the client**

```
python client.py
```

Expected output (simplified):

```
Available tools:
- add: Add two numbers.
- multiply: Multiply two numbers.
- get_server_time: Return the current server time.
- get_user_profile: Return the authenticated client's identity.
- create_record: Demonstrate a write operation requiring write access.

Addition result: 40.0

User profile:
{
    "client_id": "api-key-client",
    "scopes": ["mcp:read", "mcp:write"],
    "authenticated": true
}
```

## **9. Implement JWT token generation**

Unlike static API keys, JWTs can expire and carry client-specific permissions.

**generate_token.py**

```python

import os
import jwt

from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv

load_dotenv()


def generate_access_token(
    client_id: str,
    scopes: list[str],
    expiration_minutes: int = 60,
) -> str:

    now = datetime.now(timezone.utc)

    payload = {
        "sub": client_id,
        "iss": os.environ["JWT_ISSUER"],
        "aud": os.environ["MCP_SERVER_URL"],
        "scope": " ".join(scopes),
        "iat": now,
        "nbf": now,
        "exp": now + timedelta(
            minutes=expiration_minutes
        ),
    }

    return jwt.encode(
        payload,
        os.environ["JWT_SECRET"],
        algorithm="HS256",
    )


if __name__ == "__main__":

    token = generate_access_token(
        client_id=os.getenv(
            "MCP_CLIENT_ID", "python-client"
        ),
        scopes=["mcp:read", "mcp:write"],
        expiration_minutes=int(
            os.getenv("JWT_EXPIRATION_MINUTES", "60")
        ),
    )

    print(token)
```

Change the authentication type in `.env`:

```
AUTH_TYPE=jwt
```

Generate and export an access token:

```
export MCP_ACCESS_TOKEN="$(python generate_token.py)"
```

Restart the server and run the client.

```
python client.py
```

The server will now validate the JWT rather than a static API key. Keep the token-generation script and signing secret on the trusted server or token-issuing system, not on an untrusted client.

## **10. Test authentication**

Test the endpoint directly using `curl`.

**Without authentication:**

```
curl -i http://127.0.0.1:8000/mcp
```

401 Unauthorized

Expected response

**With an invalid token:**

```
curl -i http://127.0.0.1:8000/mcp \
  -H "Authorization: Bearer invalid-token"
```

401 Unauthorized

Expected response

**With a valid API key:**

```
curl -i -X POST http://127.0.0.1:8000/mcp \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {
            "name": "test-client",
            "version": "1.0.0"
        }
    }
  }'
```

200 OK

Expected response

Run the valid API key test with `AUTH_TYPE=api_key`.

## **11. Connect to an existing remote MCP server**

If you already have an MCP server and only need Python code to connect to it with an access token, this is the minimal implementation.

```python

import os
import asyncio

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


async def main():

    server_url = "https://your-mcp-server.com/mcp"

    headers = {
        "Authorization": (
            f"Bearer {os.environ['MCP_ACCESS_TOKEN']}"
        )
    }

    async with streamablehttp_client(
        url=server_url,
        headers=headers,
    ) as (read, write, _):

        async with ClientSession(read, write) as session:

            await session.initialize()

            tools = await session.list_tools()

            for tool in tools.tools:
                print(tool.name, tool.description)

            result = await session.call_tool(
                name="your_tool_name",
                arguments={
                    "query": "Hello MCP"
                },
            )

            print(result.content)


asyncio.run(main())
```

## **12. Authentication methods comparison**

| Authentication           | Complexity | Security potential | Best use case                    |
| ------------------------ | ---------- | ------------------ | -------------------------------- |
| API Key                  | Low        | Moderate           | Internal services                |
| Basic Auth               | Low        | Moderate           | Legacy integrations              |
| JWT                      | Medium     | High               | Microservices and AI agents      |
| OAuth 2.1                | High       | High               | Multi-user applications          |
| OAuth Client Credentials | Medium     | High               | Machine-to-machine communication |
| Mutual TLS               | High       | High               | Enterprise infrastructure        |

## **13. Recommended production architecture**

![alt text](assets/Production-System-Architecture.png)

For a production-grade MCP implementation, I recommend:

- **Authentication:** OAuth 2.1 using Keycloak, Auth0 or Microsoft Entra ID.
- **Authorization:** Role-based access control (RBAC) and tool-specific scopes.
- **Token signing:** RS256 with JWKS-based public key verification.
- **Transport:** Streamable HTTP over HTTPS.
- **API gateway:** NGINX, Kong or Traefik.
- **Secret management:** HashiCorp Vault or AWS Secrets Manager.
- **Monitoring:** OpenTelemetry, Prometheus and Grafana.
- **Deployment:** Docker and Kubernetes.
- **Security:** Rate limiting, token expiration, audit logging and credential rotation.

## **14. Official references**

| Resource            | Documentation                                                                                  |
| ------------------- | ---------------------------------------------------------------------------------------------- |
| MCP Python SDK      | [GitHub repository](https://github.com/modelcontextprotocol/python-sdk?utm_source=chatgpt.com) |
| MCP specification   | [Model Context Protocol](https://modelcontextprotocol.io/?utm_source=chatgpt.com)              |
| JWT                 | [PyJWT documentation](https://pyjwt.readthedocs.io/?utm_source=chatgpt.com)                    |
| Identity management | [Keycloak](https://www.keycloak.org/documentation?utm_source=chatgpt.com)                      |

**Implementation notes:** I selected Streamable HTTP, the MCP Python SDK 1.x, and bearer-token authentication because you did not specify a transport or identity provider. The examples implement pre-issued token authentication, not a complete OAuth authorization server or interactive login flow. The local issuer URL is a development placeholder, and the record creation tool does not persist data. I have not executed the server and client end-to-end.

For a private MCP server communicating with your own Python AI agents, the JWT implementation is a useful starting point. For publicly accessible, multi-user MCP servers, use a proper OAuth 2.1 identity provider with token audience validation, authorization server discovery and HTTPS.