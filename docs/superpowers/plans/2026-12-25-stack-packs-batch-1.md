# Stack packs, batch 1 (FastAPI, NestJS, Next.js) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Repos whose stack is FastAPI, NestJS or Next.js get a running base: real format, lint and test commands in the hooks, CI, Makefile and allowlist; a Dockerfile, a health route and a first test; and, once the person agrees, the official generator's project files.

**Architecture:**
- Each pack is data in `stack-packs/<id>/` (`pack.yaml` plus `files/`).
- `generate.py` stays offline and pure. It finds the pack for each repo, renders the pack's `files/` as part of our layer, and passes the pack's commands to the templates as `pack.*` values.
- A new script, `stackpack.py`, is the only code that runs a third-party generator. It shows the plan, and on `--yes` runs the generator in a temporary folder. It then copies the results into the repo, skipping files our layer already wrote, and writes a marker so it never runs twice.

**Tech Stack:** Python 3 stdlib plus PyYAML (as now), unittest, GitHub Actions. Generators are fetched at run time and never vendored.

**Spec:** `docs/adr/0009-stack-pack-format-and-build-order.md` (binding), `docs/research/2026-12-25-stack-packs.md` (versions and flags), `docs/superpowers/specs/2026-12-24-bootstrap-design.md` (generation rules: manifest, re-runs, our layer).

## Global Constraints

- Pinned versions and flags are taken from the research note. Task 1 may correct them from a real run, and records each change there:
  - `fastapi-new==0.0.10`
  - `@nestjs/cli@12.1.0` with `--skip-git --skip-install --no-interactive --no-observe --skip-skills`
  - `create-next-app@16.5.3` with `--disable-git --skip-install --yes --no-agent-feedback --reset-preferences`
- Node floor 22.22.3 (24.15 on the 24 line). The Python floor comes from fastapi: ≥3.11.
- Our layer wins. A generator file never replaces a file `generate.py` wrote. AGENTS.md, CI workflows and agent skills from a generator are always dropped.
- Nothing installed (`node_modules/`, `.venv/`, caches) is ever copied into a repo. Installing is `make setup`. ADR 0009's "generating never installs" is read this way; Task 7 adds that sentence to the ADR.
- Commands are argv lists in `pack.yaml`. Every element matches `^[A-Za-z0-9_./:=@+,%-]+$`. They are shell-joined (`shlex.join`) only when rendered.
- A stack with no pack renders exactly as today: the golden test for a no-pack profile must not change.
- `generate.py` never touches the network and never runs a subprocess other than `git init`.
- `stackpack.py` runs a generator only with `--yes`, which the bootstrap skill passes only after asking once with AskUserQuestion.
- Commits: `git commit -s`, Conventional Commits, trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Implementers never push.

## Review Focus

1. **The toolchain is missing or too old** (no `uv`; Node 20). `stackpack.py plan` says what is missing and that the generator will not run. `run --yes` exits 2 and leaves the repo untouched. The commands are still rendered. Pinned by Task 5.
2. **The generator fails halfway** (network down, non-zero exit). Nothing is copied, no marker is written, and stderr names the command and its exit code. Pinned by Task 5.
3. **Bootstrap runs again after the generator ran.** `run` sees `.buildstrata/stack.json` and does nothing. `generate.py` re-renders our layer with the usual kept / `.buildstrata-new` rules. Pinned by Tasks 4 and 5.
4. **A single apps repo (monorepo) with two packs.** Pack files and generator output go under `apps/<kind>/`. Repo-level commands (hooks, CI, Makefile) stay "set this up", plus a note, because one root command cannot serve two stacks in this batch. Pinned by Task 3.
5. **The generator writes a file our layer also writes** (README.md, .gitignore, AGENTS.md). Ours is kept, theirs is dropped, and the report lists it under `dropped`. Pinned by Task 5.

---

### Task 1: Run each generator once and record what it really does

