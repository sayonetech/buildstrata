# Group 1 trial

The last step of group 1 in [`docs/roadmap.md`](../roadmap.md): run the whole setup flow, end to end, on one invented sample project, on a clean machine, before group 2 starts. It also covers [#44](https://github.com/sayonetech/buildstrata/issues/44), checking `claude plugin install --scope local` against a real `claude`.

**Who runs it:** a maintainer, with Claude Code in a terminal. Allow about half a day.
**What it uses:** the clinic sample in [`examples/clinic/`](../../examples/clinic/) (SlotWise, invented data). Nothing real.
**What it does not cover:** macOS and Windows machines (later, open question 5), project generators (Step 9's "Start the apps"), and creating repos on GitHub. Say No to the GitHub offer.

## Pass criteria

| # | Check | Passes when |
|---|---|---|
| 1 | `doctor` on the bare container | Every missing tool is named, with a command that fixes it; nothing shows OK that is not |
| 2 | `install` | It asks nothing, installs the core set user-wide, and ends with the sign-ins only you can do |
| 3 | `bootstrap` | The questionnaire asks only what the PRD does not answer; the preview matches what is generated; nothing is written before approval |
| 4 | Project-only plugins (#44) | `gopls-lsp` is enabled in the Go repo's `.claude/settings.local.json` and nowhere else; the user settings only gain the marketplace |
| 5 | `make setup`, `make dev`, `make test` | Each runs in each generated repo; the health check answers |
| 6 | `estimate` | It reads the sample estimate and reports the phases and hours |
| 7 | `bootstrap demo` | It finishes in a new `buildstrata-demo` folder and asks only the demo's open questions |
| 8 | Re-run | Running `bootstrap` again with no change says "nothing would change" and writes nothing |

The trial passes when every row passes. Each failure becomes an issue.

## 1. Start a clean container

On the host:

```bash
mkdir -p ~/buildstrata-trial && cd ~/buildstrata-trial
docker run -it --name bs-trial -v "$PWD:/out" node:22-bookworm bash
```

`/out` is the only folder shared with your machine; you'll copy findings there. Nothing from your own Claude setup goes in.

Inside the container:

```bash
apt-get update && apt-get install -y git python3 python3-yaml make jq curl
npm install -g @anthropic-ai/claude-code
git config --global user.name trial && git config --global user.email trial@example.com
claude --version > /out/versions.txt; python3 --version >> /out/versions.txt; git --version >> /out/versions.txt
claude          # sign in with /login, then /exit
```

Leave out `gh`, Go and the other toolchains on purpose: row 1 checks that doctor names them.

## 2. Install Buildstrata and check the machine

```bash
cp ~/.claude/settings.json /out/user-settings-before.json 2>/dev/null || echo '{}' > /out/user-settings-before.json
mkdir -p /work && cd /work && claude
```

In Claude Code:

```text
/plugin marketplace add sayonetech/buildstrata
/plugin install buildstrata@buildstrata
```

Exit and start `claude` again, then:

```text
/buildstrata:doctor        # row 1: note what it reports, then fix what it says, one item at a time
/buildstrata:install       # row 2
/buildstrata:doctor        # again: everything it can check should now be OK or name a sign-in
```

## 3. Bootstrap the sample project (rows 3 and 4)

Use the sample's PRD and estimate, not its prepared answers, so the questionnaire runs for real:

```bash
mkdir -p /work/slotwise/docs && cd /work/slotwise
git clone --depth 1 https://github.com/sayonetech/buildstrata /tmp/bs
cp -r /tmp/bs/examples/clinic/docs/requirements /tmp/bs/examples/clinic/docs/estimation docs/
claude
```

```text
/buildstrata:bootstrap
```

Answer as a real team would, with these picks so the project-only path is exercised:

- Backend language and framework: Go, Gin / Echo / chi.
- Web framework: React + Vite.
- Everything else: what the PRD suggests, or the recommended option.

At the preview, before you approve, save what it shows (copy it into `/out/preview.txt`). After generation:

```bash
cd /work/slotwise
for r in */; do [ -f "$r.buildstrata/manifest.json" ] && echo "== $r" && cat "$r.claude/settings.local.json" 2>/dev/null; done > /out/local-settings.txt
diff <(jq -S . /out/user-settings-before.json) <(jq -S . ~/.claude/settings.json) > /out/user-settings.diff
```

Row 4 passes when `local-settings.txt` shows `gopls-lsp@claude-plugins-official` only for the Go repo, and the diff adds marketplaces but no `enabledPlugins` entry. Copy the results into #44.

## 4. Run the generated repos (rows 5 and 6)

In each generated repo:

```bash
make setup && make test && make dev    # stop dev with Ctrl-C once the health check answers
```

Then, in the project folder, run `/buildstrata:estimate` in Claude Code (row 6).

## 5. The demo and a re-run (rows 7 and 8)

```bash
mkdir -p /work/demo && cd /work/demo && claude
```

```text
/buildstrata:bootstrap demo
```

Then go back to `/work/slotwise`, run `/buildstrata:bootstrap` again, and check it says "nothing would change" (row 8).

## 6. Record the results

- For each failed row, and anything confusing on the way, open an issue labelled `trial`. Give the row number, what you did, what happened, and the output (from `/out`).
- Put the pass/fail table, with the versions from `/out/versions.txt`, in a comment on [#46](https://github.com/sayonetech/buildstrata/issues/46).
- When every row passes, mark the trial Done in `docs/roadmap.md`, and close #44 if row 4 passed.
- Remove the container afterwards: `docker rm -f bs-trial`.
