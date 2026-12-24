# How to show a screen

A screen is what `questionnaire.py next` returns: `{"screen": {section, kind, questions[...]}}`, at most 4 questions, one section, one kind (`choice` or `text`). Each question carries `id`, `question`, `type` (`single`, `multi`, `text`), `options`, `multi`, `recommended`, `prefill` and `quote`. Show the screen as the engine gives it: do not add questions from later screens or reorder them. Two exceptions: B7 is asked alone (SKILL.md, Step 5), and the R5/R6 split below.

## Choice screens: AskUserQuestion

One AskUserQuestion call per screen, one entry per question, in the engine's order.

- **header**: the id (`A3`, `R5.2` for a follow-up).
- **question**: the engine's `question` text, copied. Add one short line of context only when it helps the person answer: the PRD quote for a pre-fill, or the options that did not fit (below).
- **multiSelect**: the engine's `multi`.
- **options**: the option text copied from the engine, 2-4 per question. "Other" is added automatically; never list it.

Order and marks:

| The question has | First option | Mark on it |
|---|---|---|
| `prefill` (a PRD pre-fill not yet confirmed), on a loop screen or a Step 7.1 screen (the question itself, full options from the questionnaire), any id | the pre-fill | "(From the PRD)", with `PRD: "<quote>"` in the question text. Never "(Recommended)" |
| an answer the person gave earlier in a message (held, never written early) | that option | "(from your message)" |
| `recommended` (a design recommendation) and no pre-fill | the recommended option | "(Recommended)" |
| I4 while B11 = "Yes, use the defaults" | the chosen stack's package manager | "(Suggested for <stack>)", the one exception, sourced from the I4 line of `b11_fitting` in `../../defaults/house-defaults.yaml` |
| neither (facts, limits, every `no_default` id) | the questionnaire's order | none |

A mark is not part of the value: save the bare option text.

**More than 4 options.** The shown set is the marked option (pre-filled, from the person's message, or recommended) first, then the remaining options in questionnaire order until there are 4 in all; "Other" is automatic. Every option not shown is available by typing: list them in the question text, "Also possible (type it under Other): <option>; <option>; ...", copied exactly. When the person types under Other, save the matching option's exact text if the typed words clearly name one; otherwise save `value: "Other"` with what they typed in `other`.

**No recommendation for facts.** When the engine gives `recommended: null`, mark nothing "(Recommended)". Never pick a favourite stack for a `no_default` id. If the person asks which to choose, offer `buildstrata:architect` (it compares stacks against this project) instead of naming one.

## Text screens

Ask text questions in one plain message, one numbered line per question, starting with its id: `A1. Project name`. For a pre-fill, add `From the PRD: "<value>" (reply "ok" to keep it)`. Then wait for the reply.

## Follow-ups (R5)

Up to 10 questions Claude writes from the PRD (SKILL.md, Step 4). Ask them in the same clickable style, at most 4 per screen, most important first:

- header `R5.1`, `R5.2`, ... in the order asked;
- the question names its PRD section, for example "(PRD 4.2 Offline billing) Must bookings work without a connection?";
- 2-4 short options written for this question, the best-supported one first, marked "(Recommended)" only when the PRD or an answer supports it.
- No follow-up answered (or "none" / "skip"): each goes into `extra_questions` with `answer: null` and into `open_questions` (`profile.md`).

## R5 and R6 on one screen

The engine can return R5 and R6 together. Ask R6 alone first (the estimate gate), then write the pre-fill (SKILL.md, Step 3), then ask the R5 follow-ups. This is the one place the skill splits an engine screen.

## Gates come first

A question that decides whether others are asked (B7, A18, C1, E1, AI1, R1) is answered before the questions it controls are shown. The engine already holds back questions behind an unanswered gate; only B7 needs help (SKILL.md, Step 5).

## When buttons cannot be shown

Without AskUserQuestion (a subagent, a non-interactive run), print the same screen as text and wait for the answers.

When the run writes a transcript instead of talking to a person, write each screen under its own heading `### Screen N` (N counts from 1), each question on its own line starting with its id followed by `.` or `:` (`A3. Project type`), and its options as an indented list below it, marks included. Never more than 4 questions under one heading.