**Files:**
- Modify: `docs/research/2026-12-25-stack-packs.md`: add a section "Runs on <date>", and move confirmed items out of "Not verified".

- [ ] **Step 1:** In a scratch folder outside the repo, run each pinned command from Global Constraints. Use a pipe for stdin (no TTY), as Claude Code's Bash tool does, and a 10-minute timeout. Record for each:
  - the exit code;
  - whether it prompted;
  - the file tree, ignoring `node_modules` and `.venv`;
  - which files overlap our layer;
  - whether it installed anything;
  - whether it works with the network off, tested with `HTTPS_PROXY=http://127.0.0.1:9`.
- [ ] **Step 2:** For each stack, find the smallest change that adds the dev tools without leaving installs behind:
  - FastAPI: `uv add --dev pytest ruff mypy httpx`, or edit `pyproject.toml` plus `uv lock`;
  - Next: Vitest;
  - Nest: Vitest is already there.

  Also find the file each stack needs for a `/health` route, and whether a generated file must be replaced (FastAPI `main.py`; Nest `app.controller.ts`) or a new file is enough (Next `app/api/health/route.ts`).
- [ ] **Step 3:** Write the findings into the note: one table per stack, plus the exact `after` steps and `drop` globs for Task 2. Commit `docs(research): record generator runs for batch 1`.

### Task 2: Pack loader, three `pack.yaml` files and their check

**Files:**
- Create: `skills/bootstrap/scripts/packs.py`, `stack-packs/{fastapi,nestjs,nextjs}/pack.yaml`, `tests/bootstrap/test_packs.py`
- Modify: `scripts/check.py` (validate every pack), `stack-packs/README.md` (field reference)

**Interfaces:**
- Produces:
  - `load_packs(root: Path) -> dict[str, dict]`: id to pack, validated; raises `PackError`.
  - `pack_problems(pack: dict, options: set[str]) -> list[str]`.
  - `pack_for(stack: str, packs: dict) -> dict | None`: exact match of the option text against `matches`.
  - `command(pack: dict, name: str) -> str`: `shlex.join` of the argv, `""` when unset.
- `pack.yaml` keys:
  - `id` (equals the folder name);
  - `matches` (list of D2/C2 option texts);
  - `toolchain`: `{name: python-uv | node-pnpm, floor, check: argv}`;
  - `create`: `{kind: generator | template | none, run: [argv], after: [argv], drop: [glob]}`;
  - `commands`: any of install, dev, build, test, lint, format, typecheck, migrate, each an argv;
  - `health`: `{path, port}`.
- Matches:
  - fastapi: `FastAPI`;
  - nestjs: `NestJS`;
  - nextjs: `Next.js (React)`, `Next.js (full-stack)`.

- [ ] **Step 1: Failing tests** in `test_packs.py`:
  - `test_real_packs_load`: three ids; each `matches` entry is a real D2 or C2 option (read `data/questionnaire.yaml`).
  - `test_pack_for_exact_match`: `pack_for("FastAPI")["id"] == "fastapi"`; `pack_for("Django") is None`; `pack_for("fastapi") is None`.
  - `test_command_joins_argv`: `command(fastapi, "test") == "uv run pytest"`, or the value Task 1 settles on.
  - `test_unsafe_argv_rejected`: an element `"a;b"` gives a problem naming the pack and the command.
  - `test_generator_must_pin`: a `create.run` argv with no `==`, `@<digit>` or `_<digit>` version gives a problem.
  - `test_drop_always_covers_ours`: every generator pack's `drop` covers `AGENTS.md`, `.github/**`, `.claude/**`, `node_modules/**` and `.venv/**`.
- [ ] **Step 2:** Run `python3 -I -m unittest discover -s tests/bootstrap -p test_packs.py`. Expected: FAIL (no module).
- [ ] **Step 3:** Implement `packs.py`. Write the three `pack.yaml` files from Task 1's findings. Have `check.py` call `load_packs` and report each problem.
- [ ] **Step 4:** The tests pass, and `scripts/check.sh` passes.
- [ ] **Step 5:** Commit `feat(stack-packs): pack format, loader and the first three packs`.

