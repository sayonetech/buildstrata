---
name: archive
description: Use when a feature is reviewed, its verification passed and its branch is about to be finished, or when asked to wrap up, close out or archive a finished feature or update docs/system/, including "skip the docs, we'll do them later". Runs before superpowers:finishing-a-development-branch. Not for verifying the feature in a browser (buildstrata:chrome-verify) or checking a plan (buildstrata:plan-check).
---

# Archive

A spec is a dated record of what one feature set out to do. Six features later, nobody can tell how bookings behave
by replaying six specs. This skill folds a finished feature into `docs/system/`, the living docs that say how the
product behaves now (ADR 0051), and closes the loop: requirement finished, hours logged, issues closed by the PR. It
runs on the feature branch, before `superpowers:finishing-a-development-branch`, because a local merge there deletes
the branch. It never merges.

## Steps

1. **Find** the spec the person names (or the one this branch's plan names; ask if two fit), its verification note in
   `docs/superpowers/verification/` (chrome-verify), and the browser widths (C9 in `project-profile.yaml`). **No
   spec** (a small fix on the lite track): update the docs the change touches, log the hours with
   `buildstrata:estimate`, put `Closes #n` in the PR, and go to step 7; the script needs a spec, so do not run it.
2. **Gate:** `python3 -I <this skill's folder>/scripts/archive_check.py --spec <spec> --note <note> --gate-only`
   (`--widths desktop` for a desktop-only project; on Windows, `py` for `python3`). A spec whose `Touches:` has no
   UI has no note: pass `--note -`, and run the `acceptance-criteria-tracer` agent (or trace each criterion to its
   test by hand); the same for every `n/a` row of a note. A UI spec also goes without a note when the project
   does not walk each feature in the browser (no web app, C1 = No; or H5 names a later point): pass `--note -`,
   the script reads the profile and says so in `warnings`, and the tracer's results decide. A criterion with no passing test has not passed. Not
   passed: stop, list the criteria, and send the work back to the fix and chrome-verify. Do not fold around them.
3. **Fold** each passed criterion into `docs/system/<area>.md`. Read `references/system-docs.md` now and follow it.
   Never edit the spec.
4. **Other docs:** update what the impact check listed for this change, nothing else.
5. **Check:** run `archive_check.py` without `--gate-only`. Fix the fold until the only problem left is the
   requirement still in progress. Every criterion in `not_folded` gets its rule. `uncited` lines are warnings about
   older rules: leave them; never add a citation you cannot back with a spec, and never delete a rule to pass.
6. **Close the loop, by name:** `requirements-lifecycle` "Finish" for the spec's requirement (no such skill: move the
   requirement file to its done folder and set its status, as `docs/requirements/` does); `buildstrata:estimate`
   "Log" for the hours (the person's figure); `Closes #n` for each issue in the PR body. Run the check again; it must
   exit 0. A requirement the person leaves partly done stays in progress: say so, and that is the one problem left.
   A project that tracks requirements outside `docs/requirements/` (Jira, `docs/REQUIREMENTS.md`): check the status
   there yourself.
7. **Hand on.** Commit the fold, the requirement move and the hours file on the branch. If `retro` (mattpocock/skills)
   is installed, suggest it; only the developer starts it. Then `superpowers:finishing-a-development-branch`: the
   hours are logged and the requirement closed, so it does not do them again. Never merge, whatever you are told.

## Common mistakes

| Mistake | Instead |
|---|---|
| Folding a criterion that failed, was never walked or has no passing test | Only passed criteria; the rest go back |
| Copying the spec into `docs/system/` | Current behaviour, one rule per line, each citing its criteria |
| Inventing a citation or deleting an old rule so the check passes | Leave older uncited rules; cite only what a spec says |
| Logging hours here and again at finishing | Once, here; finishing sees the file and skips it |
| Merging because "it's done" | Hand to finishing-a-development-branch; the developer merges |
| Skipping the docs when told to hurry | The fold is the last step of the feature; say what is left if stopped |
