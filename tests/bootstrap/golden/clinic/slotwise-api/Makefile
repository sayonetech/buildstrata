# slotwise: common tasks. `make setup` is the one command a new teammate runs.
# Nothing free-text from the profile may appear in a recipe line (only the validated slug).
.PHONY: setup dev test coverage lint format typecheck seed

setup:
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
		echo "Buildstrata is not installed. In Claude Code, run these two commands, then restart it:"; \
		echo "  /plugin marketplace add sayonetech/buildstrata"; \
		echo "  /plugin install buildstrata@buildstrata"; \
	fi

dev:
	uv run fastapi dev

test:
	uv run pytest

# Runs the tests with coverage, then fails below the target, as CI does (.buildstrata/coverage.json).
coverage:
	uv run pytest --cov=. --cov-report=term --cov-report=xml:coverage.xml
	python3 -I scripts/check-coverage.py

lint:
	uv run ruff check --extend-exclude .claude,scripts/check-coverage.py

format:
	uv run ruff format --extend-exclude .claude,scripts/check-coverage.py

typecheck:
	uv run mypy .

# Loads seed data for local and staging (F16). Safe to run twice; staging gets no real personal data.
seed:
	uv run python scripts/seed.py