### Task 3: `pack.*` values in templates, and pack files rendered with our layer

**Files:**
- Modify: `skills/bootstrap/scripts/conditions.py` (the clause id may be `pack.<name>`), `render.py` (`{{pack.<name>}}`), `generate.py` (`plan_repo` finds the pack and renders `stack-packs/<id>/files/`)
- Test: `tests/bootstrap/test_render.py`, `tests/bootstrap/test_generate.py`

**Interfaces:**
- Consumes: `load_packs`, `pack_for`, `command` (Task 2).
- Produces:
  - `render(text, profile, name, repo, pack_values: dict[str, str] | None = None)`.
  - `pack_values` keys: `pack.id`, `pack.toolchain`, `pack.health_path`, `pack.health_port`, and `pack.<command>` for each command.
  - Unset keys are absent. `{{pack.x}}` on an absent key raises `RenderError`, and `{{#if pack.x set}}` is false.
  - `plan_repo(..., packs: dict)`: for a repo of kind backend or web whose stack has a pack, adds `files/` at prefix `""`. For kind `apps`, adds each part's pack files at `apps/<kind>/`, and passes `pack_values` only when the repo has exactly one part with a pack.

- [ ] **Step 1: Failing tests**:
  - `test_pack_value_renders`: `render("{{pack.test}}", p, pack_values={"pack.test": "uv run pytest"}) == "uv run pytest"`.
  - `test_pack_if_set`: `"{{#if pack.lint set}}x{{else}}y{{/if}}"` gives `y` with no pack, and `x` with one.
  - `test_pack_value_missing_raises`.
  - `test_conditions_accept_pack_ids`: `parse("pack.toolchain = node and C1 = Yes")`.
  - `test_backend_repo_gets_pack_files`: the FastAPI repo plan contains `Dockerfile`, and the files Task 1 named for health and the test.
  - `test_monorepo_pack_files_under_apps` (Review Focus 4): an apps repo with FastAPI + Next.js has `apps/backend/Dockerfile` and `apps/web/Dockerfile`, and no `pack_values` (its `commands.sh` still has `TEST_CMD=""`).
  - `test_stack_without_pack_unchanged`: a Django profile renders byte-for-byte as before. Pin it with a small golden of `commands.sh` and `ci.yml`.
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement. The pack `files/` templates are written in Task 4; for now, use test-only pack fixtures under `tests/bootstrap/fixtures/packs/`.
- [ ] **Step 4:** All of `tests/run.sh` passes. The clinic golden is unchanged, because no real `files/` exist yet.
- [ ] **Step 5:** Commit `feat(bootstrap): pack values and pack files in generation`.

### Task 4: Templates use the pack; the three packs' files

**Files:**
- Modify:
  - `templates/common/.claude/hooks/commands.sh.tmpl`
  - `lefthook.yml.tmpl`
  - `Makefile.tmpl`: `setup` runs `install`; add targets `dev test lint format typecheck build`, each only when set
  - `.claude/settings.json.tmpl`: `Bash(make test)` and `Bash(make lint)` in `allow` when J10 = Standard and the command is set
  - `CLAUDE.md.tmpl`: the Commands list
  - `README.md.tmpl`: the "start the app" section, or the by-hand note when no pack
  - `.claude/skills/project-conventions/SKILL.md.tmpl`: points to `docs/stack-conventions.md` when a pack is set
  - `.github/workflows/ci.yml.tmpl`: per job, a setup block chosen by `pack.toolchain` (`astral-sh/setup-uv` or `pnpm/action-setup` plus `actions/setup-node`), then the command; "set this up" when unset
