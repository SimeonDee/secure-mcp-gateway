---
description: Bootstrap the secure-mcp-gateway MVP from docs/ — structure, code, tests, tooling, Makefile, CLAUDE.md
---

# Task: Bootstrap the MVP from the PRD

Source of truth: `docs/mvp-PRD-plan-docs.md` (MVP). Skim the rest of `docs/` for reference — do NOT implement beyond MVP:
- `docs/production-modifications-plan-docs.md` — production roadmap; keep the design extensible toward it.
- `docs/github-specs.md` — repo name, description, topics; use for README/`pyproject.toml` description.
- `docs/assets/*.png` — MVP and production architecture diagrams; view them to confirm the request flow.
- Any other file in `docs/` — read if relevant; reference it from `CLAUDE.md` rather than duplicating it.

## Context
- uv project, `src/` layout, package `secure_mcp_gateway`, Python >=3.13 (see `pyproject.toml`).
- `CLAUDE.md` and `requirements.txt` are empty. `.env` exists — never read, print, or commit it.

## Steps
1. **Walk through the PRD.** Summarize in ≤10 bullets: architecture, components, auth modes, tools/resources/prompts, env vars. Flag doc errors or gaps (e.g. hard-coded `HS256` vs `JWT_ALGORITHM`, `os.environ[...]` crashes when unset, a new client session per call) and fix them in code, noting each fix.
2. **Create the structure** — map the PRD's flat files into the package:
   ```
   src/secure_mcp_gateway/
     __init__.py      # main() -> runs server
     config.py        # typed settings loaded once from env; fail fast on missing/invalid
     auth.py          # MCPTokenVerifier (api_key | jwt)
     server.py        # FastMCP app, tools/resources/prompts, scope checks
     client.py        # AuthenticatedMCPClient
     tokens.py        # JWT issuance (generate_token)
   tests/
     conftest.py
     unit/test_config.py, test_auth.py, test_tokens.py, test_server_tools.py
     integration/test_client_server.py   # marked @pytest.mark.integration
   .env.example       # every var, placeholder values only
   Makefile           # see step 6
   ```
   Move the PRD code into these modules, adapted: imports via the package, config via `config.py`, full type hints, docstrings on public APIs, no `print` in library code (use `logging`).
3. **Dependencies** via `uv add` (don't hand-edit versions): runtime `mcp[cli]>=1.12,<2`, `python-dotenv`, `PyJWT`, `uvicorn`; dev group `pytest`, `pytest-asyncio`, `pytest-cov`, `black`, `ruff`, `mypy`. Delete the empty `requirements.txt`. Add scripts: `secure-mcp-gateway` (server), `secure-mcp-token` (token CLI).
4. **Tool config in `pyproject.toml`:**
   - black: line-length 100, target py313
   - ruff: line-length 100; select `E,F,W,I,B,UP,S,N,SIM,ASYNC`; ignore `S101` in `tests/`
   - mypy: `strict = true`, `files = ["src", "tests"]`
   - pytest: `testpaths=["tests"]`, `asyncio_mode="auto"`, `--cov=secure_mcp_gateway --cov-fail-under=85`, register `integration` marker
5. **Tests** — cover: valid/invalid/missing API key; JWT valid, expired, wrong signature, wrong `iss`/`aud`, missing claims, non-string `scope`; config validation; `create_record` denies without `mcp:write`; `get_user_profile` identity. No network in unit tests.
6. **Makefile** — single entry point for running the project. `.PHONY` all targets; `help` is the default and lists targets via `## comments`; every command goes through `uv run`. Targets:
   - `install` (`uv sync`), `env` (copy `.env.example` → `.env` only if absent)
   - `run-server`, `run-client`, `token` (prints a JWT)
   - `format` (black + `ruff check --fix`), `lint` (`black --check` + ruff), `typecheck` (mypy)
   - `test` (unit only, `-m "not integration"`), `test-integration`, `coverage`
   - `check` (lint + typecheck + test — the validation gate), `clean` (caches, coverage, build artifacts)
7. **Validate** — `make check` must pass before finishing; fix code, never weaken config.
8. **Write `CLAUDE.md`** (target ≤90 lines, terse bullets, no prose padding). Sections:
   - **Project** — one line purpose + MVP scope / out-of-scope pointer to production doc.
   - **Docs** — one line per `docs/` file saying when to read it (load on demand, don't inline).
   - **Architecture** — request flow (client → Bearer token → TokenVerifier → FastMCP → tool scope check) and module map, one line each.
   - **Stack** — Python 3.13, uv, MCP SDK/FastMCP, Streamable HTTP, PyJWT, pytest, black, ruff, mypy.
   - **Commands** — `make` targets (install, run-server, token, test, check) + raw `uv run pytest path::test` for a single test.
   - **Conventions** — src layout; all config through `config.py`; strict typing; async tools; scopes `mcp:read`/`mcp:write` enforced per tool; secrets only from env, constant-time compares, never log tokens.
   - **Testing rules (enforced)** — every new/changed behavior ships with tests; unit tests offline; integration marked; coverage ≥85%; `make check` must pass before a task is called done.
   - **Don'ts** — no edits to `.env`, no `print` in library code, no disabling lint/type rules without an inline justification.
   - **Task log (mandatory)** — read `task-logs.md` at session start for continuity; append one entry at the end of every task (newest last, never rewrite past entries), ≤5 lines:
     ```
     ## YYYY-MM-DD — <task title>
     - Done: <what changed, key files>
     - State: <make check pass/fail, branch/commit if any>
     - Next: <open items, blockers, decisions pending>
     ```
9. **Log this task** — add the first entry to `task-logs.md` (exists, empty) using the format above.
10. **Report**: tree of created files, PRD fixes made, `make check` output summary, and any open questions.
