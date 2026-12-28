# 0040: Answers from the requirements win over house defaults, and the summary lists what was not followed

- Status: Accepted
- Date: 2026-12-28
- Issue: [#94](https://github.com/sayonetech/buildstrata/issues/94)

## Context

In the #82 trial the requirements doc was explicit, and bootstrap pre-filled answers from it. But house defaults and
fixed pack choices replaced several of them, and the approval summary gave no warning. Examples: an 80% coverage gate
became 85% / 70% with no gate; the error body format became RFC 9457 because D16 is never asked; a login rate limit
that was out of scope became a general limit because G7 is never asked.

## Decision

- **Precedence:** an answer taken from the requirements beats a house default. A house default only fills a question
  the requirements do not answer.
- **Never-asked questions:** a question normally answered by its house default (D16, G7 and the like) is pre-filled
  from the requirements when they answer it, and shown in the summary.
- **What a pack cannot follow** (its fixed folder layout, `/healthz` and `/readyz`) is listed in the approval summary
  under "Not as written in the requirements", each with the requirement and what will be generated instead. It is
  listed before the person approves.

The maintainer decided this on 2026-12-28.

## Consequences

- The person sees every place the generated project differs from their requirements before anything is written.
- The bootstrap records, for each pre-filled answer, which requirement it came from, so the summary can name it.
- Packs declare their fixed choices, so the bootstrap can compare them with the requirements.