- Create: `stack-packs/{fastapi,nestjs,nextjs}/files/`:
  - `Dockerfile.tmpl`, only when F11 starts with "Dockerfile per app"; Next uses `output: "standalone"`;
  - the health route and its first test (from Task 1);
  - `docs/stack-conventions.md.tmpl`.
- Modify: `tests/bootstrap/golden/clinic/` (regenerate with `UPDATE_GOLDEN=1`), `tests/bootstrap/test_hooks.py` where it asserts the empty commands.

- [ ] **Step 1: Failing tests** in `test_generate.py`:
  - `test_fastapi_commands_rendered`: the api repo's `commands.sh` has `TEST_CMD="uv run pytest"` (or Task 1's value); `ci.yml` has no "set this up" in the jobs whose command is set; `settings.json` allow has `Bash(make test)`.
  - `test_ci_yaml_parses_for_each_pack`: `yaml.safe_load` on each rendered `ci.yml`.
  - `test_health_path_matches_pack`: the rendered health file contains `health.path`.
  - `test_shell_values_quoted`: each rendered command line in `Makefile` and `lefthook.yml` equals `command(pack, name)`.
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement. Then run `UPDATE_GOLDEN=1 python3 -I -m unittest discover -s tests/bootstrap -p test_generate.py -k test_golden_tree_matches`. Read the golden diff: only the api and web repos change, and the mobile and infra repos keep "set this up".
- [ ] **Step 4:** `tests/run.sh` and `scripts/check.sh` pass. Run `shellcheck` on the rendered `commands.sh` if it is installed.
- [ ] **Step 5:** Commit `feat(stack-packs): commands, CI, Makefile and files for FastAPI, NestJS and Next.js`.

### Task 5: `stackpack.py`: plan, then run the generator after consent

**Files:**
- Create: `skills/bootstrap/scripts/stackpack.py`, `tests/bootstrap/test_stackpack.py`, `tests/bootstrap/fixtures/packs/fake/` (a pack whose generator is `python3 -I fake_gen.py <out>`, offline)

**Interfaces:**
- CLI:
  - `stackpack.py plan --profile P --out O` prints JSON `{repos: [{name, path, pack, prefix, toolchain_ok, missing, commands: [str], status}]}`.
  - `status` is one of: `ready`, `no-pack`, `toolchain-missing`, `done` (marker present), `template` (batch 3), `none`.
- CLI: `stackpack.py run --profile P --out O --repo NAME --yes`:
  - runs `create.run`, then `create.after`, in a fresh `tempfile.mkdtemp()`;
  - copies every file not matched by `drop` and not already in the repo (at `prefix`);
  - writes `.buildstrata/stack.json`: `{pack, run, after, copied, dropped, date}`;
  - prints the same as JSON.
  - Exit codes: 0 ok; 1 the generator failed (nothing copied); 2 toolchain missing or no `--yes`; 3 already done (marker present).
- Produces: `toolchain_problems(pack) -> list[str]` (runs `toolchain.check`, compares against `floor`).

- [ ] **Step 1: Failing tests** (all offline, using the fake pack):
  - `test_plan_lists_pack_and_commands`.
  - `test_run_needs_yes`: exit 2, repo unchanged.
  - `test_missing_toolchain` (Review Focus 1): the `check` argv points at a missing binary; plan says `toolchain-missing`; `run --yes` exits 2.
  - `test_generator_failure_copies_nothing` (Review Focus 2): the fake exits 1; no new files; no marker.
  - `test_ours_wins_and_drop` (Review Focus 5): the fake writes `README.md`, `AGENTS.md`, `node_modules/x` and `src/app.py`. The repo's `README.md` is unchanged, `src/app.py` is copied, and `dropped` lists the other three.
  - `test_second_run_is_noop` (Review Focus 3): exit 3.
  - `test_monorepo_prefix`: an apps repo copies into `apps/backend/`.
  - `test_temp_dir_removed`.
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement. Use `subprocess.run(argv, cwd=tmp, check=False, timeout=900, stdin=DEVNULL)`, never `shell=True`. Copy with the same symlink guards as `generate.py`'s `_write`.
- [ ] **Step 4:** The tests pass, and so does `tests/run.sh`.
- [ ] **Step 5:** Commit `feat(bootstrap): stackpack.py runs a pack's generator after consent`.

