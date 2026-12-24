# Stack packs

One folder per stack. A stack pack says how a project of that stack starts and how it is run, so every
stack gets the same running base ("our layer": CLAUDE.md, docs, ADRs, hooks, agents, Docker, CI, a health
check and a first test).

| How the project starts | Stacks (v1) |
|---|---|
| Official generator + our layer | Django, FastAPI, NestJS, Rails, Spring Boot; React with Vite, Next.js |
| Our small starter template + our layer | Go, Rust (no official web-service generator found) |
| By hand + our layer | .NET (ASP.NET Core), Express / Fastify, Laravel, Kotlin, Vue / Nuxt, Angular, SvelteKit and "Other", until tested |

Format and build order: [ADR 0009](../docs/adr/0009-stack-pack-format-and-build-order.md). Each pack is a folder:

```
stack-packs/<stack>/
  pack.yaml          # matches (D2 / C2 option), toolchain floor, create (pinned generator argv,
                     # our template, or none), commands (install, dev, build, test, lint, format,
                     # typecheck, migrate), health (path, port)
  files/             # rendered by render.py: Dockerfile, health route and first test where the
                     # generator has none, conventions.md for the project-conventions skill
```

A pack has no CI file: the shared `ci.yml` template is filled from the pack's `commands`.
The Go pack serves "Gin / Echo / chi" and starts with the standard library's `net/http`.

Bootstrap shows the exact generator commands and asks once before running any of them. When the person
says no, or the toolchain is missing, the repo still gets the pack's commands (hooks, CI, Makefile)
and a "start the app by hand" note. Packs are built in three batches: FastAPI, NestJS, Next.js; then
Django, Rails, Spring Boot, React with Vite; then the Go and Rust starters.

A stack is never marked down in the architecture comparison for lacking a pack.
