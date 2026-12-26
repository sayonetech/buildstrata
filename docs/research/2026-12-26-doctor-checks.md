# How does `buildstrata:doctor` check sign-ins, versions and currency without changing anything?
Date: 2026-12-26   Needs: read-only (no installs, no sign-ins, no marketplace refresh, no credential rewrite); standard-library Python only, so it runs without PyYAML; every line is OK, Needs fixing or Could not check, and never a false OK; one exact fix per problem; shares the installer's plan and detection code; macOS and Linux (Windows is left open, roadmap question 5). Issue #13.

One researcher's notes from official docs, upstream source and published npm packages, plus local `--help` and `--version` output. **No sign-in command was run** on this machine: a probe was blocked by the permission check and not retried, so every sign-in exit code below is read from docs or source, not observed. Tags: [D] doc, [S] read in source, [I] inferred, [U] not verified.

## Options

### 1. How an item declares its sign-in check

| Option | Facts that matter | Licence | Maintained? |
|---|---|---|---|
| **A `signin` list in each item's `install:` block of `defaults/plugins.yaml`, copied into `install-set.json`: `check` (a read-only command), `fix` (the command to print), optional `when` and `if_supported` (a flag added when the tool's help lists it)** | One source with the rest of the item; doctor reads the generated JSON, so it needs no PyYAML. Items whose tool has no reliable check simply have none and stay "Could not check" | n/a (our format) | n/a |
| Hard-code the checks in `doctor.py` | No format change, but a second list of tools that can drift from the plan, against "share the installer's plan" | n/a | n/a |
| Parse the free-text `after_install` steps | No format change, but guessing a command from prose; a wrong guess runs the wrong thing | n/a | n/a |

### 2. Minimum versions

| Tool | Floor | Why (sources below) |
|---|---|---|
| Claude Code | 2.1.8 | First release with `plugin list --json`; every other command the installer uses is older |
| Python | 3.11 | Oldest release not end-of-life on 2026-12-26 (3.10 reached end of life on 2026-10-01) |
| git | 2.31 | `rev-parse --path-format` (used by `estimate.py` from a worktree) |
| gh | 2.57.0 | `gh auth status --active` |
| Node.js | 22 | Oldest LTS line still maintained (Maintenance, end of life 2027-04-30); checked only when a selected MCP server runs `npx` or `node` |

Runner-up: no floors, only "is it installed". It never says a version is too old, so it misses the failures this issue is about.

### 3. Whether plugins and skill checkouts are current

| Option | Facts that matter |
|---|---|
| **Skill checkouts: compare `HEAD` with the plan's pinned commit (exact). Plugins: compare the installed version with the version the local marketplace copy lists; a difference is "Needs fixing", the same version is "Could not check" (the copy is only as fresh as its last refresh)** | Read-only; never claims "current" from a copy that may be stale |
| Refresh the marketplaces first (`claude plugin marketplace update`) | Exact, but writes to the machine, against the first need |
| `claude plugin list --available --json` | Lists only plugins that are **not** installed (checked on this machine: 0 of 120 installed plugins appear in it) |

## Findings

