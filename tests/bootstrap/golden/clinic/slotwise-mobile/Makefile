# SlotWise: common tasks. `make setup` is the one command a new teammate runs.
.PHONY: setup

setup:
	@echo "Setting up SlotWise"
	@# TODO: stack setup. Add the install command for this repo's dependencies and tools here.
	lefthook install
	@path=$$(claude plugin list --json 2>/dev/null | python3 -c 'import json,sys; print(next((p["installPath"] for p in json.load(sys.stdin) if p.get("id") == "buildstrata@buildstrata"), ""))' 2>/dev/null); \
	if [ -n "$$path" ] && [ -f "$$path/skills/install/scripts/install.py" ]; then \
		python3 "$$path/skills/install/scripts/install.py" --profile project-profile.yaml || echo "The Buildstrata install reported problems (see above). Setup carries on."; \
	else \
		echo "Buildstrata is not installed. In Claude Code, run these two commands, then restart it:"; \
		echo "  /plugin marketplace add sayonetech/buildstrata"; \
		echo "  /plugin install buildstrata@buildstrata"; \
	fi
