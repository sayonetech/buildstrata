# Generating the repos (SKILL.md Steps 9-11)

Run from the workspace: the folder that holds the approved `project-profile.yaml`.

## Step 9: Generate, fill the prose, commit

### 1. Run the generator

```bash
python3 -I <this skill's folder>/scripts/generate.py --profile project-profile.yaml --out .
```

- **Exit 1**: it prints one problem per line on stderr and touches no repo. Show them. Most mean the profile is not ready: run `check`, settle what it prints through the questionnaire (status back to `draft`, then approve again; SKILL.md Step 1.3). Never edit generated files to get past a problem.
- **Exit 0**: it prints a JSON report:

| Key | Holds |
|---|---|
| `repos[]` | One entry per repo: `name`, `path`, `existed` (it was a git repo already), `written`, `kept`, `new`, `skipped`, `stale` |
| `prose[]` | Every prose slot still empty: `{repo, file, slot, brief}` |

It runs `git init` in each new repo, on a `main` branch (the generated workflows' push triggers name it); it never commits.

`--dry-run` prints the same report, plus `"dry_run": true`, `gitignore` (the lines it would add) and, per repo, `unchanged` (files it would render to the same bytes), and writes nothing. It accepts a draft that passes `check --ready`, deriving `project` from A1 in memory as approval will. `scripts/preview.py` (SKILL.md Step 7.4) runs it with `stackpack.py plan --draft` and the installer's `--dry-run`, and prints the short summary shown before approval.

**The infrastructure starter** (ADR 0025). When F1 is Terraform or OpenTofu and F2 is AWS, GCP or Azure, the repo that holds the infrastructure (the `kind: infra` repo, or `infra/` of a single-repo monorepo) also gets a starter it can plan on the first day: one root module with `env/<env>.tfvars` and a backend file per F4 environment (named as the deploy workflow's GitHub environments: `production`, not `prod`), a `bootstrap/` root for the state, the image registry and the GitHub OIDC identities, `.github/workflows/infra.yml`, and `make` targets (`tf-*` in a monorepo). On AWS, F3 picks the compute. Names match what the deploy workflows look for (`<slug>-<app>` services and images, `<slug>-<env>` cluster and database). What it does not build is a TODO in its README. Another F1 or F2 has no tested starter: `made-packs.md`. Until a pack is made for it, the README says the code is missing. F2 = "Not yet (local only)" (ADR 0039) gets no infra repo, no deploy workflows, and "Not hosted yet" in CLAUDE.md, docs/deploy.md and ADR 0005. Do not edit the generated Terraform to make it plan: the bootstrap README lists the values a person fills in (`bootstrap.tfvars`, the `CHANGE_ME` in each backend file).

### 2. Start the apps

**Programs first (ADR 0024).** A generator needs its toolchain (uv, Node.js and pnpm, Go, Rust...), and an old one fails it part-way. Never in the demo. Before the plan below, do `buildstrata:install`'s step 1 here, as that skill describes it (the script is `<buildstrata>/skills/install/scripts/programs.py`, `<buildstrata>` being this plugin's folder, two levels above this skill's): one question, `Install the missing programs now?`, asked at most once in this bootstrap. Its ☐ lines, what is still missing, skipped programs and "Open a new terminal" go under **Left by hand** in Step 11. The plan below finds what was just installed without a new terminal: `stackpack.py` searches the same folders.

A stack pack creates the app in one of two ways. A `generator` pack runs the framework's official generator: third-party code, downloaded from the network, running as the person with their environment variables (tokens included). So the person sees the commands and agrees before anything runs. A `template` pack runs nothing: generate.py already wrote its starter, unless it held it back (`app-exists`).

```bash
python3 -I <this skill's folder>/scripts/stackpack.py plan --profile project-profile.yaml --out .
```

It runs no generator and changes nothing, and prints `{"repos": [...]}`: one entry per part of each repo (an `apps` repo has one per part, told apart by `prefix`), with `name`, `pack`, `status`, `missing` and `commands`. **Exit 2**: show what it printed, run no generator, and go on with the prose slots.

| `status` | Do |
|---|---|
| `ready` | Offer it (below) |
| `toolchain-missing` | List the part with each line of `missing`: what to install. Its commands are not offered (the repo's `ready` parts still are); once installed, running bootstrap again offers them |
| `done` | Already started: say so |
| `app-exists` | The folder already has an app (`pyproject.toml`, `package.json`, `manage.py`, `Gemfile`, `pom.xml`, `build.gradle`, `build.gradle.kts`, `go.mod`, `Cargo.toml`, `pubspec.yaml` or `composer.json`). A `generator` pack's app: left as it is, nothing is run; say so. A `template` pack's, when generate.py wrote none of its starter there before (decided at the first run that has no record of it, and recorded in `.buildstrata/manifest.json`; the record stands on later runs, even if the app is removed): only the pack's starter (its app code) is held back for that part; its `.gitignore`, Docker files and conventions doc are written as usual (an existing one is kept); name the held-back files, the ones step 1's report lists under `skipped` |
| `template` | The starter is written by generate.py; nothing to run |
| `no-pack`, `none` | Nothing to run, and the README names the app as missing. Not in the profile's `by_hand` yet: ask as `made-packs.md` says |

When the Go or Rust pack held its starter back, put these under **Left by hand** in the Step 11 message:

- The Dockerfile and `.dockerignore` Buildstrata wrote there assume the starter: the binary answers `app healthcheck`. Go: `package main` in that folder, and `.dockerignore` (and a `.gitignore` Buildstrata wrote) exclude a root `app` path. Rust: a binary named `app`, built from `Cargo.toml`, `Cargo.lock` and `src/` only. They may need editing for their app.
- Rust with a `Cargo.toml` but no `Cargo.lock`: install, build, test, lint and typecheck pass `--locked` and fail. Run `cargo generate-lockfile` there and commit the file (if their `.gitignore` ignores `Cargo.lock`, remove that line).
- The held-back decision stays. If that app file was not theirs (a stray file, or a first run that stopped part-way): remove it and that part's entry under `starters` in `.buildstrata/manifest.json`, then run bootstrap again.

A repo is offered when a part is `ready`. A `toolchain-missing` part of the same repo does not hold the others back: `run` skips it, names it under `skipped` in its JSON, and runs the ready parts. Say which parts will be skipped and what to install for them. No repo with a `ready` part: go on without asking.

In your reply, say that the generators run with the person's environment variables, tokens included, and show the `commands` of the `ready` parts of each offered repo (not of `done` or other parts), exactly as printed, one per line under the repo's name (and `prefix`). Then ask `Run these generators now?` with AskUserQuestion, on a screen of its own, with the exact options `asking.md` (The skill's own screens) gives for it, marking neither option.

**Never run a generator without that yes**, given to this question after the commands were shown. Approving the profile, "set everything up" or a hurry is not it. No, or no answer: run nothing; the README of each offered repo says the app is then created by hand ("Start the app", or "Apps" in an `apps` repo).

**Yes**: once for each offered repo. It downloads packages and each command may take 15 minutes, longer than a tool call can: run it with the Bash tool's `run_in_background` and wait for it to finish before the next step.

```bash
python3 -I <this skill's folder>/scripts/stackpack.py run --profile project-profile.yaml --out . --repo <name> --yes
```

| Exit | Means | Do |
|---|---|---|
| 0 | It prints `{"repo", "parts": [...]}`; each part lists the files `copied`. Empty `parts`: nothing to do | Go on |
| 1 | A generator failed. `run` stops at the first failed part: that part copied nothing, parts before it stay copied (their files are in the printed `parts`), parts after it are not tried | Show the error, list the failed and untried parts in the finish message, then go on with the next repo. A pack made for this project: correct it and run again first (`made-packs.md`, section 3) |
| 2 | Refused; nothing ran | Show what it printed, then go on with the next repo |
| 3 | Already started, or the app's files are already there | Say so |
| None: killed or timed out | The repo may hold part of a copy | Show `git -C <path> status`, repair nothing, leave that repo uncommitted, and name it under "Left by hand" |

**After the last repo, whatever the answer was** (also when nothing was offered, `plan` exited 2 or the person said no; not in a demo), bring each README up to date:

```bash
python3 -I <this skill's folder>/scripts/stackpack.py notice --profile project-profile.yaml --out .
```

It runs no generator. In each repo with an app that is not created yet, it writes "Not finished yet" at the top of the README: the app, what this machine is missing, and how to finish it. It takes that out once the app is there. For each path in `not_written` (a README the person edited), say the same in the finish message instead. In an `apps` repo the unfinished app's `make` targets, tasks and CI steps are skipped with that message, so the other apps' checks pass (#122). One limit: a Shopify app has no dev container, so `docker compose` builds its Dockerfile, and `make up` fails until that app exists; nothing has to be generated again once the app exists. On a re-run `generate.py` renders that README without the notice first, so the preview lists it under changed; that is expected.

**An app from a pack made for this project** (`stack-packs/` in the workspace): check it now, before `notice`, as `made-packs.md` (section 3) says. **Server-rendered pages and "PWA only"** are added to their app now too (section 4).

No repair by hand of a tested starter: do not run its generator yourself or write its files. The failed app is left for the person.

### 3. Fill the prose slots

A slot is `<!-- buildstrata:prose <slot>: <brief> -->`, then the body, then `<!-- /buildstrata:prose -->`. For each entry in `prose`, and only those, write the body of that slot in `<repo path>/<file>` as its brief asks:

- Sources: the PRD and other files in `docs/requirements/`, the estimate in `docs/estimation/`, and the profile. Nothing else.
- Copy requirement text, IDs, hours and dates exactly; never recompute or reword them.
- Something the sources do not say: one line `TODO: <what is missing>`. Never invent people, phone numbers, accounts or keys.
- Keep both markers. Edit nothing outside a slot: generated text outside the slots is the generator's, and the manifest tells a person's edit from it.
- A slot that is already filled is not in `prose`; leave it.

### 4. Make the first commit

For each repo in `repos[]` that has no commit yet (`git -C <path> rev-parse --verify HEAD` fails), except one whose `run` was killed or timed out:

1. Create its Terraform lock files (#134), so they are in the first commit. Not in a demo (the script prints `{}` there). It takes about ten minutes (provider downloads, well over 1.5 GB), longer than one tool call: say so, run it in the background, and wait for it to finish:

   ```bash
   python3 -I <this skill's folder>/scripts/tf_lock.py <path>
   ```

   - `{}`: no Terraform starter in this repo.
   - `{"locked": [...]}`: both lock files are there; they are committed with the rest.
   - `{"left": "<why>"}`, or no JSON line (killed, or a non-zero exit): not made. Commit no `.terraform.lock.hcl` from this run, and put the README's "First day" step 2 under **Left by hand**, with the reason.
2. Make the first commit:

   ```bash
   git -C <path> add -A -- . ':(exclude,glob)**/*.buildstrata-new'
   git -C <path> commit -m "chore: bootstrap from buildstrata"
   ```

A `<file>.buildstrata-new` is never committed (#165). `generate.py` and `check` delete one that is the same as its file; one that is still there differs from it: name it under **Left by hand** with what to do (Re-runs, below).

A repo with `existed: true` and no commits (an empty repo the person made) gets this first commit too, but files already in it are theirs: stage only the generated files: those in its `written` list and `.buildstrata/manifest.json` (paths from the repo root), for each part that `run` printed, its `copied` files and `.buildstrata/stack.json`, what `made-packs.md` added (`.buildstrata/check.json`, the lockfile, the files of an addition) (paths under that part's `prefix`; in a resumed session take `copied` from `<prefix>.buildstrata/stack.json`), and the paths `tf_lock.py` printed under `locked` (from the repo root). Leave the rest unstaged, and name them in the finish message.

The message is exactly that. If git refuses because `user.name` or `user.email` is not set, show git's message and the two `git config --global` commands it names, leave that repo uncommitted, and say so in the finish message.

A repo that already has commits (a re-run): commit nothing, the app's files included. The person reviews `git status` and `git diff` and commits.

### Re-runs

The report says what happened to each file. Tell the person what to do with each kind; never do it for them:

| Report key | Meaning | Tell the person |
|---|---|---|
| `kept` + `new` | They changed this file, so it was left as is; the new version is in `<file>.buildstrata-new` beside it | Compare the two, merge what they want into the file, then delete the `.buildstrata-new` file. The file stays theirs: later runs leave it alone and write a fresh `.buildstrata-new` when the rendered version differs |
| `stale` | The new answers no longer produce this file (for example `renovate.json` after switching to Dependabot); it is still on disk | Delete it by hand if it is no longer needed; it is listed on every run until it is gone |
| `skipped` | A template that does not apply to these answers, or a `template` pack's starter file held back because the app is already there | Nothing for a template that does not apply. Name the held-back starter files of an `app-exists` part (step 2) |

Never delete a stale file or a `.buildstrata-new` file, and never overwrite a kept file.

Requirements are copied into each repo on the first run only, and so are the workspace ADRs (only `docs/adr/*.md`; files set aside in `docs/adr/superseded/` are never copied, and when no ADR is left the repos get ADR skeletons, `Accepted` with the approval day): the repos move their requirements between folders, and a second copy would undo that. A requirement or ADR added to the workspace later needs a manual copy into each repo, at the same path under `docs/`.

## Step 10: Install

Invoke `buildstrata:install` from the workspace. When Step 9 ran its programs step in this conversation, it does not run that step again; its script reads `project-profile.yaml` there by itself, asks nothing and reports what it installed. Keep its ☐ steps (the first one loads the plugins with `/reload-plugins`) and its 🟡 Optional ones for the finish message. If it cannot start (exit 2), say why and go on: `/buildstrata:install` in the workspace, or `make setup` in a repo where `make` is installed, runs it again.

## Step 11: Finish

Show one message, in this order:

1. **Repos**: each repo's name, absolute path, kind and stack, and whether its first commit was made.
2. **Made for this project**: each app from a pack in the workspace's `stack-packs/`, what `check` passed, and that it is not a tested starter. Then **Left by hand**: starting each app that no generator started (declined, failed with its error, missing toolchain with what to install and "then run `/buildstrata:bootstrap` again here", not tried after a failure, or no generator), except a `template` part (its starter was written, or its app was already there), plus the points step 2 lists for a held-back starter; the `TODO` lines under "Not generated yet" in each README, and under "Not built yet" in each `docs/stack-conventions.md` (`apps/<kind>/docs/` in a repo with several apps); install's ☐ steps (loading the plugins first) and 🟡 Optional ones; the programs step's ☐ lines, what is still missing or was skipped, and "Open a new terminal" after an install; for each repo where `tf_lock.py` printed `left` (or no JSON line), the README's "First day" step 2, with the reason; any repo left uncommitted; the `.buildstrata-new` files left out of the first commit, and on a re-run the `stale` and `.buildstrata-new` files, with what to do (above); any `TODO:` written into a prose slot.
3. **Keep the workspace**: keep this folder (or make it a private repo of its own). Re-runs and updates start from its `project-profile.yaml`; the copy in each repo is only a copy. To change an answer: set `status: draft` in the workspace profile, run `/buildstrata:bootstrap` again, approve, and the re-run updates the repos while keeping human edits.
4. **Set up each repo** (ADR 0027), as below, once per repo with its path:

   ```
   Next: set up <repo>. This installs its tools and dependencies (no admin rights).
     cd "<absolute path>"
     macOS, Linux:  ./setup
     Windows:       .\setup.cmd
   ```

   Say "tools, dependencies and git hooks" only when I9 is Lefthook. `make setup` (where `make` is installed) also runs `./setup`, and installs the Claude plugins too.
5. **First feature**: start it with `superpowers:brainstorming`, in the repo the feature belongs to. If Superpowers did not install in Step 10, say first: run `/buildstrata:install` in the repo (or `make setup`, where `make` is installed) to install it.
6. **How we build a feature**, as below: one line per skill, `<skill>: <purpose> (start: …)`. Skill names are copied exactly. It names Superpowers skills and the project skills generated into each repo's `.claude/skills/`; name no `buildstrata:*` skill and no skill that is not built yet (the README guide also lists planned ones, marked "when installed"; this message does not).

```
How we build a feature (also in each repo's README and its build-feature skill):
1. superpowers:brainstorming: turns the idea into a spec a person approves, in docs/superpowers/specs/; requirements-lifecycle marks the requirement in progress (start: describe the feature, or /superpowers:brainstorming)
2. superpowers:writing-plans: turns the approved spec into small tasks, in docs/superpowers/plans/; impact-check's list goes into the plan (start: /superpowers:writing-plans)
3. superpowers:subagent-driven-development: works the plan task by task in a worktree, one commit per task, with project-conventions, new-adr, and db-migration where the repo has it (start: /superpowers:subagent-driven-development)
4. superpowers:test-driven-development: a failing test first for every task in step 3 (start: used by step 3; /superpowers:test-driven-development on its own)
5. superpowers:verification-before-completion: evidence for every acceptance criterion, in docs/superpowers/verification/; impact-check runs on the diff (start: /superpowers:verification-before-completion)
6. superpowers:requesting-code-review: a draft PR, the review, every finding fixed or answered (start: /superpowers:requesting-code-review)
7. superpowers:finishing-a-development-branch: merges as the review rule allows and cleans up; requirements-lifecycle closes the requirement, release-check runs before a release (start: /superpowers:finishing-a-development-branch)
8. build-feature: walks steps 1-7 in order, in any repo (start: /build-feature)
```

### Then offer GitHub

Last, ask this as a screen of its own, marking neither option:

| Question (exact) | Options (exact) |
|---|---|
| `Create these repos on GitHub?` | `No, keep them local`; `Yes, create private repos and push` |

Ask it only when F6 is "GitHub", and only about repos with no `origin` remote (`git -C <path> remote get-url origin` fails): on a re-run, repos already on GitHub are left out, and when none is left the question is not asked. For another git host, say the repos are local and creating them there is a manual step.

- **No, keep them local**: done.
- **Yes, create private repos and push**: run `gh auth status`. No `gh`, or not signed in: give the install or `gh auth login` command and stop. Otherwise ask in plain text `Which GitHub owner, your user or an organisation?` (suggest `gh api user --jq .login`), then for each committed repo without an `origin` remote: `gh repo create <owner>/<name> --private --source <path> --push`. A name already taken: report it and skip that repo. Never public, never without this yes.
