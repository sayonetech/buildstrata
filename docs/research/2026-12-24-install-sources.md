# Where each tool in `defaults/plugins.yaml` installs from
Date: 2026-12-24   Needs: `buildstrata:install` installs every item from its own upstream, at user level, with no questions. For that, each item needs a source, a licence and a command that runs unattended.

All sources accessed 2026-12-24. Each item's `install:` block in `defaults/plugins.yaml` names its upstream repo. Facts were checked on that repo (README, `marketplace.json`, `plugin.json`, licence file) through the GitHub API, and on code.claude.com/docs for Claude Code's own commands.

## Question

For items 2–81: is it a plugin (from which marketplace, under which name), an MCP server, a CLI, a set of skill folders, something built into Claude Code, or something a person has to do? What licence does it have, and what must a person do after the install?

## Findings

### How Claude Code installs things (Claude Code 2.1.333)
- Plugins: `claude plugin marketplace add <owner/repo> --scope user`, then `claude plugin install <plugin>@<marketplace> --scope user`. Both have `--json`. ([plugin docs](https://code.claude.com/docs/en/plugins))
- MCP servers: `claude mcp add --scope user [--transport http] <name> <url>`, or `claude mcp add --scope user <name> -- <command> <args>`. The default scope is local (one project), so `--scope user` must always be given. ([MCP docs](https://code.claude.com/docs/en/mcp))
- A plugin that ships an MCP server registers that server itself. Adding the same server again with `claude mcp add` gives you two copies.

### Findings that changed `plugins.yaml`
- **Built into Claude Code, so there is nothing to install:**
  - item 4: `/deep-research` is a bundled workflow;
  - items 28 and 29: `claude-api` is a bundled skill;
  - item 8: the built-in `/code-review` is not the `code-review` plugin.
- **The six mattpocock skills to skip (item 55):** the upstream `mattpocock-skills` plugin installs all 27 skills, including those six. So items 10 and 51–54 install only the exact skill folders, with `git clone` plus a link per folder ([mattpocock/skills](https://github.com/mattpocock/skills)). No Node is needed.
- **Item 10:** `to-prd` was removed upstream on 2026-07-08. Its replacement `to-spec` is one of item 55's skipped skills, so item 10 installs only `grill-me`.
- **Item 20:** `webapp-testing` comes only inside the 12-skill `example-skills` bundle ([anthropics/skills](https://github.com/anthropics/skills)), so we link that one folder. The `--global` flag for `playwright-cli install --skills` is not documented, so it is not used.
- **Items 16, 63 and 81 are set up per project by the stack pack, not per machine:**
  - 16: the shadcn MCP server is configured in the project's `.mcp.json`;
  - 63: WXT is a project dependency;
  - 81: FastAPI's skill is installed with `uvx library-skills --claude`.
- **Not installed:**
  - 22: `run-acceptance-tests` is for Terraform providers, and `verify` and `test` are internal to another repo;
  - 38: the only match is a personal repo with 2 stars;
  - 73: pr-review-toolkit was never adopted.
  - Each item states its reason in `install.why`.
- **Same name, different plugin:**
  - Item 68 is `data@knowledge-work-plugins`. The `data` plugin in claude-plugins-official is Astronomer's Airflow plugin.
  - `terraform@claude-plugins-official` contains only the MCP server; the skills are in `terraform@hashicorp` (item 37).
- **Upstreams that moved:**
  - LangSmith's self-run server repo is archived, so we use the hosted `https://api.smith.langchain.com/mcp`.
  - Atlassian's recommended endpoint is now `https://mcp.atlassian.com/v2/mcp`.
  - GSD moved to `open-gsd/gsd-core`. Item 3 is not installed either way.
- **Payment gateways (item 49):**
  - Only Razorpay has a hosted MCP server (`https://mcp.razorpay.com/mcp`).
  - Cashfree and PayU run from a local clone, and their run commands could not be confirmed, so they are listed as manual steps.

### Usage data sent by default
The install report shows how to turn each of these off:
- Shopify AI Toolkit: telemetry is on by default and can include the latest prompt ([Shopify-AI-Toolkit](https://github.com/Shopify/Shopify-AI-Toolkit)).
- claude-mem: analytics are on by default, and it updates itself daily.
- `gh` sends usage data unless you run `gh config set telemetry disabled`.
- Azure MCP: set `AZURE_MCP_COLLECT_TELEMETRY=false`.
- `security-guidance` runs a review with the model on commit, push and stop, which spends tokens.

### Open
- **Item 62:** Microsoft now says the Microsoft 365 Agents Toolkit is deprecated for Teams development and points to the Teams SDK and `teams` CLI. This item should go through the `decide` skill again.
- **Item 43:** Datadog asks for a site in `/config`, which may stop an unattended install.
- **Item 12:** the GitHub plugin needs `GITHUB_PERSONAL_ACCESS_TOKEN` set, or it does not connect.

## Decision

Each item's `install:` block in `defaults/plugins.yaml` records how that item installs. `scripts/build_install_set.py` turns those blocks into `skills/install/install-set.json`, and `scripts/check.sh` fails if the two drift apart. Commands that are prose rather than runnable become manual steps in the install report and are never run.
