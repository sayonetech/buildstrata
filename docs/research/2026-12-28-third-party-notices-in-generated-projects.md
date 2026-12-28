# What must travel with the files Buildstrata adapts into generated projects

Date: 2026-12-28   Needs: a generated project carries every notice its adapted files' licences ask for, and nothing it does not hold; it works offline (no link back to Buildstrata needed); a test checks it (#114, Parts 1 and 3).

## Options

| Option | Facts that matter (with source) | Licence | Maintained? |
|---|---|---|---|
| Per-project `THIRD_PARTY_NOTICES.md` with only the sections for files the repo received | Carries the notice and licence text each licence asks for, for those files only | ours (Apache-2.0) | yes, generated from our two notices files |
| Copy Buildstrata's whole notices file into every project | Carries the texts too, but lists code the project does not hold | ours | yes |
| One-line credit pointing at Buildstrata's file (the state before) | The licence text is not in the copy | - | - |
| Rewrite every adapted file from scratch | No notice needed, but hard to show for short template files | - | - |

## Findings

The licence clauses are quoted from the licence texts already in this repository (copied from each project's pinned release), read on 2026-12-28:

- MIT: "The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software." (`stack-packs/THIRD_PARTY_NOTICES.md`, the NestJS and create-next-app entries among others)
- BSD-3-Clause, clause 1: "Redistributions of source code must retain the above copyright notice, this list of conditions and the following disclaimer." (`stack-packs/THIRD_PARTY_NOTICES.md`, the Django and Flutter entries)
- Apache-2.0, section 4(a): "You must give any other recipients of the Work or Derivative Works a copy of this License"; section 4(d) covers a work's NOTICE file. (`LICENSE`, lines 95 and 107)

Upstream facts, checked on 2026-12-28 with the GitHub API:

- mise is MIT, Copyright (c) 2025 Jeff Dickey (`gh api repos/jdx/mise/license`). Its `generate install-script` output is the launcher every generated repo gets as `bin/mise` and `bin/mise.cmd` (ADR 0027).
- Superpowers is MIT, Copyright (c) 2025 Jesse Vincent (`gh api repos/obra/superpowers/license`; the same text as the installed plugin's LICENSE, apart from a trailing newline).
- fastapi-new writes a five-line `main.py` (`TEMPLATE_CONTENT` in `src/fastapi_new/new.py`: a `FastAPI()` app with one hello-world route). The FastAPI pack's `app/main.py.tmpl` (an app factory with settings, middleware and routers) shares only the `from fastapi import FastAPI` line with it, so it is not an adapted file.

## Not verified

- No lawyer has read this note: it reads the licence texts and is not legal advice. #114 Part 2 (what users may do with generated files) waits for a legal check.
- What happens when a project later deletes or rewrites an adapted file: the generator writes the list at generation time, and a re-run rewrites it from the files the generator still writes.

## Recommendation

A per-project `THIRD_PARTY_NOTICES.md` with only the sections whose files the repo received, each listing those files under their generated paths, with the full licence text; the credit line in each adapted file points to it. Runner-up: copying the whole file, which lost because it lists code the project does not contain.
