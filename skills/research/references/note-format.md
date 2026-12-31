# The research note

One file per question: `docs/superpowers/research/YYYY-MM-DD-<topic>.md`. `research_check.py` reads it. The
example below is invented (example.org is a placeholder domain); real notes link real sources.

```markdown
# How does the parcel carrier's API tell us a delivery failed?

Date: 2026-12-31   Needs: show members a failed delivery within an hour, for parcels in the countries in A9

## Findings

- The carrier sends a `delivery.failed` webhook and retries it for 24 hours
  ([Webhooks guide](https://docs.example.org/webhooks), seen 2026-12-31)
- Each webhook is signed with HMAC-SHA256 in the `X-Signature` header
  ([Security](https://docs.example.org/security#signatures), seen 2026-12-31)

## Not verified

- Whether failed deliveries in every A9 country use the same event (the guide shows one country's examples only).

## What this means for the spec

The spec can rely on the webhook for the one-hour goal and must check its signature. Other countries stay an
`Open:` line for the carrier's support team.
```

## Rules the check holds

- A `# ` title (the question), a `Date: YYYY-MM-DD` line and a `Needs:` line (on the Date line or its own).
- `## Findings`: one bullet or numbered item per fact, nested ones included. Each has a web link (a real domain,
  opened in this run) and `seen YYYY-MM-DD` (also `seen: …` or `seen on …`), none after the note's date. An item
  may wrap onto indented lines; `###` subheadings are fine; any other line there fails. Code blocks are skipped.
- Nothing could be sourced: Findings is just `None sourced.` and every point goes under Not verified. Tell the
  person; the spec keeps each point as an `Open:` line.
- `## Not verified`: never empty; write "None." when everything was sourced.
- `## What this means for the spec`: never empty.
- With `--spec`, the spec names the note (its path or its file name).

## A good note also

- Uses primary sources: the law's text, the regulator, the vendor's docs; a blog only for what no primary source says.
- Names the countries or versions each finding holds for.
- Stays under a page: what the spec needs, not everything that is true.
- Keeps project, client and people names out of search queries: search for the topic, not for who needs it.