### Task 6: Bootstrap asks once, then runs the packs

**Files:**
- Modify: `skills/bootstrap/SKILL.md` (Step 9: one line pointing to the reference), `skills/bootstrap/references/generation.md` (new sub-step "Start the apps", between Step 9.1 and the first commit), `tests/bootstrap/build_evals.py` and `evals.json` (the clinic-generate eval answers the new question "Yes, run them"), `tests/bootstrap/grade.py` (new assertion: the transcript shows the generator commands before running them)

- [ ] **Step 1:** Write the sub-step:
  - Run `stackpack.py plan`. If any repo is `ready`, show each repo's exact commands and ask one AskUserQuestion: "Run these generators now?" with the options "Yes, run them" and "No, I'll start the apps by hand". (Ruling R31 removed the "(Recommended)" mark: this is consent to run downloaded code, so neither option is marked.)
  - On yes, run `run --yes` per repo; exit 1 shows the error and moves on.
  - List `toolchain-missing` repos with what to install.
  - Never run a generator without that answer.
- [ ] **Step 2:** Add the grade assertion. Rebuild `evals.json` with `python3 -I tests/bootstrap/build_evals.py`. `tests/run.sh` passes (`test_evals` checks the eval file).
- [ ] **Step 3:** Run the clinic-generate eval with and without the skill (in the local, gitignored eval workspace), and grade with `python3 -I tests/bootstrap/grade.py <run_dir> --eval clinic-generate`. Expected: the new assertion passes with the skill. Record the counts for the PR.
- [ ] **Step 4:** Run the `skill-reviewer` agent on `skills/bootstrap`, and fix what it reports.
- [ ] **Step 5:** Commit `feat(bootstrap): ask once, then start the apps from their stack packs`.

### Task 7: Smoke test per pack, docs, PR

**Files:**
- Create: `tests/stackpacks/smoke.py` (not run by `tests/run.sh`), `.github/workflows/stack-packs.yml`
- Modify: `docs/adr/0009-…md` (the install sentence from Global Constraints), `README.md` ("What bootstrap generates": apps start for FastAPI, NestJS and Next.js), `docs/roadmap.md` (stack-pack row: "Batch 1 built"), `docs/maintainers/ci.md`

- [ ] **Step 1:** `smoke.py <pack-id>` does the following, exiting non-zero on the first failure and printing the step:
  1. builds a one-repo profile from `tests/bootstrap/fixtures/profile-approved.yaml` with that stack;
  2. runs `generate.py`, then `stackpack.py run --yes`;
  3. runs `install`, then `test`;
  4. starts `dev` in the background, polls `http://127.0.0.1:<port><health.path>` for 60 s and expects a 200;
  5. stops the server.
- [ ] **Step 2:** Run it locally for all three packs. Expected: exit 0 each. Paste the output into the PR.
- [ ] **Step 3:** Add the workflow `stack-packs.yml`:
  - `on: schedule` (weekly), `workflow_dispatch`, and `pull_request` with `paths: [stack-packs/**, skills/bootstrap/scripts/stackpack.py]`;
  - a matrix over the three packs;
  - pinned actions, `permissions: contents: read`, `persist-credentials: false`.
- [ ] **Step 4:** Update the docs. Run `tests/run.sh`, `scripts/check.sh` and `claude plugin validate .`, then the `oss-hygiene-auditor` agent.
- [ ] **Step 5:** Commit `ci(stack-packs): weekly smoke test per pack` and `docs: stack packs batch 1`. Push, and open the PR from the template: summary marked as agent-written, human-review box unticked, "Merge danger: one-way (pack.yaml format)". Never merge.
