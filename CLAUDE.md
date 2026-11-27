# CLAUDE.md

## Project
Authenticated MCP server + client in Python (API key or JWT bearer auth, scope-based authorization).
Scope: **MVP** per `docs/mvp-PRD-plan-docs.md`. OAuth 2.1/IdP, RBAC, RS256/JWKS, gateway, observability, K8s are out of scope until the production plan says otherwise.

## Docs (read on demand)
- `docs/mvp-PRD-plan-docs.md` — MVP spec; source of truth for features and behavior.
- `docs/production-modifications-plan-docs.md` — production roadmap (currently empty); keep designs extensible toward it.
- `docs/github-specs.md` — repo name/description/topics; README and packaging metadata.
- `docs/assets/*.png` — MVP and production architecture diagrams.

## Architecture
Request flow: client → `Authorization: Bearer <token>` over Streamable HTTP → SDK bearer middleware → `MCPTokenVerifier` (401 if invalid, `resource` must equal `MCP_SERVER_URL`) → `required_scopes=["mcp:read"]` (403) → FastMCP tool → per-tool `require_scope()`.

`src/secure_mcp_gateway/`:
- `config.py` — `ServerSettings`/`ClientSettings`: frozen, validated once from env, fail fast; `repr` hides secrets.
- `auth.py` — `MCPTokenVerifier`: API key (constant-time compare) or JWT (sig, alg, `iss`, `aud`, `exp`/`iat`/`sub` required).
- `server.py` — `build_server(settings)` factory (no import-time app); tools/resources/prompts declared inside it with `@mcp.tool()`/`@mcp.resource()`/`@mcp.prompt()`; `require_scope()`.
- `client.py` — `AuthenticatedMCPClient`: async context manager, one session reused across calls.
- `tokens.py` — `generate_access_token()` (JWT issuance; trusted side only).
- `keygen.py` — `generate_secret(length)`: exact-length secret from `secrets`, .env-safe alphabet.
- `cli.py` — entry points (`secure-mcp-gateway`, `secure-mcp-client`, `secure-mcp-token`, `secure-mcp-secret`, `secure-mcp-headers`); only module that loads `.env` or prints.

## Stack
Python 3.13 · uv · MCP Python SDK 1.x (FastMCP) · Streamable HTTP · PyJWT (HS256/384/512) · uvicorn · httpx · pytest(+asyncio, cov) · black · ruff · mypy (strict).

## Commands
- `make install` / `make env` (creates `.env` from `.env.example`)
- `make run-server` · `make run-client` · `make token ARGS="--client-id x --scopes mcp:read"`
- `make secret ARGS="--env"` — prints `MCP_API_KEY=`/`JWT_SECRET=` lines to paste into `.env` (`-l N` length, `-n N` count)
- `make format` · `make lint` · `make typecheck`
- `make test` (unit) · `make test-integration` · `make coverage`
- Single test: `uv run pytest tests/unit/test_auth.py::test_valid_jwt_is_accepted --no-cov`
- **`make check`** — validation gate (lint + typecheck + unit tests, coverage ≥85%).

## Conventions
- src layout; import via `secure_mcp_gateway.*`; tests import shared helpers from `tests.conftest`.
- All config goes through `config.py` — never `os.environ` elsewhere. New env vars: add to settings, `.env.example`, tests.
- Full type hints, mypy strict clean; docstrings on public APIs; line length 100.
- Tools are `async`, declared with decorators inside `build_server`; test them via `app.call_tool`/`read_resource`/`get_prompt`. Read tools need `mcp:read` (global), writes call `require_scope(SCOPE_WRITE)`.
- Security: secrets only from env; constant-time comparisons; HMAC key ≥ digest size; never log or `repr` tokens/secrets; auth failures return `None` (→401), never raise details to clients.
- Logging via `logging.getLogger(__name__)`; no `print` outside `cli.py`.
- Dependencies only via `uv add` / `uv add --dev`.

## Testing rules (enforced)
- Every new or changed behavior ships with tests (success and failure paths, esp. auth).
- Unit tests are offline: fake transports/sessions, patch `cli.load_dotenv`; never read the real `.env`.
- Tests that start a server are marked `@pytest.mark.integration`.
- Coverage ≥85% (`--cov-fail-under` in `pyproject.toml`).
- A task is not done until `make check` passes; run `make test-integration` when touching server/client/auth.

## Don'ts
- Don't read, print, edit, or commit `.env`.
- Don't weaken lint/type/coverage config or add `# noqa`/`# type: ignore` without an inline justification.
- Don't use the deprecated `streamablehttp_client`; use `streamable_http_client(url, http_client=...)`.
- Don't accept `alg=none` or algorithms outside `JWT_ALGORITHMS`.

## Using the running gateway from Claude Code
- `.mcp.json` registers it as `secure-mcp-gateway`; tools appear as `mcp__secure-mcp-gateway__<tool>`.
- Auth via `headersHelper` → `secure-mcp-headers` (reads `.env`; api_key → `MCP_API_KEY`, jwt → `MCP_ACCESS_TOKEN` or a freshly minted JWT). Static `${VAR}` headers don't work: Claude Code blanks credential vars.
- Needs `make run-server` running and the project trusted. If unavailable, say so; don't read `.env` yourself.

## Task log (mandatory)
Read `task-logs.md` at session start. After every task append one entry (newest last, never rewrite old entries), ≤5 lines:
```
## YYYY-MM-DD — <task title>
- Done: <what changed, key files>
- State: <make check pass/fail, branch/commit if any>
- Next: <open items, blockers, decisions pending>
```
