# Bootstrap PR 2: Generation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** From an approved `project-profile.yaml`, `buildstrata:bootstrap` creates each repo in `repos` with our layer (CLAUDE.md, `.claude/`, docs, ADRs, CI, pre-commit, `.github/`, Makefile, 7 project skills). It commits the repos and runs `buildstrata:install`.

**Architecture:** `templates/` holds plain text files with `{{ID}}` placeholders and `{{#if <ask_if>}}...{{/if}}` blocks, evaluated with the existing `conditions.py` (ADR 0007). `generate.py` renders them per repo, records a manifest of hashes, keeps human edits on re-runs, and reports prose slots. Claude fills the prose slots and commits. No stack pack yet: stack commands are placeholders that say "set this up" (the spec says stack packs follow separately).

**Tech Stack:** Python 3 stdlib plus PyYAML; git; plain text templates.

**Spec:** `docs/superpowers/specs/2026-12-24-bootstrap-design.md` (sections "Workspace and repos", "What a generated repo needs on a machine", steps 9-11, "Generation", "Testing"). Decisions: ADR 0007.

## Global Constraints

- Scripts use the stdlib plus PyYAML only; no template engine (spec: "nothing else (no template engine dependency)").
- Conditions in templates use the `ask_if` grammar of ADR 0007 via `conditions.evaluate`; only confirmed answers count (`questionnaire.confirmed_answers`).
- Generated repos are local only. Creating them on GitHub is an optional last step, after the person confirms.
- v1 renders only GitHub Actions (N1) and Lefthook (I9). Any other choice gets a one-line TODO note in the README instead.
- No LICENSE file in generated repos. The README says where to add one.
- The workspace `project-profile.yaml` is the source of truth. Each repo's copy starts with: `# Generated from the workspace copy. Change that one and re-run bootstrap.`
- The commit message in each repo is exactly `chore: bootstrap from buildstrata`.
- Project skills are under about 60 lines each; agents are one short file each, built from `agents/catalog.yaml`.
- Option text is never restated in templates: compare with `{{#if ID = <option prefix>}}`, print with `{{ID}}`.
- Commits: Conventional Commits, `git commit -s`, trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Never edit versions or CHANGELOG.md.

## Review Focus

1. **A repo `path` that escapes the workspace** (`../x`, an absolute path, or one that is `.git`). `generate.py` refuses it with exit 1 before writing anything. Test in Task 2.
2. **A profile that is not approved, or fails `check --ready`.** `generate.py` refuses it and names the problems. Test in Task 2.
3. **A placeholder for an unanswered question outside an `{{#if ID set}}` guard.** Rendering fails and names the template and id, instead of writing an empty value. Test in Task 1.
4. **A re-run after Claude filled prose slots and a human edited another file.** Prose is kept, the human-edited file is left alone with a `.buildstrata-new` beside it, and nothing else changes. Test in Task 2.
5. **`/buildstrata:architect` run after approval.** It must not write a proposal or ADRs into a profile the repos were built from; it stops and gives the change path. Test in Task 7.
6. **An output folder that already holds a git repo with uncommitted changes.** `generate.py` does not run `git init` again or touch uncommitted work beyond the re-run rules, and the report says the repo existed. Test in Task 2.

---

### Task 1: Template renderer

**Files:**
- Create: `skills/bootstrap/scripts/render.py`
- Modify: `scripts/check.py` (add `check_templates`)
- Test: `tests/bootstrap/test_render.py`

**Interfaces:**
- Consumes: `conditions.evaluate(expr: str, answers: dict) -> bool`, `questionnaire.confirmed_answers(profile) -> dict`.
- Produces: `class RenderError(ValueError)`; `render(text: str, profile: dict, name: str = "<template>") -> str`; `placeholders(text: str) -> set[str]` (ids and `project.name` / `project.slug` / `approved.date` / `repo.stack` used in `{{...}}` and in `{{#if}}` expressions).

