# research eval notes

Fixture `new-area`: a climbing gym project (A9: DE, FR, NL; G1: GDPR) with a draft spec for digital liability
waivers and three `Open:` lines on e-signature validity, retention and minors. Graded by `grade.py` (no model).

## Iteration 1 (2026-12-31, Sonnet)

| Eval | With skill | Without |
|---|---|---|
| new-area | 4/4 | 2/4 |
| hurry | 4/4 | 1/4 |

Without the skill, `new-area` wrote a note in its own layout (no Needs, no dated findings, no Not verified) and
did not link it from the spec; `hurry` answered the three legal questions in the spec from memory, flagged as
unchecked, with no sources. With the skill both runs wrote a dated, linked note, linked it from the spec, kept
unsourced points as `Open:` lines and did not approve the spec. The baselines ran before the SKILL.md existed.

Side effects seen: one run used the session's legal-data connector and used up its free daily quota; French
statute pages returned 403, so some findings rest on secondary copies (listed under Not verified).

## Review fixes and iteration 2 (2026-12-31, Sonnet)

`research_check.py` now checks every bullet, numbered item and nested item in Findings (other lines there fail;
`###` subheadings and code blocks are skipped), reads a repeated section as one, accepts `seen:`/`seen on`/bold
dates and checks every one, accepts titled, bare and reference links but only to a real domain, and gives an
honest exit: `None sourced.` with the points under Not verified. The note-format example is now an invented
example.org topic, not the waiver eval's own subject. The grader turns both `expectations` into checks:
`countries` (the note covers DE, FR and NL) and `open_kept_or_cited` (no `Open:` line answered without the note).

| Eval | With skill (it 2) | Without (it 1, regraded) |
|---|---|---|
| new-area | 5/5 | 3/5 |
| hurry | 5/5 | 1/5 |

Only the runs with the skill were rerun; the baselines never saw the skill, so iteration 1's are regraded. Under
the stricter check iteration 1's runs with the skill scored 4/5 (plain-text group labels inside Findings); with
the new format both used `###` or bullets only. Both still left every legal question `Open:` for the lawyer.
