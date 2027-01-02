<!--
Read every section. PRs that leave required sections empty, bundle unrelated changes,
or show no sign that a person reviewed them will be closed without review.
Title: a Conventional Commit, e.g. "feat(architect): ask B12 as two questions". We squash-merge into main.
-->

## Who is submitting this? (required)

We assume an agent may have written this PR. We weigh changes by what produced them.

| Field | Value |
|---|---|
| Agent and model (or "written by hand") | |
| Claude Code version | |
| Other plugins installed | |
| Person who reviewed the whole diff | |

What that person asked the agent to do, in their words:

## Summary, written by a human (required, under 200 words)

<!-- A person writes this: why this PR exists and what they checked before opening it. Link the issue: "Closes #123". -->

## What problem does this solve?

<!-- What broke, or what was missing, in a real session? "Improving" is not a problem statement. -->

## What does it change?

<!-- 1-3 sentences: what, not why. One concern per PR; split unrelated changes. -->

## Evidence

<!-- How you know it works. For a skill change: the eval prompts, how many runs before and after,
and what changed (e.g. "4 candidate stacks in 3 of 3 runs, before 1 of 3"). Link transcripts.
"It works" is not evidence. -->

## Merge danger

- **Door:** one-way (formats, defaults, question ids, public names) / two-way (easy to revert)
- **Blast radius:** <!-- new projects, existing generated repos, machine setup, contributors -->

## Checklist

- [ ] One concern in this PR; I checked open and closed PRs for duplicates
- [ ] Every commit is signed off (`git commit -s`), see [DCO](../DCO)
- [ ] `scripts/check.sh`, `tests/run.sh` and `claude plugin validate .` pass
- [ ] Skill changes: tested with skill-creator evals or pressure scenarios (results above), and `skill-reviewer` was run
- [ ] I did not reword behaviour-shaping skill text (red-flag tables, rationalisation lists) without evals showing it is better
- [ ] A decision (a new default, a new question or option, a file format, an install-set item, or anything hard to undo; see [decisions](../docs/contributing/decisions.md)) has a research note and an ADR, which a maintainer writes, or an issue where one is asked for. Rewording a question or an option is an everyday change
- [ ] Docs updated (CHANGELOG is generated; do not edit it)
- [ ] Nothing private: no client or personal names, internal links or secrets
- [ ] **A person reviewed the complete diff before this PR was opened**

<!-- Template adapted from Superpowers (MIT). -->