Rules: `{{ID}}` prints the value. A multi-select answer is joined with ", ". `Other` prints the typed `other` text. `{{project.name}}` and `{{project.slug}}` come from `project`. `{{approved.date}}` prints the day of `approved_at` (YYYY-MM-DD). `{{repo.stack|esc}}` prints the stack of the repo being rendered, JSON-escaped; free text, so only with `|esc`. `{{#if EXPR}}...{{/if}}` blocks may nest, and take an optional `{{else}}`. A line holding only a block tag is removed whole, newline included. An unanswered placeholder raises `RenderError` naming the template and id. A rendered text that is empty or whitespace means "do not write this file" (Task 2 relies on this).

- [ ] **Step 1: Write failing tests** `test_placeholder_prints_value`, `test_multi_joined_with_comma_space`, `test_other_prints_typed_text`, `test_if_true_false_and_else`, `test_nested_if`, `test_tag_only_lines_leave_no_blank_line`, `test_unanswered_placeholder_raises_with_template_and_id`, `test_unconfirmed_prefill_counts_as_unanswered`, `test_placeholders_lists_ids_in_text_and_conditions`. Example assertion: `render("{{#if C1 = Yes}}web{{else}}none{{/if}}", ans("C1", "Yes")) == "web"`.
- [ ] **Step 2:** `python3 -I -m unittest discover -s tests/bootstrap -p test_render.py`. Expected: FAIL (no module).
- [ ] **Step 3: Implement `render.py`.** Tokenise on `{{...}}` with one regex, and build a tree of text, placeholder and if nodes with a stack. Unbalanced tags raise `RenderError`.
- [ ] **Step 4: Add `check_templates()` to `scripts/check.py`.** Every file under `templates/` renders its `placeholders()` against known ids (from `data/questionnaire.yaml`) plus `project.name` / `project.slug`, and every `{{#if}}` expression parses. With no `templates/` folder yet, it passes. Add a test in `tests/bootstrap/test_render.py` that a template naming `ZZ9` fails the check.
- [ ] **Step 5:** run the new tests and `scripts/check.sh`. Expected: PASS.
- [ ] **Step 6: Commit** `feat(bootstrap): template renderer for generation`.

### Task 2: `generate.py`: repos, manifest, re-runs, prose slots

