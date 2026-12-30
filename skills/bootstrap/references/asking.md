# How to show a screen

A screen is what `questionnaire.py next` returns: `{"screen": {section, kind, questions[...]}}`, at most 4 questions, one section, one kind (`choice` or `text`). Each question carries `id`, `question`, `type` (`single`, `multi`, `text`), `options`, `multi`, `recommended`, `prefill`, `proposed`, `current`, `asked_with`, `quote` and `note`. A `note` (G1's: the settings are a starting point, not legal advice) goes into the question text, word for word, every time the question is shown. Show the screen as the engine gives it: do not add questions from later screens or reorder them. `options` are only the ones that fit the earlier answers (`option_if`); never add a hidden option back. A screen with `only_option` is a one-option confirmation: ask its one question alone, with that option first, marked "(Only option left by your earlier answers)", and say in the question text which answers leave it (for example "D1 = Go leaves one framework"). Save it with `source: implied`; anything typed under Other is `source: user`. One exception: B7 is asked alone (SKILL.md, Step 5).

## Choice screens: AskUserQuestion

One AskUserQuestion call per screen, one entry per question, in the engine's order.

- **header**: the id (`A3`, `R5.2` for a follow-up).
- **question**: the engine's `question` text, copied. Add one short line of context only when it helps the person answer: the PRD quote for a pre-fill, or the options that did not fit (below).
- **multiSelect**: the engine's `multi`.
- **options**: the option text copied from the engine, 2-4 per question. "Other" is added automatically; never list it.

Order and marks:

| The question has | First option | Mark on it |
|---|---|---|
| `prefill` (a PRD pre-fill not yet confirmed), on a loop screen or a Step 7.1 screen (the question itself, with the questionnaire's options that fit the earlier answers), any id | the pre-fill | "(From the PRD)", with `PRD: "<quote>"` in the question text. Never "(Recommended)" |
| an answer the person gave earlier in a message (held, never written early) | that option | "(from your message)" |
| `proposed` (the accepted architecture's value for B2, F1, F2 or F3) | the proposal's value | "(From the architecture)"; the option in `recommended`, when it differs, comes second, marked "(House default)" |
| `current` (B2, asked again because an app was added or removed, or because it was saved without `asked_with`) | the current value | "(Current answer)"; kept: its `source` stays as it was |
| `recommended` (a design recommendation), and none of the above | the recommended option | "(Recommended)" |
| I4 while B11 = "Yes, use the defaults" | the chosen stack's package manager | "(Suggested for <stack>)", the one exception, sourced from the I4 line of `b11_fitting` in `../../defaults/house-defaults.yaml` |
| neither (facts, limits, every `no_default` id) | the questionnaire's order | none |

A mark is not part of the value: save the bare option text.

**Multi-select.** For a `multi` question, `recommended` (and `prefill`, or an answer held from a message) can be a list. Then every option in it comes first, in questionnaire order, and each gets the mark; with more than 4 options, as many as fit, and the rest are listed first under "Also possible", each with the same mark. Marked is not selected: the person still picks each one.

**More than 4 options.** The shown set is the marked option (pre-filled, from the person's message, or recommended) first, then the remaining options in questionnaire order until there are 4 in all; "Other" is automatic. Every option not shown is available by typing: list them in the question text, "Also possible (type it under Other): <option>; <option>; ...", copied exactly. When the person types under Other, save the matching option's exact text if the typed words clearly name an offered one; otherwise save `value: "Other"` with what they typed in `other`. "Every option not shown" means the offered ones only. If the typed words name an option the earlier answers hide (Django after D1 = Go), do not save it: name the answer it conflicts with, and ask whether to change that answer or save Other with their words.

**No recommendation for facts.** When the engine gives `recommended: null`, mark nothing "(Recommended)". Never pick a favourite stack for a `no_default` id. If the person asks which to choose, offer `buildstrata:architect` (it compares stacks against this project) instead of naming one.

## Repo layout and hosting (B2, F1, F2, F3)

Accepting an architecture never settles these (ADR 0046). The engine returns them after "Accept", on screens of their own: B2, then F2, then F1 and F3.

- Never put one of them into another question, such as a follow-up that asks to confirm several assumptions at once with one yes or no.
- `proposed` differs from `recommended`: say so in the question text, and why. With a `quote`: `The requirements say: "<quote>". The house default is <recommended>.` Without one, the proposal's reason in one sentence.
- The person keeps the `proposed` value: add `confirmed: true` to the saved answer, whose `source` stays `architect`. Another option: `source: user`, without `quote` and `confirmed`; then update what depends on it as `buildstrata:architect` Step 7 says.
- Save `asked_with` with B2, exactly as the engine gives it, whoever answered it and with or without an architecture. It says for which apps the layout was chosen, so adding or removing the web app (C1) or the mobile app (E1) asks B2 again. When it does, and an app did change, name that app in the question text. F2 = "Not yet (local only)": the engine asks neither F1 nor F3.

## No answer on a screen

The person declines a screen, closes it or sends nothing: write what they did answer into the profile, then say this, with the real ids and a few words for each open question of that screen, and wait:

```
Paused. Nothing is lost: G6 and everything before it are saved.
Still open: data retention, client data for AI tools.
Reply "continue" (or "declined by mistake") to see them again, or run /buildstrata:bootstrap later.
```

Follow-ups (R5) not answered yet are kept by the engine only as done or not done: when pausing on one, also add each open one to `open_questions` with its section, and take it out again when it is answered.

Any reply that means "go on" shows the same screen again: run `next`, which returns the questions still due from the profile, and show what it returns. For a screen the engine does not return (a follow-up, an architect's screen, one of the skill's own screens below), show that same screen again. Do not start over, do not skip the open questions, do not answer them, and do not take the reply as an answer to one of them. A reply that answers them is their answer.

## Text screens

Ask text questions in one plain message, one numbered line per question, starting with its id: `A1. Project name`.

A requirements document may number its own items with the same letters and digits as the questionnaire (its R1 is not question R1). Wherever both could be meant, in a pre-fill's quote note, a follow-up, an open question or the "Not as written in the requirements" list, write `requirements R1` for the document's item and `question R1` for the questionnaire's (ADR 0044). The ids themselves never change. For a pre-fill, add `From the PRD: "<value>" (reply "ok" to keep it)`. Then wait for the reply.

## Follow-ups (R5)

Up to 10 questions Claude writes from the PRD (SKILL.md, Step 4). Ask them in the same clickable style, at most 4 per screen, most important first:

- header `R5.1`, `R5.2`, ... in the order asked;
- the question names its PRD section, for example "(PRD 4.2 Offline billing) Must bookings work without a connection?";
- 2-4 short options written for this question, the best-supported one first, marked "(Recommended)" only when the PRD or an answer supports it.
- No follow-up answered (or "none" / "skip"): each goes into `extra_questions` with `answer: null` and into `open_questions` (`profile.md`).

## The skill's own screens

Nine questions are the skill's, not the questionnaire's: seven here, the GitHub question in `generation.md`, and the question for a part with no tested starter in `made-packs.md`, the only one that marks an option "(Recommended)". Ask them with exactly this text and these options; the seven are design-neutral, so mark no option, never "(Recommended)". Each is a screen of its own.

| When | Question (exact) | Options (exact) |
|---|---|---|
| SKILL.md Step 7.5, after the summary and the preview | `Change anything before approval?` | `No changes`; `Change an answer` |
| Step 7.5, B7 changed to "No" and the proposal's files exist | `Set aside the discarded proposal's architecture and ADR files?` | `Set them aside in docs/adr/superseded/`; `Keep them as they are` |
| SKILL.md Step 1.3, a re-run, after the preview | `Update the repos as shown?` | `Update the repos as shown`; `Not now` |
| SKILL.md Step 8 | `Approve this profile and generate the repos?` | `Approve and generate (I am the tech lead)`; `Not yet: save the draft` |
| Step 8, after "Approve" | `Who is approving (suggestion: your git config user.name)?` | none: plain text |
| Step 9, after the missing programs are shown (`generation.md`, Programs first) | `Install the missing programs now?` | `Install them`; `Show the commands, I'll run them`; `Skip` |
| Step 9, after the generator commands are shown (`generation.md`, Start the apps) | `Run these generators now?` | `Yes, run them`; `No, I'll start the apps by hand` |

"Change an answer": ask which answer in plain text, then show that question's own screen. For an `implied` answer, show its one-option screen again and say which earlier answer leaves it that option; to get other options, the person changes that answer. A typed value is `value: "Other"` with `other`, `source: user`.

The one after generation in Step 11 follows the same rules: the GitHub question in `generation.md` (Then offer GitHub).

In a transcript they have no id: the question line is the exact text (it ends in `?`), the options are indented below it, and nothing else on that screen ends in `?`:

```
### Screen 61
Change anything before approval?
  - No changes
  - Change an answer
```

```
### Screen 63
Run these generators now?
  - Yes, run them
  - No, I'll start the apps by hand
```

## Gates come first

A question that decides whether others are asked (B7, A18, C1, E1, AI1, R1) is answered before the questions it controls are shown. The engine already holds back questions behind an unanswered gate; only B7 needs help (SKILL.md, Step 5).

## When buttons cannot be shown

Without AskUserQuestion (a subagent, a non-interactive run), print the same screen as text and wait for the answers.

When the run writes a transcript instead of talking to a person, write each screen under its own heading `### Screen N` (N counts from 1), each question on its own line starting with its id followed by `.` or `:` (`A3. Project type`; the skill's own screens have no id, see above), and its options as an indented list below it, marks included. Never more than 4 questions under one heading.
