# Contributor docs (wiki or docs/), testing a Claude Code plugin, and templates for agent-written contributions
Date: 2026-12-24   Needs: the README stays for plugin users; contributors get their own docs (write a skill, test it, repo layout, decisions, releases); docs reviewed like code; free checks on every PR; paid model checks kept off fork PRs; templates that work when an agent files the issue or PR.

All sources accessed 2026-12-24 unless a different date is given. "gh api" means the GitHub REST API was queried on 2026-12-24.

## Question

1. Should contributor docs live in the GitHub wiki, in `docs/` in the repo, or on a docs site? What do well-run projects do?
2. Which pages should contributor docs have?
3. How do we test a Claude Code plugin? What runs on every PR, and what runs nightly or on demand?
4. How should issue and PR templates handle contributions written by agents?

## Findings

### 1. GitHub wiki vs `docs/` vs a docs site

**How the GitHub wiki works**
- A wiki is a git repo cloned from `https://github.com/OWNER/REPO.wiki.git`. Collaborators can use branches, but readers only see pages on the default branch ([GitHub docs: adding or editing wiki pages](https://docs.github.com/en/communities/documenting-your-project-with-wikis/adding-or-editing-wiki-pages)).
- By default only people with write access can edit. In a public repo the owner can open editing to every GitHub user ([about wikis](https://docs.github.com/en/communities/documenting-your-project-with-wikis/about-wikis); [changing access permissions](https://docs.github.com/en/communities/documenting-your-project-with-wikis/changing-access-permissions-for-wikis)).
- Search engines index a wiki only when the repo has 500 or more stars and public editing is turned off. For pages that need to be indexed, GitHub points to GitHub Pages ([about wikis](https://docs.github.com/en/communities/documenting-your-project-with-wikis/about-wikis)).
- GitHub's own split: the README says what the project does, and the wiki holds longer documentation ([about wikis](https://docs.github.com/en/communities/documenting-your-project-with-wikis/about-wikis)).
- GitHub's wiki docs say nothing about pull requests. Edits go straight to the wiki, on the web or with a git push ([adding or editing](https://docs.github.com/en/communities/documenting-your-project-with-wikis/adding-or-editing-wiki-pages)).
- A fork does not get the wiki's content. A community feature request asking for this is unanswered ([community discussion #69786](https://github.com/orgs/community/discussions/69786); [gist](https://gist.github.com/subfuzion/0d3f19c4f780a7d75ba2)). No GitHub doc states this directly; see Not verified.
- Wiki pushes don't trigger a pull-request workflow, so wiki edits get no review and no CI. This is inferred from the two points above.
- GitHub links to `CONTRIBUTING.md` when someone opens an issue or a PR, and shows it in a Contributing tab. The file can live in `.github/`, the repo root or `docs/`, checked in that order ([GitHub docs: contributor guidelines](https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/setting-guidelines-for-repository-contributors)).

**What well-run projects do** (wiki status from `git ls-remote <repo>.wiki.git` and gh api)

| Project | Wiki? | Where contributor docs live |
|---|---|---|
| [obra/superpowers](https://github.com/obra/superpowers) | Enabled, but no wiki repo exists | `docs/testing.md`, `docs/releasing.md`, `docs/porting-to-a-new-harness.md`, `AGENTS.md`, `.github/` templates. No `CONTRIBUTING.md` and no `.github/workflows/` (gh api) |
| [github/spec-kit](https://github.com/github/spec-kit) | Disabled | `CONTRIBUTING.md` (evidence gate, review rubric, triage labels, testing, AI disclosure), `DEVELOPMENT.md`, `docs/` built with DocFX to GitHub Pages by `.github/workflows/docs.yml` (gh api) |
| [gsd-build/get-shit-done](https://github.com/gsd-build/get-shit-done) | Enabled, but no wiki repo exists | `CONTRIBUTING.md`, `docs/ARCHITECTURE.md`, `docs/TESTING-SUITES.md`, `docs/contributor-standards.md`, `docs/adr/`, `VERSIONING.md` (gh api) |
| [bmad-code-org/BMAD-METHOD](https://github.com/bmad-code-org/BMAD-METHOD) | Has a wiki: one `Home.md`, last commit 2025-04-13 | `CONTRIBUTING.md`, `docs/` with `_STYLE_GUIDE.md`, `docs-site/` (cloned the wiki, gh api) |
| [anthropics/claude-plugins-official](https://github.com/anthropics/claude-plugins-official), [anthropics/claude-code](https://github.com/anthropics/claude-code) | Disabled | No contributor guide in either repo. Plugin-author docs live on code.claude.com (gh api) |
| Kubernetes | Disabled | A separate contributor site, [kubernetes.dev](https://www.kubernetes.dev/docs/guide/), built from [kubernetes/contributor-site](https://github.com/kubernetes/contributor-site), plus the `kubernetes/community` repo |
| Rust | Disabled | A separate book, [rustc-dev-guide](https://rustc-dev-guide.rust-lang.org/), from [rust-lang/rustc-dev-guide](https://github.com/rust-lang/rustc-dev-guide) |
| Vite | Disabled | A single [`CONTRIBUTING.md`](https://github.com/vitejs/vite/blob/main/CONTRIBUTING.md): repo setup, testing, AI policy, PR guidelines, triage, release |

None of the 9 projects keeps contributor docs in a wiki. Small projects use `CONTRIBUTING.md` plus `docs/`. Large ones use a docs site built from a repo, so every change goes through a PR.

**Actions that publish a folder to the wiki** (gh api)

| Action | Latest release | Licence | Status |
|---|---|---|---|
| [Andrew-Chen-Wang/github-wiki-action](https://github.com/Andrew-Chen-Wang/github-wiki-action) | v5.0.6, 2026-07-11 | Apache-2.0 | Maintained |
| [actions4gh/deploy-wiki](https://github.com/actions4gh/deploy-wiki) | v1.1.1, 2023-11-07 | MIT | No push since 2023-11 |
| [spenserblack/actions-wiki](https://github.com/spenserblack/actions-wiki) | v0.3.0, 2023-05-22 | MIT | No push since 2023-06 |
| [newrelic/wiki-sync-action](https://github.com/newrelic/wiki-sync-action) | v1.0.1, 2022-05-10 | Apache-2.0 | Archived |
| [SwiftDocOrg/github-wiki-publish-action](https://github.com/SwiftDocOrg/github-wiki-publish-action) | 1.0.0, 2020-01-20 | MIT | Archived |
| [Decathlon/wiki-page-creator-action](https://github.com/Decathlon/wiki-page-creator-action) | v2.0.2, 2020-05-06 | Apache-2.0 | Archived |

How github-wiki-action works, from its [README](https://github.com/Andrew-Chen-Wang/github-wiki-action):
- It mirrors a folder (default `wiki/`, set with `path`) to `<repo>.wiki.git` on push.
- It needs `permissions: contents: write`.
- Someone must create the first wiki page by hand.
- `Home.md`, not `README.md`, becomes the wiki's home page.
- Page titles come from file names, with dashes turned into spaces.
- A `pull` direction copies wiki edits back into the repo, to be paired with a PR-creating action.

**Docs site generators in 2026** (gh api unless linked)
- Material for MkDocs: in maintenance mode. 9.7.0 was its last feature release. It "reaches end of life on May 5, 2027", with critical and security fixes until then ([README](https://github.com/squidfunk/mkdocs-material); [announcement 2025-11-05](https://squidfunk.github.io/mkdocs-material/blog/2025/11/05/zensical/)). Latest is 9.8.3, 2026-12-17.
- Zensical: the successor from the same team. MIT. Still v0.1.7 (2026-12-17), so it is young ([repo](https://github.com/zensical/zensical)).
- Docusaurus: v3.10.2, 2026-07-10, MIT, active ([repo](https://github.com/facebook/docusaurus)).
- Starlight (Astro): 0.43.4, 2026-12-21, MIT, active, still pre-1.0 ([repo](https://github.com/withastro/starlight)).
- VitePress: the last stable release is v1.6.3 (2025-01-22). v2 has been in alpha since then; the latest alpha is v2.0.0-alpha.21, 2026-10-25 ([repo](https://github.com/vuejs/vitepress)).
- mdBook, used by Rust: v0.5.4, 2026-07-06, MPL-2.0 ([repo](https://github.com/rust-lang/mdBook)).
- spec-kit uses DocFX and deploys it to Pages ([docs.yml](https://github.com/github/spec-kit/blob/main/.github/workflows/docs.yml)).

### 2. Which pages contributor docs have

Pages found in the projects above:

| Topic | Seen in |
|---|---|
| Getting started and dev setup | Vite "Repo Setup", rustc-dev-guide "Cloning and Building", kubernetes.dev prerequisites, spec-kit "Prerequisites" |
| Architecture or how it works | GSD `docs/ARCHITECTURE.md`, spec-kit `spec-driven.md` |
| Writing an extension or skill | Superpowers `writing-skills` skill and `docs/porting-to-a-new-harness.md`, spec-kit "External agent adapters" and catalog submissions |
| Testing | Superpowers `docs/testing.md`, GSD `docs/TESTING-SUITES.md` and "Testing Standards", Vite "Running Tests", spec-kit "Testing deterministic behavior" |
| Style guide | BMAD `docs/_STYLE_GUIDE.md`, kubernetes.dev "Coding Conventions" |
| Decision records | GSD `docs/adr/` and "Proposing an ADR or PRD" |
| PR process and evidence | spec-kit "Evidence gate" and "Review rubric", kubernetes.dev "Pull Request Process", GSD "Issue-First Rule" |
| Triage and labels | spec-kit "Triage and author labels", Vite "Issue Triaging Workflow", kubernetes.dev "Issue Triage Guidelines" |
| Release process | Superpowers `docs/releasing.md`, Vite "Release", spec-kit `.github/workflows/RELEASE-PROCESS.md`, GSD `VERSIONING.md` |
| AI and agent contributions | spec-kit, Vite, BMAD and GSD (`contributor-standards.md`) |
| Governance and ownership | kubernetes.dev "OWNERS Files" and community expectations |

Sources: the files linked in section 1, plus [Vite CONTRIBUTING](https://github.com/vitejs/vite/blob/main/CONTRIBUTING.md), [kubernetes.dev guide](https://www.kubernetes.dev/docs/guide/), [rustc-dev-guide](https://rustc-dev-guide.rust-lang.org/), [spec-kit CONTRIBUTING](https://github.com/github/spec-kit/blob/main/CONTRIBUTING.md), [GSD CONTRIBUTING](https://github.com/gsd-build/get-shit-done/blob/main/CONTRIBUTING.md) and [BMAD CONTRIBUTING](https://github.com/bmad-code-org/BMAD-METHOD/blob/main/CONTRIBUTING.md).

### 3. Testing a Claude Code plugin

**How Superpowers tests** ([docs/testing.md](https://github.com/obra/superpowers/blob/main/docs/testing.md); [tests/](https://github.com/obra/superpowers/tree/main/tests))

Superpowers has two kinds of test:
- **Plugin tests (`tests/`)**: bash, Node and Python checks of the non-LLM code. They include `tests/skill-layout/test-no-dev-files-in-skills.sh`, `tests/skill-size/test-skill-size.sh`, and `tests/diagnosing-superpowers/test-skill-structure.sh`, which checks frontmatter, referenced files, leaks and a word budget.
- **Skill behaviour evals (`evals/`)**: a harness called Quorum drives real tmux sessions of Claude Code, Codex and Gemini CLI. An LLM grades each run against acceptance criteria and deterministic post-checks. A scenario takes "3-30+ minutes". Only the static gates (`bun run check`, `bun run quorum check`) are described as safe for public CI. Live runs are local "break-glass" runs. The docs name "static gates on PR, live sweep nightly or on demand" as a next step, not something in place.

Older headless tests in `tests/claude-code/` call `claude -p "$prompt"` with optional `--allowed-tools`, under a timeout, and grep the output with `assert_contains`, `assert_not_contains`, `assert_count` and `assert_order` ([test-helpers.sh](https://github.com/obra/superpowers/blob/main/tests/claude-code/test-helpers.sh); [README](https://github.com/obra/superpowers/blob/main/tests/claude-code/README.md)). Fast tests take about 2 minutes. `--integration` tests take 10-30 minutes.

The skill-writing method is TDD for docs: run a pressure scenario with a subagent and no skill (RED, the baseline fails), write the skill (GREEN), then close loopholes (REFACTOR) ([writing-skills](https://github.com/obra/superpowers/blob/main/skills/writing-skills/SKILL.md)).

The repo has no `.github/workflows/`, so nothing runs in CI (gh api).

**What Anthropic documents**

`claude plugin validate <path>` is "the authoritative check for a manifest" ([plugins reference](https://code.claude.com/docs/en/plugins-reference)):
- It checks types, paths that are missing or escape the plugin root, strict sub-objects, MCP entries, reserved names, and unquoted `${CLAUDE_PLUGIN_ROOT}` in shell hooks.
- `--strict` turns warnings into failures in CI. `--json` prints a JSON report. `--profile directory` also fails on checks the plugin directory would refuse on submission (local `claude plugin validate --help`, v2.1.333).

`claude plugin eval` became generally available on 2026-09-11 ([changelog](https://claude.com/changelog/claude-plugin-eval)). Details from the [plugin evals doc](https://code.claude.com/docs/en/plugin-evals):
- **Requirements:** Claude Code v2.1.269 or later.
- **Suite layout:** `evals/<case>/prompt.md` (frontmatter plus the prompt), an optional `case.yaml` (with `scaffold_script`, `history_file` and `add_dirs`), `graders/<name>.md`, optional `mocks/<server>/<tool>.md`, and output in `results/<timestamp>/aggregate-result.json` plus `report.html`.
- **Other directory:** `experimental.evals` in `plugin.json` or `--eval-dir` moves the suite.
- **Graders:** `regex`, `tool_used` (for example `tool: Skill`), `tool_order`, `file_exists`, `llm` (a judge, 2 of 3 votes) and `baseline`.
- **Scoring:** each case runs 3 times by default. It also runs without the plugin, and the report shows `WITH`, `W/OUT` and `Δ`. `--ablation none` skips the no-plugin arm and halves the cost.
- **Isolation:** each run is a `claude -p` child in a temporary home. The user's own config and the project config don't load. The eval files are hidden from the agent.
- **CI example:** `claude plugin eval . --trust-plugin --json results.json --threshold 0.8 --model … --judge-model … --no-publish --max-cost-usd 20`.
- **Exit codes:** 0 pass, 1 fail, 2 partial (cost ceiling hit or bad credential).
- **CI needs:** credentials such as `ANTHROPIC_API_KEY`. Runs count against plan usage or the API bill.
- **Cost advice:** for every-change suites, use graders that don't call a judge, plus `--ablation none`.
- **Scaffolding:** `claude plugin eval init --bare <name>` writes a blank case template in CI.

Before `plugin eval`, skill-creator had its own evals ([SKILL.md](https://github.com/anthropics/skills/blob/main/skills/skill-creator/SKILL.md); [scripts](https://github.com/anthropics/skills/tree/main/skills/skill-creator/scripts); last commit 2026-04-20):
- Output evals go in `evals/evals.json` (`skill_name`, `evals[]` of `id`, `prompt`, `expected_output`, `files`).
- Trigger evals are about 20 queries of the form `{"query", "should_trigger"}`, half of them near-misses.
- `scripts/run_loop.py --eval-set … --skill-path … --model …` splits the queries 60/40 into train and test, runs each query 3 times, and proposes better descriptions for up to 5 rounds.
- `run_eval.py` writes the skill as a temporary `.claude/commands/` file and runs `claude -p <query> --output-format stream-json` to see whether it triggered.

**Secrets on fork PRs.** Secrets are "not passed to the runner when a workflow is triggered from a forked repository", except `GITHUB_TOKEN` ([GitHub docs](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets)). Paid model tests therefore cannot run on a contributor's fork PR in any case.

**anthropics/claude-code-action** ([action.yml](https://github.com/anthropics/claude-code-action/blob/main/action.yml); MIT; latest v1.0.298, 2026-12-12)
- It runs Claude Code in a workflow: `prompt`, `claude_args`, `plugins` and `plugin_marketplaces` (install plugins by name and marketplace git URL), with auth through `anthropic_api_key` or OIDC inputs.
- By default it skips PRs from forks (`allow_fork_prs: false`) and blocks running code on untrusted PRs (`restrict_untrusted_prs: true`).
- It suits review and triage bots, or a scripted smoke run of our marketplace. For scored regression tests, `claude plugin eval` is the purpose-built tool.

### 4. Issue and PR templates for agent-written contributions

**Superpowers** ([PR template](https://github.com/obra/superpowers/blob/main/.github/PULL_REQUEST_TEMPLATE.md); [bug report](https://github.com/obra/superpowers/blob/main/.github/ISSUE_TEMPLATE/bug_report.md); [config.yml](https://github.com/obra/superpowers/blob/main/.github/ISSUE_TEMPLATE/config.yml))
- The templates assume an agent wrote the PR or issue.
- Required sections:
  - "Who is submitting this PR?": a table of model and version, harness and version, all plugins installed, and the human partner who reviewed the diff, plus the human's request "in their words".
  - "Human-authored summary (required, under 200 words)".
  - Problem, change, fit for core, alternatives considered, and multiple-unrelated-changes.
  - A check for duplicate PRs and an "Environments tested" table.
  - For a new harness, a clean-session transcript showing the acceptance test.
- The bug report adds: "I confirmed this issue does not occur without Superpowers installed", an environment table, and a debug log or transcript.
- Blank issues are off, and questions go elsewhere.
- Agents may not write PRs for issues someone else filed. PRs with blank sections are closed.
- Releases leave the "Human-authored summary" to a maintainer; "An agent must not write it" ([releasing.md](https://github.com/obra/superpowers/blob/main/docs/releasing.md)).

**Other policies**
- **spec-kit:** any AI help must be disclosed, naming the tool, model, mode (autonomous or supervised) and extent. The same goes for AI-written PR comments, and for each commit or comment an agent writes. An evidence gate asks for a reproduction or a regression test that fails on `main`, one concern per PR, and the disclosure. A label `author-needs-disclosure` marks PRs that skip it ([CONTRIBUTING](https://github.com/github/spec-kit/blob/main/CONTRIBUTING.md)).
- **Vite:** "Never let an LLM speak for you" and "Never let an LLM think for you". Maintainers may close PRs that break these rules ([CONTRIBUTING](https://github.com/vitejs/vite/blob/main/CONTRIBUTING.md)).
- **LLVM:** a human in the loop reviews all AI output. AI use is disclosed in the PR or with a commit trailer such as `Assisted-by`. Agents that act without human approval are banned. Extractive PRs get the `extractive` label. Page last updated 2026-12-23 ([AI tool policy](https://llvm.org/docs/AIToolPolicy.html)).
- **QEMU:** large patches where an LLM wrote most of the functional code are not accepted. Smaller AI help is disclosed with an `AI-used-for: code|tests|docs` trailer. Cover letters, commit messages and review replies must be written by a human ([LLM usage](https://www.qemu.org/docs/master/devel/llm-usage.html)).
- **Linux kernel:** "AI agents MUST NOT add Signed-off-by tags". Only a human can certify the DCO and take responsibility ([coding assistants](https://docs.kernel.org/process/coding-assistants.html)).
- **Ghostty:** all AI use must be disclosed (tool and extent). No AI-generated media. Low-quality AI submissions go on a public denouncement list ([AI_POLICY.md](https://github.com/ghostty-org/ghostty/blob/main/AI_POLICY.md)).
- **curl:** AI use in security reports must be disclosed and the findings verified. Reports must be written by a person. AI-assisted code is held to the normal bar ([contribute](https://curl.se/dev/contribute.html)).
- **BMAD:** AI help is expected, but heavy human curation is required. PRs that read like raw LLM output are rejected ([CONTRIBUTING](https://github.com/bmad-code-org/BMAD-METHOD/blob/main/CONTRIBUTING.md)).

**Current practice in short**
1. Disclose the tool, model and extent of AI use, in the PR body and often in a commit trailer.
2. A named human is accountable and writes the summary or rationale in their own words.
3. The human signs off on the DCO. An agent never does.
4. Attach evidence: a reproduction, a failing test, a transcript or eval results.
5. One concern per PR.
6. Fully autonomous agents are banned or labelled.

## Options compared

| Option | Reviewed in PRs | Forks and offline | CI checks (links, privacy) | Indexed by search | Upkeep |
|---|---|---|---|---|---|
| A. GitHub wiki only | No (direct edits) | No | No | Only at 500+ stars with editing locked | Low, but drifts from code |
| B. `CONTRIBUTING.md` + `docs/contributing/` | Yes | Yes | Yes (`scripts/check.sh`) | Yes, as repo files | Low |
| C. B plus a one-way mirror to the wiki (github-wiki-action v5) | Yes (the source is the repo) | Yes | Yes, on the source | Same as A for wiki pages | One workflow. The wiki must be locked to collaborators and marked "generated" |
| D. B published as a site (Docusaurus, Starlight or Zensical on Pages) | Yes | Yes | Yes | Yes | A build toolchain. Material for MkDocs reaches end of life 2027-05-05 |

| Test tier | What | Cost | When |
|---|---|---|---|
| Static | `scripts/check.sh`, `tests/run.sh` (skill size, no dev files, hooks), `claude plugin validate . --strict`, shellcheck | Free, no secrets | Every PR, including forks |
| Deterministic eval | `claude plugin eval` cases with `regex`, `tool_used` and `file_exists` graders, `--ablation none`, `--runs 1` | Model calls, no judge | Nightly, on a `run-evals` label (same-repo branches), and on release-please PRs |
| Full eval | All cases with `llm` graders and the no-plugin baseline, pinned `--model` and `--judge-model`, `--max-cost-usd` | Highest | Before each release and on manual dispatch |
| Trigger tuning | skill-creator `run_loop.py` on about 20 should and should-not trigger queries | Model calls | Locally, when a skill's description changes |

## Recommendation

1. **Keep contributor docs in the repo, not the wiki.** The README stays for users. Add a short root `CONTRIBUTING.md` that GitHub links from every new issue and PR, and a `docs/contributing/` folder. Keep `docs/maintainers/` for maintainer-only work (CI, releasing, repo setup). This is what all the reference projects do. It also lets `scripts/check.sh` run the privacy and link checks over contributor docs, which a wiki cannot.
2. **The wiki is optional and only ever a mirror.** If the maintainer wants the wiki tab, add a workflow with `Andrew-Chen-Wang/github-wiki-action@v5` (pinned by SHA, `contents: write` on that job only) that pushes `docs/contributing/` to the wiki on merges to `main`.
   - Leave "Restrict editing to collaborators" on.
   - Put a banner on `Home.md`: "Generated from docs/contributing/, edit there."
   - Create the first wiki page by hand before the first run.
   - Do not enable `direction: pull`.
3. **No docs site yet.** If one is needed later, prefer Docusaurus (stable, MIT) or Starlight. Avoid starting on Material for MkDocs, which reaches end of life on 2027-05-05. Re-check Zensical once it reaches 1.0.
4. **Pages for `docs/contributing/`:**
   - `README.md` (index)
   - `getting-started.md` (`claude --plugin-dir .`, `scripts/check.sh`)
   - `architecture.md` (repo layout, data, defaults, stack packs, hooks, how the flow composes with Superpowers)
   - `writing-a-skill.md` (frontmatter rules, "Use when", `references/`, AskUserQuestion limits, option text copied by id, RED/GREEN/REFACTOR with writing-skills or skill-creator)
   - `testing.md` (the tiers above, how to write an eval case, how to read results)
   - `decisions.md` (the `decide` skill, research notes, ADRs)
   - `style.md` (docs and skill prose, privacy rules)
   - `pull-requests.md` (Conventional Commits, DCO, evidence, AI disclosure)
   - `triage.md` (labels)
   - `governance.md` (who merges, CODEOWNERS)
   - Release stays in `docs/maintainers/releasing.md`, linked from the index.
5. **Testing:**
   - On every PR: run the static tier, adding `claude plugin validate . --strict` (and `--profile directory` before submitting to the plugin directory). It is free, needs no secret, and works on fork PRs.
   - Move `tests/triggering` and `tests/architect/evals.json` onto `claude plugin eval` cases over time. Keep them under `tests/evals/` through `"experimental": { "evals": "tests/evals" }` in `plugin.json`, and gitignore `results/`.
   - Run deterministic graders nightly and on release-please PRs with an `ANTHROPIC_API_KEY` secret in a protected environment. Run the full suite with baseline and judge before each release, with `--max-cost-usd` set.
   - Use skill-creator's `run_loop` locally for description tuning.
   - Do not use claude-code-action for regression scoring. Consider it later for triage or review.
6. **Templates:** adopt the Superpowers structure plus the spec-kit disclosure fields:
   - "Who is filing" and the human's request in their words.
   - A human-authored summary under 200 words.
   - An environment table (Buildstrata version, Claude Code version, model, plugins, OS).
   - AI disclosure: tool, model, mode, extent.
   - Evidence: a transcript, `claude plugin eval` JSON or a failing test.
   - One concern per PR.
   - Turn blank issues off.
   - State that the DCO `Signed-off-by` comes from the human, never the agent. An `Assisted-by:` trailer is welcome.

## Not verified
- That a fork never gets the wiki's content, and that wiki edits can't go through pull requests. GitHub's wiki pages are silent on both. The evidence is a community feature request and an old Stack Overflow answer reported in search results.
- Whether GitHub's in-site search covers wiki pages for repos under 500 stars.
- Whether github-wiki-action v5 needs the wiki to be enabled in repo settings before the first push, beyond creating the first page by hand.
- The exact `Assisted-by` trailer format in the Linux kernel docs. The fetched page did not show it.
- Fedora's AI contribution policy. The page refused automated access.
- Whether `claude plugin eval` honours `experimental.evals` paths under `tests/`. The docs allow "a directory below the plugin root", but we haven't run it.
- The cost per run of our suites. Measure it with `--json` before choosing a `--max-cost-usd` value.
- VitePress 2.0 has no stable release date. Starlight and Zensical have no 1.0 date.