**Sign-in checks**
- `gh auth status --active --hostname github.com`: exit 1 on any auth problem; it calls the API, so offline looks the same as signed out; with `--json` it always exits 0; from 2.103.0 it may refresh and rewrite the token unless `--no-refresh`; do not kill it on a short timeout ([gh manual](https://cli.github.com/manual/gh_auth_status), [source](https://github.com/cli/cli/blob/trunk/pkg/cmd/auth/status/status.go), [v2.103.0](https://github.com/cli/cli/releases/tag/v2.103.0), seen 2026-12-26). [D][S]
- `az account show` reads only the cached subscriptions; exit 0 means a cached account exists, not that its token is valid ([source](https://github.com/Azure/azure-cli/blob/dev/src/azure-cli-core/azure/cli/core/_profile.py), [docs](https://learn.microsoft.com/en-us/cli/azure/account), seen 2026-12-26). [S]; the signed-out exit code (1) is [I].
- `aws sts get-caller-identity` is the real check; return codes 253 (credentials missing), 254, 255; it needs the network; `aws configure list` exits 0 even with nothing set ([return codes](https://docs.aws.amazon.com/cli/latest/userguide/cli-usage-returncodes.html), [configure list](https://docs.aws.amazon.com/cli/latest/reference/configure/list.html), seen 2026-12-26). [D][S]
- `forge whoami` needs the network and also fails when the analytics preference was never set, which is not "signed out" ([docs](https://developer.atlassian.com/platform/forge/cli-reference/whoami/), seen 2026-12-26). [D][S]
- `slack auth list` rotates tokens close to expiry and rewrites the credentials file ([docs](https://docs.slack.dev/tools/slack-cli/reference/commands/slack_auth_list), [source](https://github.com/slackapi/slack-cli/blob/main/cmd/auth/list.go), seen 2026-12-26): not read-only. [S]
- `atk auth list` exits 0 when signed out ([source](https://github.com/OfficeDev/microsoft-365-agents-toolkit/blob/dev/packages/cli/src/commands/models/accountShow.ts), seen 2026-12-26). [S]
- Shopify CLI has no account status command, only `login` and `logout` ([source](https://github.com/Shopify/cli/tree/main/packages/cli/src/cli/commands/auth), seen 2026-12-26). [S]

**Claude Code**
- `claude mcp list` prints `✔ Connected`, `! Needs authentication`, `✘ Failed to connect` (with the error), `✘ Connection error`, `⏸ Pending approval`, `⊘ Disabled for this project`, `✘ Blocked by enterprise managed policy`; it has no JSON form and health-checks approved servers, which starts stdio servers ([docs](https://code.claude.com/docs/en/mcp), seen 2026-12-26; `--help` on 2.1.358). Plugin servers are listed as `plugin:<plugin>:<server>`. [D], observed locally.
- `claude plugin list --json` has `id`, `version`, `scope`, `enabled`, `errors` (for example "not found in marketplace") ([CLI reference](https://code.claude.com/docs/en/plugins/cli-reference), seen 2026-12-26; observed on 2.1.358). No command reports an update for an installed plugin without refreshing.
- The local marketplace copies are `<installLocation>/.claude-plugin/marketplace.json`, with the refresh time in `~/.claude/plugins/known_marketplaces.json` ([plugin loading](https://code.claude.com/docs/en/plugins/loading), observed locally). These are not a stated stable format. Only 14 of 316 plugins in the official marketplace list a version there (observed).

**Minimum versions**
- Claude Code: `plugin list --json` first appears in 2.1.8 (absent in 2.1.7); `plugin install --scope` and `plugin update` by 2.0.65; skills 2.0.20 ([CHANGELOG](https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md), published packages on registry.npmjs.org, seen 2026-12-26). The package evidence is the presence of the command definition, not a run.
- Python: 3.11 to 3.15 are supported; 3.10 reached end of life on 2026-10-01 ([devguide](https://devguide.python.org/versions/), [release-cycle.json](https://peps.python.org/api/release-cycle.json), seen 2026-12-26).
- Node.js: LTS lines 26 (Active), 24 and 22 (Maintenance; 22 ends 2027-04-30); 20 ended 2026-04-30 ([nodejs/Release](https://github.com/nodejs/Release), seen 2026-12-26).
- git: `rev-parse --path-format` is in 2.31 ([RelNotes 2.31.0](https://github.com/git/git/blob/master/Documentation/RelNotes/2.31.0.adoc), seen 2026-12-26).
- gh: `--active` in 2.57.0; `--no-refresh` in 2.103.0 ([releases](https://github.com/cli/cli/releases), seen 2026-12-26).

## Not verified
- No sign-in exit code was observed on a machine; all come from docs or source.
- `az account show`'s signed-out exit code; Slack's behaviour with no credentials file; `claude mcp list` exit codes; whether `claude plugin list --json` ever writes files.
- The Claude Code floor comes from searching published packages, not from running 2.1.8.
- The marketplace copy's file layout is not documented as stable; doctor must treat anything unexpected as "Could not check".
- The system `python3` on macOS from the Command Line Tools may be older than 3.11; doctor will say so rather than assume.

## Recommendation
- **Sign-ins:** the `signin` list per item (option 1). Give checks to **gh** (`gh auth status --active --hostname github.com`, adding `--no-refresh` when its help lists it), **AWS** (`aws sts get-caller-identity`) and **Azure** (`az account show`, reported as "a cached account exists"). Forge, Slack, the Agents Toolkit and Shopify get none: their checks need consent, write files or exit 0 when signed out. MCP sign-ins come from `claude mcp list`. Runner-up: hard-coded checks in `doctor.py`, which lost because they would be a second list beside the plan.
- **Minimum versions:** a `requirements` block in `defaults/plugins.yaml` (Claude Code 2.1.8, Python 3.11, git 2.31, gh 2.57.0, Node 22), copied into `install-set.json`.
- **Currency:** skill checkouts against their pin; plugins against the local marketplace copy, never reported as current.
- **`claude mcp list`** starts stdio servers to check them. It writes no configuration, and the installer already runs it; doctor runs it too, and `--no-mcp` skips it.
