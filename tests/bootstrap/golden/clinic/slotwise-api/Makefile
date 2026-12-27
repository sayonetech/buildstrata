# slotwise: common tasks. `make setup` is the one command a new teammate runs.
# Nothing free-text from the profile may appear in a recipe line (only the validated slug).
.PHONY: setup help install dev test coverage lint format typecheck seed services up down ps logs reset

setup: ## Check the programs, install the dependencies, the git hooks and the Claude Code plugins
	@sh scripts/check-tools.sh
	@echo "Setting up slotwise"
	uv sync
	lefthook install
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
	uv run fastapi dev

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

# Loads seed data for local and staging (F16). Safe to run twice; staging gets no real personal data.
seed: ## Load the seed data (safe to run twice)
	uv run python scripts/seed.py

# ---- docker-compose.yml (F10, F11, F12) ----
services: ## Start db cache mailpit in Docker for make dev, and wait until they are ready
	docker compose up -d --wait db cache mailpit

up: ## Run every app and service in containers, built from each app's Dockerfile
	docker compose up --build

down: ## Stop the containers (their data is kept)
	docker compose down

ps: ## Show the containers and whether they are healthy
	docker compose ps

logs: ## Follow the containers' logs
	docker compose logs -f

reset: ## Stop the containers and delete their data, the database included
	docker compose down -v
