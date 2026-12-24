# Generating the repos (SKILL.md Steps 9-11)

Run from the workspace: the folder that holds the approved `project-profile.yaml`.

## Step 9: Generate, fill the prose, commit

### 1. Run the generator

```bash
python3 -I <this skill's folder>/scripts/generate.py --profile project-profile.yaml --out .
```

- **Exit 1**: it prints one problem per line on stderr and touches no repo. Show them. Most mean the profile is not ready: run `check`, settle what it prints through the questionnaire (status back to `draft`, then approve again). Never edit generated files to get past a problem.
- **Exit 0**: it prints a JSON report:

| Key | Holds |
|---|---|
| `repos[]` | One entry per repo: `name`, `path`, `existed` (it was a git repo already), `written`, `kept`, `new`, `skipped`, `stale` |
| `prose[]` | Every prose slot still empty: `{repo, file, slot, brief}` |

It runs `git init` in each new repo; it never commits.

### 2. Fill the prose slots

A slot is `<!-- buildstrata:prose <slot>: <brief> -->`, then the body, then `<!-- /buildstrata:prose -->`. For each entry in `prose`, and only those, write the body of that slot in `<repo path>/<file>` as its brief asks:

- Sources: the PRD and other files in `docs/requirements/`, the estimate in `docs/estimation/`, and the profile. Nothing else.
- Copy requirement text, IDs, hours and dates exactly; never recompute or reword them.
- Something the sources do not say: one line `TODO: <what is missing>`. Never invent people, phone numbers, accounts or keys.
- Keep both markers. Edit nothing outside a slot: generated text outside the slots is the generator's, and the manifest tells a person's edit from it.
- A slot that is already filled is not in `prose`; leave it.

### 3. Make the first commit

For each repo in `repos[]` that has no commit yet (`git -C <path> rev-parse --verify HEAD` fails):

```bash
git -C <path> add -A
git -C <path> commit -m "chore: bootstrap from buildstrata"
```

The message is exactly that. If git refuses because `user.name` or `user.email` is not set, show git's message and the two `git config --global` commands it names, leave that repo uncommitted, and say so in the finish message.

A repo that already has commits (a re-run): commit nothing. The person reviews `git status` and `git diff` and commits.

### Re-runs

The report says what happened to each file. Tell the person what to do with each kind; never do it for them:

| Report key | Meaning | Tell the person |
|---|---|---|
| `kept` + `new` | They changed this file, so it was left as is; the new version is in `<file>.buildstrata-new` beside it | Compare the two, merge what they want into the file, then delete the `.buildstrata-new` file. The file stays theirs: later runs leave it alone and write a fresh `.buildstrata-new` when the rendered version differs |
| `stale` | The new answers no longer produce this file (for example `renovate.json` after switching to Dependabot); it is still on disk | Delete it by hand if it is no longer needed; it is listed on every run until it is gone |
| `skipped` | A template that does not apply to these answers | Nothing |

Never delete a stale file or a `.buildstrata-new` file, and never overwrite a kept file.

Requirements are copied into each repo on the first run only, and so are the workspace ADRs: the repos move their requirements between folders, and a second copy would undo that. A requirement or ADR added to the workspace later needs a manual copy into each repo, at the same path under `docs/`.

## Step 10: Install

Invoke `buildstrata:install` from the workspace. It finds `project-profile.yaml` there, runs its script with `--profile project-profile.yaml`, asks nothing and reports what it installed. Keep its "Only you can do these" list and its restart line for the finish message. If it cannot start (exit 2), say why and go on: `make setup` in any repo runs it again.

## Step 11: Finish

Show one message, in this order:

1. **Repos**: each repo's name, absolute path, kind and stack, and whether its first commit was made.
2. **Left by hand**: starting the app itself (no stack pack yet: each README says where); the `TODO` lines under "Not generated yet" in each README; install's "Only you can do these" list and restart line; any repo left uncommitted; on a re-run, the `stale` and `.buildstrata-new` files with what to do (above); any `TODO:` written into a prose slot.
3. **Keep the workspace**: keep this folder (or make it a private repo of its own). Re-runs and updates start from its `project-profile.yaml`; the copy in each repo is only a copy. To change an answer: set `status: draft` in the workspace profile, run `/buildstrata:bootstrap` again, approve, and the re-run updates the repos while keeping human edits.
4. **First feature**: start it with `superpowers:brainstorming`, in the repo the feature belongs to.
5. **How we build a feature**, as below. Skill names are copied exactly. The project skills it names are in each repo's `.claude/skills/`; name no other Buildstrata skill.

```
How we build a feature (also in each repo's README and its build-feature skill):
1. superpowers:brainstorming: turns the idea into a spec a person approves, in docs/superpowers/specs/.
   Start: describe the feature, or type /superpowers:brainstorming. Joins it: requirements-lifecycle marks the requirement in progress.
2. superpowers:writing-plans: turns the approved spec into small tasks, in docs/superpowers/plans/.
   Start: /superpowers:writing-plans. Joins it: impact-check, whose list goes into the plan.
3. superpowers:subagent-driven-development, with superpowers:test-driven-development: works the plan task by task in a worktree, a failing test first, one commit per task.
   Start: /superpowers:subagent-driven-development. Joins it: project-conventions, new-adr, and db-migration in the repo that has it.
4. superpowers:verification-before-completion: evidence for every acceptance criterion, in docs/superpowers/verification/.
   Start: /superpowers:verification-before-completion. Joins it: impact-check on the diff.
5. superpowers:requesting-code-review: a draft PR, the review, every finding fixed or answered.
   Start: /superpowers:requesting-code-review.
6. superpowers:finishing-a-development-branch: merges as the review rule allows and cleans up.
   Start: /superpowers:finishing-a-development-branch. Joins it: requirements-lifecycle closes the requirement; release-check before a release.
In any repo, build-feature walks these steps in order.
```

### Then offer GitHub

Last, ask this as a screen of its own, marking neither option:

| Question (exact) | Options (exact) |
|---|---|
| `Create these repos on GitHub?` | `No, keep them local`; `Yes, create private repos and push` |

Ask it only when F6 is "GitHub"; for another git host, say the repos are local and creating them there is a manual step.

- **No, keep them local**: done.
- **Yes, create private repos and push**: run `gh auth status`. No `gh`, or not signed in: give the install or `gh auth login` command and stop. Otherwise ask in plain text `Which GitHub owner, your user or an organisation?` (suggest `gh api user --jq .login`), then for each committed repo: `gh repo create <owner>/<name> --private --source <path> --push`. A name already taken: report it and skip that repo. Never public, never without this yes.
