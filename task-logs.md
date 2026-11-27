# Task Log

## 2026-11-27 — Bootstrap MVP from PRD (init-mvp.prompt.md)
- Done: package `src/secure_mcp_gateway/` (config, auth, server, client, tokens, cli), 82 tests (unit+integration), pyproject tooling, Makefile, `.env.example`, CLAUDE.md; removed requirements.txt. Fixed PRD gaps (see CLAUDE.md conventions).
- State: `make check` pass (77 unit, 99% cov); `make test-integration` pass (5); manual JWT e2e OK. Uncommitted on `main`.
- Next: commit; fill `docs/production-modifications-plan-docs.md` (empty); README overclaims OAuth/RBAC/K8s vs MVP; user's existing `.env` unverified against new validation (secrets ≥32 chars).

## 2026-11-27 — .env protection + secret generator
- Done: `.claude/settings.json` denies Read/Edit/common Bash on `.env`; `keygen.py` + `secure-mcp-secret` CLI + `make secret`; tests in `test_keygen.py`; CLAUDE.md/.env.example updated.
- State: `make check` pass (91 unit, 100% on new code). Uncommitted on `main`.
- Next: optional PreToolUse hook to block any Bash touching `.env`; commit.

## 2026-11-27 — Decorator-based registration in server.py
- Done: tools/resource/prompt now `@mcp.tool()`/`@mcp.resource()`/`@mcp.prompt()` inside `build_server()`; removed `TOOLS` tuple; `test_server_tools.py` calls through FastMCP (`call_tool`, `read_resource`, `get_prompt`); CLAUDE.md updated.
- State: `make check` pass (96 unit, 99% cov); `make test-integration` pass (5). Uncommitted on `main`.
- Next: commit; optional `.env` Bash hook.

## 2026-11-27 — README rewrite
- Done: README.md restructured (badges, TOC, features, architecture, getting started, config table, usage, dev, structure, security, roadmap, contributing, license); status kept honest as MVP.
- State: docs only; `make check` unaffected. Uncommitted on `main`.
- Next: add GitHub Actions CI, then a live CI badge; add CONTRIBUTING.md/SECURITY.md if the repo goes public.

## 2026-11-27 — Claude Code MCP connection
- Done: empty `mcp.json` → `.mcp.json` registering `secure-mcp-gateway` (http, token via `${MCP_API_KEY}` env expansion); CLAUDE.md section added.
- State: server confirmed listening on :8000 (401 unauthenticated). Connection from Claude Code not yet verified (needs restart + exported key).
- Next: user exports MCP_API_KEY, restarts Claude Code, approves server; for jwt mode change header var to MCP_ACCESS_TOKEN.

## 2026-11-27 — .mcp.json loads credentials from .env
- Done: `secure-mcp-headers` CLI (cli.print_auth_headers) + 4 tests; `.mcp.json` uses `headersHelper` instead of `${MCP_API_KEY}` (Claude Code blanks credential vars in remote headers); CLAUDE.md/README updated.
- State: `make check` pass (100 unit). Live server: helper header → initialize 200 (~2.4s). Claude Code connection not yet verified in-session (needs restart + trust).
- Next: restart Claude Code, approve server, confirm `/mcp`; commit.

## 2026-11-27 — Call get_user_profile via running gateway
- Done: Called mcp__secure-mcp-gateway__get_user_profile; returned client_id=api-key-client, scopes mcp:read+mcp:write, authenticated=true. No code changes.
- State: make check not run (no code touched); main, uncommitted.
- Next: none.

## 2026-11-27 — Fix get_fake_api_posts tool
- Done: server.py tool now async httpx (10s timeout, injectable `http_transport` on build_server), returns `dict[str, Any]` (nested JSON failed `dict[str, str]` validation), HTTPS + jsonplaceholder host allowlist (SSRF), string-safe errors; dropped `requests` dep; 11 new tests in test_server_tools.py.
- State: `make check` pass (111 unit, 99% cov), `make test-integration` pass (5). Uncommitted on `main`.
- Next: restart `make run-server` so Claude Code picks up the fix.

## 2026-11-27 — Revert get_fake_api_posts fix
- Done: on user request restored original server.py tool (requests, `dict[str, str]`), removed the new tests/EXPECTED_TOOLS change, re-added `requests>=2.34.2` dep.
- State: original bug back (nested JSON fails return validation); 1 unit test fails as before the fix (EXPECTED_TOOLS omits get_fake_api_posts); make check not re-run. Uncommitted on `main`.
- Next: decide how get_fake_api_posts should be fixed, if at all.

## 2026-11-27 — Unit tests for currency tools
- Done: tests/unit/test_server_tools.py: 8 tests for get_currency_rate (URL/defaults, HTTP + network errors, bad date) and convert_currency (rounding, defaults, bad amount); offline via faked `requests.get`; EXPECTED_TOOLS now lists all 8 tools.
- State: 108 unit pass, 99% cov; tests lint/type clean. `make check` still fails on pre-existing server.py issues (ruff I001 + S113 no timeout; mypy implicit Optional on currency params). Uncommitted on `main`.
- Next: user to decide on fixing server.py lint/type errors.

## 2026-11-27 — Fix server.py lint/type errors
- Done: server.py imports sorted; `requests.get` timeout (REQUEST_TIMEOUT_SECONDS=10); currency params `str | None`/`datetime | None` (were `Annotated[..., None]`); no str reassign of `the_date`; guard HTTPError with no response. Tests: fake get asserts timeout, +1 test for response-less HTTPError.
- State: `make check` pass (109 unit, 99% cov); `make test-integration` run (see output). Uncommitted on `main`.
- Next: `.raw` in http-error message is a urllib3 object (not JSON-serializable) — consider `.text`; datetime `the_date` puts `T00:00:00` in the Frankfurter URL.

## 2026-11-27 — Fix currency .raw and date format
- Done: server.py http-error message uses `response.text` (was non-serializable `.raw`); `the_date` is `date | None` in get_currency_rate and convert_currency, so URL/output use `YYYY-MM-DD`; docstring typo fixed. Tests updated to match.
- State: `make check` pass (109 unit, 99% cov); `make test-integration` pass (5). Uncommitted on `main`.
- Next: restart `make run-server`; commit when ready.

## 2026-11-27 — Commit and push MVP
- Done: staged all project files (excluding .DS_Store; .env gitignored, secrets scan clean) and committed 09c6ea1 "Add authenticated MCP gateway MVP with currency tools".
- State: `make check` pass; pushed to origin/main. This log entry and .DS_Store are uncommitted.
- Next: consider adding .DS_Store to .gitignore; add GitHub Actions CI.

## 2026-11-27 — README update for currency tools
- Done: README: test count 96→109; capabilities table adds get_currency_rate, convert_currency, get_fake_api_posts; new "Currency tools" usage section (example output verified); security note on outbound requests / arbitrary-URL fetch.
- State: docs only; `make check` pass at previous commit. Committed and pushed to origin/main with previous task-log entry.
- Next: add .DS_Store to .gitignore; GitHub Actions CI.
