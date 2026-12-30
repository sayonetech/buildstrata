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
.PHONY: setup help env init plan apply destroy fmt validate lint scan lock check bootstrap bootstrap-migrate

setup: ## Install the tools, the dependencies, the git hooks and the Claude Code plugins
	@# ./setup (Windows: .\setup.cmd) installs mise and the tools in mise.toml, then runs mise.toml's setup task:
	@# the dependencies, .env from .env.example, the git hooks, then scripts/check-tools.sh.
	@sh ./setup
	@# the infrastructure code's providers and modules, without touching any state (README.md, Infrastructure)
	$(TF) -chdir=$(TF_DIR) init -backend=false -input=false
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

# ---- Infrastructure (Terraform): `make plan ENV=staging`; ./README section of README.md has the first-day steps ----
ENV ?= dev
TF ?= terraform
TF_DIR ?= .
TF_BACKEND_TYPE = s3
TF_BACKEND = env/$(ENV).$(TF_BACKEND_TYPE).tfbackend
TF_VARS = env/$(ENV).tfvars

env:
	@test -f $(TF_DIR)/$(TF_VARS) || { echo "No $(TF_DIR)/$(TF_VARS). ENV is one of: dev staging production"; exit 1; }
	@! grep -q CHANGE_ME $(TF_DIR)/$(TF_BACKEND) || { echo "$(TF_DIR)/$(TF_BACKEND) still says CHANGE_ME: put in the state bucket from make bootstrap (see the bootstrap steps)."; exit 1; }

init: env ## Point Terraform at ENV's state (make init ENV=staging; ENV is dev by default)
	$(TF) -chdir=$(TF_DIR) init -input=false -reconfigure -backend-config=$(TF_BACKEND)

plan: init ## Plan ENV's changes into $(TF_DIR)/ENV.tfplan for review
	$(TF) -chdir=$(TF_DIR) plan -input=false -var-file=$(TF_VARS) -out=$(ENV).tfplan

apply: env ## Apply the plan that make plan wrote, nothing else
	@test -f $(TF_DIR)/$(ENV).tfplan || { echo "No $(TF_DIR)/$(ENV).tfplan: run make plan ENV=$(ENV) first and read it."; exit 1; }
	$(TF) -chdir=$(TF_DIR) apply -input=false $(ENV).tfplan

destroy: env ## Destroy ENV's resources (refuses production)
	@[ "$(ENV)" != "production" ] || { echo "Refusing to destroy production. Do it in the console with a second person, after a backup."; exit 1; }
	$(TF) -chdir=$(TF_DIR) destroy -var-file=$(TF_VARS)

fmt: ## Format the .tf files
	$(TF) -chdir=$(TF_DIR) fmt -recursive

validate: ## Check the configuration without touching the cloud
	$(TF) -chdir=$(TF_DIR) init -backend=false -input=false
	$(TF) -chdir=$(TF_DIR) validate
	$(TF) -chdir=$(TF_DIR)/bootstrap init -backend=false -input=false
	$(TF) -chdir=$(TF_DIR)/bootstrap validate

lint: ## Lint with TFLint
	cd $(TF_DIR) && tflint --init --config="$$PWD/.tflint.hcl" && tflint --recursive --config="$$PWD/.tflint.hcl"

scan: ## Scan for misconfigurations with Trivy (HIGH and CRITICAL)
	trivy config --severity HIGH,CRITICAL --exit-code 1 $(TF_DIR)

lock: ## Lock the providers (both roots) for Linux CI and both kinds of Mac; commit the two lock files
	$(TF) -chdir=$(TF_DIR) init -backend=false -input=false
	$(TF) -chdir=$(TF_DIR)/bootstrap init -backend=false -input=false
	$(TF) -chdir=$(TF_DIR) providers lock -platform=linux_amd64 -platform=darwin_arm64 -platform=darwin_amd64
	$(TF) -chdir=$(TF_DIR)/bootstrap providers lock -platform=linux_amd64 -platform=darwin_arm64 -platform=darwin_amd64

check: fmt validate lint scan ## Format, validate, lint and scan, as CI does

bootstrap: ## Once, by an admin: create the state bucket and the CI roles (local state)
	$(TF) -chdir=$(TF_DIR)/bootstrap init -input=false
	$(TF) -chdir=$(TF_DIR)/bootstrap apply -var-file=bootstrap.tfvars

bootstrap-migrate: ## Once, after bootstrap: move its state into the bucket it made
	@printf '%s\n' '# Written by make bootstrap-migrate: the bootstrap state lives in the bucket it created.' 'terraform {' '  backend "$(TF_BACKEND_TYPE)" {}' '}' > $(TF_DIR)/bootstrap/backend.tf
	$(TF) -chdir=$(TF_DIR)/bootstrap init -migrate-state -backend-config=../env/bootstrap.$(TF_BACKEND_TYPE).tfbackend
