# 0019. claude-mem is an optional step, not part of the core set

Status: Accepted

Date: 2026-12-27

## Context

In the group 1 walkthrough (issue #74), `/buildstrata:install` installed claude-mem as a plugin on a fresh machine. After a restart, its hooks failed on every tool call: they run a `claude-mem` command, and only claude-mem's own installer (`npx claude-mem install`) puts that command, and Bun, on the PATH. A plugin install alone does not. doctor still reported nothing to fix. Research: [docs/research/2026-12-27-claude-mem-install.md](../research/2026-12-27-claude-mem-install.md).

## Decision

1. **claude-mem leaves the core set.** Its plan item (70) becomes a `manual` item marked `optional`: install installs nothing for it.
2. **Install lists it under Optional**, with upstream's own installer, pinned (`CLAUDE_MEM_ONLINE_OPTIN=false npx claude-mem@17.20.9 install`), and the opt-outs beside it: analytics off, self-update off, Cloud Sync off.
3. **doctor shows an optional item as Optional**, never as a problem or as "not checked".
4. **doctor checks every enabled plugin's hooks**: the program each command hook starts must be on the PATH, or the plugin needs fixing. This holds for any user-scope plugin, in the plan or not, so a plugin that breaks every tool call is never reported as fine. Plugins installed per repo (`--scope local`, ADR 0014) are not checked here yet. A hook that starts with a shell builtin (`cd dir && ...`) is not looked up.

## Options considered

- **Keep it in the core set and run its installer for everyone** (`npx claude-mem install --setup defer`). Rejected: it changes the PATH and installs Bun on every machine, and turns on analytics and self-update unless undone; self-update moves past our pins (ADR 0017).
- **Drop it from the plan.** Runner-up: simpler, but some teams want memory across sessions, and an optional step costs little.

## Consequences

- A fresh machine has no claude-mem and no hook errors. Anyone who wants it runs one command, by choice.
- Machines where an earlier install added the plugin alone keep it; doctor's hook check now says so and gives the fix (run its installer, or `claude plugin disable claude-mem@thedotmack`). Nothing is uninstalled for them.
- The pinned version sits in a manual step, which `scripts/pin-cli-versions.py` does not refresh: update it by hand at release time.
- The plan builder accepts `optional` only on a `manual` item.