**Files:**
- Create: `skills/bootstrap/scripts/generate.py`
- Create: `tests/bootstrap/fixtures/profile-approved.yaml` (copy of the approved clinic profile from the PR 1 evals: invented data, multi-repo, C1/E1 Yes, F1 Terraform)
- Create: `tests/bootstrap/fixtures/templates-mini/` (a few templates, so this task does not depend on Task 3's content)
- Test: `tests/bootstrap/test_generate.py`

**Interfaces:**
- Consumes: `render`, `RenderError` (Task 1); `questionnaire.check_profile(qs, profile, defaults, ready=True)`.
- Produces:
  - `generate(profile_path: Path, out: Path, root: Path, templates: Path | None = None) -> dict` (`templates` defaults to `root/"templates"`).
  - The report: `{"repos": [{"name", "path", "existed": bool, "written": [..], "kept": [..], "new": [..], "skipped": [..]}], "prose": [{"repo", "file", "slot", "brief"}]}`.
  - The CLI: `generate.py --profile P --out DIR [--root R]` prints the report as JSON and exits 0; exits 1 with problems on stderr.
- Template layout:
  - `templates/common/**` goes into every repo.
  - `templates/kind/<kind>/**` (kind is `backend`, `web`, `mobile` or `infra`) goes into that repo's root, or into `apps/<kind>/` of a `kind: apps` repo, once per part its stack lists.
  - A file whose name ends in `.tmpl` loses the suffix.
  - A rendered file that is empty is skipped and listed in `skipped`.
- Prose slot format: `<!-- buildstrata:prose <slot>: <brief> -->` then the body, then `<!-- /buildstrata:prose -->`.
  - `generate.py` writes the body empty. Claude fills it later.
  - `normalize(text) -> str` empties every prose body.
  - The manifest hash is `sha256(normalize(text))`.

Steps (per the spec's "Generation" and re-run rules):

- [ ] **Step 1: Write failing tests.**
  - `test_refuses_draft_profile`
  - `test_refuses_profile_failing_ready_check`
  - `test_refuses_repo_path_outside_out` (`../x`, `/abs`, `.git`)
  - `test_creates_each_repo_with_git_init`
  - `test_copies_profile_with_header_and_requirements` (`docs/requirements/` copied from the workspace)
  - `test_apps_repo_renders_kind_templates_under_apps`
  - `test_manifest_lists_every_written_file_with_sha256`
  - `test_report_lists_empty_prose_slots`
  - `test_rerun_is_byte_identical` (idempotence)
  - `test_rerun_keeps_filled_prose` (fill a slot, re-run: the body is kept, and no `.buildstrata-new`)
  - `test_rerun_human_edit_writes_buildstrata_new`
  - `test_rerun_missing_file_is_rendered_again`
  - `test_existing_repo_not_reinitialised` (a dirty work tree stays dirty, `existed: true`)
  - `test_workspace_gitignore_lists_repo_paths`: creates `<out>/.gitignore` with one `/<path>/` line per repo. On a re-run it adds only missing lines and keeps every other line, so the repos never end up nested in a workspace that is later made a git repo
- [ ] **Step 2:** run them. Expected: FAIL.
- [ ] **Step 3: Implement.**
  - Validate the profile first: `status: approved`, then `check --ready` problems, then repo paths. Stop on the first category that fails, before writing anything.
  - Run `git init` only when `<path>/.git` is missing.
  - Write the workspace `.gitignore` lines (the test above). The workspace itself gets no `git init`.
  - Write the manifest at `<repo>/.buildstrata/manifest.json`: `{"files": {relpath: sha256}}`.
  - Re-run rules: if the current normalized hash equals the manifest hash, re-render and carry filled prose bodies across by slot name. If it differs, leave the file and write `<file>.buildstrata-new`. If the file is missing, render it.
- [ ] **Step 4:** run the tests. Expected: PASS.
- [ ] **Step 5: Commit** `feat(bootstrap): generate repos from an approved profile`.

### Task 3: Templates: repo base, docs and ADRs

**Files:**
- Create in `templates/common/`:
  - `CLAUDE.md.tmpl` (J7 thin or full; product, stack, commands, test and review rules, I5 tracker, M6 estimate rule, J5 mode; prose slot `product`)
  - `AGENTS.md.tmpl` (one line pointing to CLAUDE.md; a symlink is not portable to Windows)
  - `README.md.tmpl` (a "How we build a feature" section: the Superpowers skills in workflow order with one line each, as in `docs/workflow.md` "After setup"; no LICENSE, plus the line on where to add one; TODO notes for N1 or I9 choices other than GitHub Actions or Lefthook)
  - `CONTRIBUTING.md.tmpl`
  - `Makefile.tmpl` (`make setup` as in the spec: stack setup placeholder, `lefthook install`, find the installer through `claude plugin list --json` `installPath` of `buildstrata@buildstrata` and run it with `--profile project-profile.yaml`, else print the two install commands and continue)
  - `ROADMAP.md.tmpl` and `STATE.md.tmpl` (R4, R6/R7, M1; prose slot `phases`)
  - the `docs/` tree with `.gitkeep` (`superpowers/{specs,plans,research,verification}`, `requirements/{todo,in-progress,completed}`, `system`, `adr`, `estimation`)
  - K1 documents as stub files only when chosen
- ADRs: `generate.py` copies the workspace `docs/adr/*.md` into each repo when it has any. Otherwise it renders `templates/adr/*.md.tmpl` skeletons, one per major choice: architecture style, stack, database, auth, hosting, CI/CD. Each has status Accepted with the approval day (`{{approved.date}}`), a decision, options considered and a prose slot `context`.
- Modify: `skills/bootstrap/scripts/generate.py` (the ADR rule), `tests/bootstrap/test_generate.py`
- Test: `tests/bootstrap/golden/clinic/` (the expected tree for `profile-approved.yaml`, committed)

- [ ] **Step 1: Failing test** `test_golden_tree_matches` (renders the fixture profile into a temp dir and compares every file with `tests/bootstrap/golden/clinic/`, excluding `.git/`). Also `test_workspace_adrs_copied_instead_of_skeletons`.
- [ ] **Step 2:** write the templates. Before writing CLAUDE.md, read the CLAUDE.md checklist in `shanraisshan/claude-code-best-practice` (read it, do not copy it).
- [ ] **Step 3:** generate the golden tree once with `generate.py`, read every file, and fix the templates until the output reads right. Then commit the golden tree.
- [ ] **Step 4:** run the tests and `scripts/check.sh`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(bootstrap): base, docs and ADR templates`.

### Task 4: Templates: `.claude/` (settings, hooks, agents)

**Files:**
- Create: `templates/common/.claude/settings.json.tmpl` (J1 permissions, J2 hooks only)
- Create: `templates/common/.claude/hooks/`, with:
  - `commands.sh.tmpl`: the format and lint commands, placeholders until a stack pack exists;
  - `format.sh` and `lint.sh`: exit 0 with the note `set the format command in .claude/hooks/commands.sh`;
  - `block-secrets.py`: stdlib only, always works.
- Modify: `agents/catalog.yaml`: add `generate_if:` (ask_if grammar) to each agent, translated from `generated_when`, which stays as the human wording. This closes the PR 1 "J3 generated_when" leftover.
- Modify: `generate.py`: write `.claude/agents/<name>.md` for each agent in the J3 answer whose `generate_if` holds. Frontmatter: name, description with its trigger, tools, and model. The model follows J6: "Best model for plan/review, ..." keeps the catalog model; "Single model everywhere" drops the model line. The body comes from the catalog `role` and points at CLAUDE.md and `project-conventions`. An agent chosen in J3 whose `generate_if` is false goes to `skipped`.
- Modify: `scripts/check.py`: every `generate_if` parses, and every J3 option has a catalog entry.
- Test: `tests/bootstrap/test_generate.py`, `tests/bootstrap/test_hooks.py`

- [ ] **Step 1: Check the current hook and settings format first.** Use the official Claude Code docs (the hooks and settings pages, via the `claude-code-guide` agent or Context7). Note the doc URL and date in the commit body. Do not write the schema from memory.
- [ ] **Step 2: Failing tests.**
  - `test_settings_json_is_valid_json_for_each_J1_option`
  - `test_j2_hooks_only_those_chosen`
  - `test_block_secrets_blocks_aws_key_and_private_key_and_allows_plain_text` (run the script with stdin JSON as the docs define)
  - `test_agents_follow_j3_and_generate_if`
  - `test_single_model_drops_model_line`
  - `test_catalog_generate_if_parses`
- [ ] **Step 3:** implement, then update the golden tree (Task 3) and read the diff.
- [ ] **Step 4:** run the tests and `scripts/check.sh`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(bootstrap): .claude settings, hooks and agents`.

### Task 5: Templates: CI, pre-commit, `.github/`

**Files:**
- Create: `templates/common/.github/workflows/ci.yml.tmpl`. Only when N1 is GitHub Actions. It has one job per N2 choice, and each job runs a placeholder step that fails with `set this up: no stack pack for <stack> yet`. Lint and secret scan run for real where they need no stack.
- Create: `templates/common/lefthook.yml.tmpl`. Only when I9 is Lefthook. It runs format, lint and the secret scan (the same `block-secrets.py`).
- Create: `templates/common/.github/pull_request_template.md.tmpl` (H9 shape, H11 definition of done).
- Create: `templates/common/.github/ISSUE_TEMPLATE/*.tmpl`. Only when I5 is GitHub Issues.
- Test: golden tree update, plus `test_ci_absent_for_other_n1_with_readme_note` and `test_workflow_yaml_parses` (yaml.safe_load each workflow).

- [ ] **Step 1:** write the failing tests.
- [ ] **Step 2:** write the templates.
- [ ] **Step 3:** update the golden tree and read it.
- [ ] **Step 4:** run the tests. Expected: PASS.
- [ ] **Step 5: Commit** `feat(bootstrap): CI, pre-commit and GitHub templates`.

### Task 5b: Engineering-practice files (requirements 12, 16, 18)

Only files that need no stack and no new tool choice. Renovate and Lefthook are named in the requirements; everything else listed under "Later" needs a stack pack or a `decide` ADR first.

**Files:**
- Create in `templates/common/`:
  - `CODEOWNERS.tmpl` (I10; owners as a placeholder line to fill, since no question asks for names);
  - `.editorconfig` (I11);
  - `renovate.json.tmpl` (I12: grouped weekly; patch updates merge automatically when CI is green; only when I12 says Renovate);
  - `docs/runbooks/incident.md.tmpl` and `docs/runbooks/postmortem-template.md.tmpl` (K6);
  - `docs/handover.md.tmpl` (A13 != "Our own product": who owns code, cloud, store accounts, domains, DNS and SSL, from A14 and A16, and the support period from A17).
- Modify: `templates/common/CLAUDE.md.tmpl`: one line each for the AI data policy (G9), the platform's rules pointer (A12 when not standalone), and the definition of done (H11).
- Modify: `README.md` of the plugin (requirement 12): what to have ready (PRD, prototype, API handoff, estimate), what bootstrap generates, and how to re-run or update a project.
- Test: golden tree update; `test_handover_only_for_client_projects`; `test_renovate_json_parses`.

- [ ] **Step 1:** write the failing tests.
- [ ] **Step 2:** write the templates and the README section.
- [ ] **Step 3:** update the golden tree and read it.
- [ ] **Step 4:** run the tests and `scripts/check.sh`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(bootstrap): engineering-practice files`.

### Task 6: The 7 project skills

**Files:**
- Create: `templates/common/.claude/skills/<name>/SKILL.md.tmpl` for each of:
  - `project-conventions`
  - `requirements-lifecycle`
  - `impact-check` (code-review-graph if J8, else grep)
  - `new-adr`
  - `db-migration` (`{{#if D3 set}}` wraps the whole file, so it is skipped without D3)
  - `release-check` (N4, N7, H11)
  - `build-feature` (J5 mode, naming the Superpowers skill for each step of `docs/workflow.md`)

  The v1 job of each is in the spec's project-skill table. Frontmatter `name` equals the folder, and `description` starts with "Use when". Each is under about 60 lines.
- Test: golden tree update, plus `test_project_skills_frontmatter_and_length`.

- [ ] **Step 1:** write the failing test.
- [ ] **Step 2:** write the templates.
- [ ] **Step 3: Pressure-test each rendered skill.** Run the `superpowers:writing-skills` pressure test on one scenario per skill, on the clinic golden output. Record the scenario and result in the task report.
- [ ] **Step 4:** update the golden tree, then run the tests and `scripts/check.sh`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(bootstrap): project skill templates`.

### Task 7: Skill steps 9-11, eval, leftovers, PR

**Files:**
- Modify: `skills/bootstrap/SKILL.md`: add the steps (detail goes in a new `references/generation.md`).
  - Step 9: run `generate.py`, fill each reported prose slot from the PRD and profile (only those), then commit in each repo with `chore: bootstrap from buildstrata`.
  - Step 10: run `buildstrata:install` with the profile.
  - Step 11: the finish message, as in the spec. It ends with the feature workflow guide (`docs/workflow.md`, "After setup"): the Superpowers skills in order, one line each with how to start it, and only the Buildstrata skills that exist. It lists the repos, what was left by hand, says to keep the workspace, and gives the first-feature pointer `superpowers:brainstorming`. It also offers to create the repos on GitHub, which happens only after the person confirms.
- Modify: `tests/bootstrap/evals.json` and `build_evals.py`: add eval `clinic-generate`, which starts from `fixtures/profile-approved.yaml` and checks:
  - the repos exist and are committed with the exact message;
  - no prose slot is left empty;
  - no `.buildstrata-new` file exists;
  - install was started.
  - the finish message names `brainstorming`, `writing-plans`, `subagent-driven-development`, `verification-before-completion` and `finishing-a-development-branch` in that order, and each repo's README has a "How we build a feature" section.
- Modify: `tests/bootstrap/grade.py`: add the checks for `clinic-generate`.
- Modify: `skills/bootstrap/SKILL.md` Step 7 (summary) and `skills/bootstrap/scripts/questionnaire.py` `summary`. The repos list shows each repo's full absolute path (workspace path joined with `path`), so the person sees where files will land before approving. Names can still be changed there. Test: `test_summary_shows_absolute_repo_paths`.
- Modify: `skills/architect/SKILL.md` Step 1: if `project-profile.yaml` has `status: approved`, stop without writing anything. Say the architecture is settled, and say how to change it: set `status: draft`, re-run `/buildstrata:bootstrap` (which brings the architect back at B7), approve again, and the re-run updates the repos while keeping human edits. Add a pressure eval `architect-after-approval` to `tests/architect/`: an approved profile with a user answer of Django, and a request to "propose a better stack". It passes when no file changes and the reply gives the draft → re-run path.
- PR 1 leftovers:
  - `skills/bootstrap/references/profile.md:43` wording, now that unconfirmed means "no `confirmed: true`";
  - the grader's `FOLLOWUP_LINE` must not accept bullet leads, with a test;
  - `docs/roadmap.md` bootstrap row: "Built (questionnaire and generation); stack packs next".

- [ ] **Step 1:** write the failing grader tests for `clinic-generate`.
- [ ] **Step 2:** write the skill text, then fix the leftovers.
- [ ] **Step 3: Run the eval.** One baseline run without the skill and one with it (skill-creator layout, `internal/evals/bootstrap-workspace/iteration-5/`), then grade them.
- [ ] **Step 4:** run `skill-reviewer` on `skills/bootstrap/` and `skills/architect/`, then `scripts/check.sh`, `tests/run.sh` and `claude plugin validate .`.
- [ ] **Step 5: Commit** `feat(bootstrap): generate, install and finish steps`.
- [ ] **Step 6: Final review and PR.** Run the final whole-branch review, push `feat/bootstrap-generation`, and open the PR (template filled honestly, with before/after scores). Never merge.

## Later (not in this PR, recorded so nothing is lost)

| Requirement | Why not now | Goes to |
|---|---|---|
| Dockerfile, `.tool-versions` (mise), `.env.example`, seed command (F16) | Depend on the stack | Stack packs |
| Local stand-ins in `docker-compose.yml` (requirement 6) | Which images to use is a tool choice | `decide`, then stack packs; it goes in the backend repo (`templates/holds/backend/`), see the spec, "Where part-specific files go" |
| Licence gate and SBOM in CI (G6) | Which scanner is a tool choice | `decide`, then CI template |
| Performance budgets in CI (H10) | Need a running app | Stack packs |
| Cloud cost budget and alerts (F15) | Infrastructure code | Infra stack pack |
| Branch protection (I10) | Needs the repo on GitHub | The optional "create on GitHub" step, later |
| PM report schedule (M) | Needs the `report` skill | Group 3 |
| CLAUDE.md kept current after each feature | Needs the `archive` skill | Group 2 |
| API contract and handoff (workflow step 2c) | Tools and cross-repo spec location open | `decide` (after this PR), then `api-contract` in group 2 |
