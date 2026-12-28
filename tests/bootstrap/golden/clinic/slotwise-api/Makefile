# slotwise: common tasks. `make setup` is the one command a new teammate runs.
# Nothing free-text from the profile may appear in a recipe line (only the validated slug).
.DEFAULT_GOAL := help
# mise's shims first: each runs the version this repo's mise.toml pins, so make runs what `bin/mise run` runs, even
# when an older copy (another Flutter, the machine's own pnpm) comes first on your PATH (#105). Then your PATH, then
# where `make setup` installs other programs (scripts/check-tools.sh): a shell started before the install does not
# have them yet. Open a new terminal, or add these to your shell's PATH, to use them outside make.
export PATH := $(HOME)/.local/share/mise/shims:$(PATH):$(HOME)/.local/bin:$(HOME)/.cargo/bin:$(HOME)/.local/share/pnpm:$(HOME)/Library/pnpm
# Every recipe through the shell, so it sees that PATH: macOS's make 3.81 runs a recipe with no shell syntax itself,
# looking it up on the PATH make started with, when SHELL is exactly /bin/sh.
SHELL := sh
.PHONY: setup help install migration shell dev test coverage lint format typecheck seed migrate up services down rebuild ps logs reset

setup: ## Install the tools, the dependencies, the git hooks and the Claude Code plugins
	@# ./setup (Windows: .\setup.cmd) installs mise and the tools in mise.toml, then runs mise.toml's setup task:
	@# the dependencies, .env from .env.example, the git hooks, then scripts/check-tools.sh.
	@sh ./setup
	@# The shape of `claude plugin list --json` (a list of objects with `id` and `installPath`) was checked on Claude Code 2.1.333.
	@# The plugins reference does not document it, so if it changes the lookup finds nothing and the fallback below prints the install commands.
	@path=$$(claude plugin list --json 2>/dev/null | python3 -c 'import json,sys; print(next((p["installPath"] for p in json.load(sys.stdin) if p.get("id") == "buildstrata@buildstrata" and p.get("installPath")), ""))' 2>/dev/null); \
	if [ -n "$$path" ] && [ -f "$$path/skills/install/scripts/install.py" ]; then \
		if python3 -c 'import yaml' 2>/dev/null; then run=python3; \
		elif command -v uv >/dev/null 2>&1; then run="uv run --no-project --with pyyaml python3"; \
		else run=; fi; \
		if [ -z "$$run" ]; then \
			echo "The Buildstrata install reads project-profile.yaml, which needs PyYAML (or uv). Install one, for example:"; \
			echo "  python3 -m pip install --user pyyaml"; \
			echo "then run make setup again. Nothing was installed."; \
		else \
			$$run "$$path/skills/install/scripts/install.py" --profile project-profile.yaml || echo "The Buildstrata install reported problems (see above). Setup carries on."; \
		fi; \
	else \
		echo "Buildstrata is not installed. In Claude Code, run these three commands (no restart needed):"; \
		echo "  /plugin marketplace add sayonetech/buildstrata"; \
		echo "  /plugin install buildstrata@buildstrata"; \
		echo "  /reload-plugins"; \
	fi

help: ## List the commands
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z0-9_-]+:.*## / {printf "  %-16s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

install: ## Install the dependencies
	uv sync

dev: ## Run the app
	uv run fastapi dev --entrypoint app.main:app

test: ## Run the tests
	uv run pytest

# Runs the tests with coverage, then fails below the target, as CI does (.buildstrata/coverage.json).
coverage: ## Run the tests with coverage and fail below the target
	uv run pytest --cov=. --cov-report=term --cov-report=xml:coverage.xml
	python3 -I scripts/check-coverage.py

lint: ## Lint the code
	uv run ruff check --extend-exclude .claude,scripts/check-coverage.py

format: ## Format the code
	uv run ruff format --extend-exclude .claude,scripts/check-coverage.py

typecheck: ## Type-check the code
	uv run mypy .

migrate: ## Apply the database migrations
	uv run alembic upgrade head

migration: ## Create a migration from model changes
	uv run alembic revision --autogenerate

shell: ## Open a shell with the app loaded
	uv run python -i scripts/shell.py

# Loads seed data for local and staging (F16). Safe to run twice; staging gets no real personal data.
seed: ## Load the seed data (safe to run twice)
	uv run python scripts/seed.py

# ---- Run the whole project: `make up` ----
up: ## Start everything in Docker (services, then each app with live reload); Ctrl-C stops it
	docker compose up --build

services: ## Start only db cache mailpit in Docker, for apps you run with make dev
	docker compose up -d --wait db cache mailpit

down: ## Stop the containers (their data is kept)
	docker compose down

rebuild: ## Rebuild the containers from scratch and start them in the background
	docker compose down
	docker compose up -d --build --wait

ps: ## Show the containers and whether they are healthy
	docker compose ps

logs: ## Follow the containers' logs
	docker compose logs -f

reset: ## Stop the containers and delete their data (database, caches), then start clean
	docker compose down -v
