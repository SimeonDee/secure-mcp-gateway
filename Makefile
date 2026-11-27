.DEFAULT_GOAL := help
.PHONY: help install env run-server run-client token secret format lint typecheck test test-integration coverage check clean

RUN := uv run

help: ## Show available targets
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

install: ## Install runtime + dev dependencies
	uv sync

env: ## Create .env from .env.example (never overwrites)
	@if [ -f .env ]; then echo ".env already exists, leaving it untouched"; else cp .env.example .env && echo "Created .env; fill in secrets"; fi

run-server: ## Start the MCP server (Streamable HTTP)
	$(RUN) secure-mcp-gateway

run-client: ## Run the demo client against MCP_SERVER_URL
	$(RUN) secure-mcp-client

token: ## Print a JWT access token (ARGS="--client-id x --scopes mcp:read")
	@$(RUN) secure-mcp-token $(ARGS)

secret: ## Print random secrets for .env (ARGS="--env" | "-l 64 -n 2")
	@$(RUN) secure-mcp-secret $(ARGS)

format: ## Auto-format and apply safe lint fixes
	$(RUN) black .
	$(RUN) ruff check --fix .

lint: ## Check formatting and lint rules
	$(RUN) black --check .
	$(RUN) ruff check .

typecheck: ## Run mypy (strict)
	$(RUN) mypy

test: ## Run unit tests (offline)
	$(RUN) pytest -m "not integration"

test-integration: ## Run integration tests (starts a local server)
	$(RUN) pytest -m integration --no-cov

coverage: ## Run all tests with an HTML coverage report
	$(RUN) pytest --cov-report=html

check: lint typecheck test ## Validation gate: lint + typecheck + unit tests

clean: ## Remove caches, coverage and build artifacts
	rm -rf .pytest_cache .mypy_cache .ruff_cache .coverage htmlcov build dist
	find . -type d -name __pycache__ -not -path "./.venv/*" -prune -exec rm -rf {} +
