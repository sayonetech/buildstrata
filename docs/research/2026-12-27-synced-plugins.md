# Plugins synced from a Claude account: are they "installed"?
Date: 2026-12-27   Needs: doctor never calls a plugin missing when it loads (issue #76); install never adds a second copy without a reason; read-only checks from `claude plugin list --json`; works with and without a claude.ai sign-in.

## Options
| Option | Facts that matter (with source) | Licence | Maintained? |
|---|---|---|---|
| A. A synced copy counts as there (doctor ✅, install skips it) | Synced plugins load as `<name>@synced`; the person can turn one off (loading docs) | n/a | Claude Code feature |
| B. Ignore synced copies; install the marketplace copy anyway | A marketplace copy of the same name loads in place of the synced one, which is reported as not loaded (loading docs, "Name conflicts") | n/a | n/a |
| C. Count it as there, and pin it with the marketplace copy too | Same as B, plus a doctor note | n/a | n/a |

## Findings
- Plugins turned on for a claude.ai account, or by its organization, sync to Claude Code and load as `<name>@synced` from `~/.claude/plugins/synced/`. Sync needs Claude Code 2.1.273 or later and a claude.ai sign-in; an API key, `--bare` and some environment variables turn it off ([plugins/loading](https://code.claude.com/docs/en/plugins/loading.md), [plugins/install](https://code.claude.com/docs/en/plugins/install.md), seen 2026-12-27).
- One can be turned off with `claude plugin disable <name>@synced`, or all with the setting `syncClaudeAiPlugins: false`. An organization can mark one required, and then it loads even when turned off (same pages, seen 2026-12-27).
- `claude plugin list --json` gives each synced plugin `id` (`name@synced`), `scope: "synced"`, `enabled`, `version` (the manifest's, or `unknown`) and `installPath`; `requiredByOrganization` may appear ([plugins/cli-reference](https://code.claude.com/docs/en/plugins/cli-reference.md), seen 2026-12-27).
- A synced plugin is updated by the sync, once per terminal start, not by marketplace update (cli-reference, seen 2026-12-27).
- Name conflicts: synced is the lowest precedence. A marketplace plugin with the same name loads, and the synced copy is reported as not loaded. When two enabled plugins share a name, one copy's hooks are left out, and `/plugin` shows which (loading docs, "Name conflicts", seen 2026-12-27).
- On one maintainer machine (2026-12-27), `claude plugin list --json` listed 121 plugins, 61 synced; 16 names were both synced and installed at user scope, and most synced versions read `unknown`.

## Not verified
- Whether a synced copy is the same files as the marketplace copy of the same version.
- The organization admin steps on claude.ai.
- Whether a person whose synced copy differs from the plan's marketplace (another fork of the same name) gets the plan's plugin: doctor cannot tell from the list, which gives no marketplace for a synced plugin.

## Recommendation
Option A. A synced copy that is turned on loads already, so doctor shows it as ✅ ("synced from your Claude account") and install leaves it alone and says so: nothing is installed twice, and the person's account (or organization) keeps deciding. A synced copy that is turned off counts as missing, and install installs the marketplace copy, which then loads. Runner-up: B, installing the marketplace copy anyway, gives a known version but leaves a conflict in `/plugin` on every machine signed in to claude.ai, and goes against what the account chose.
