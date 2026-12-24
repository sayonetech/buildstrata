# Stack packs

One folder per stack. A stack pack says how a project of that stack starts and how it is run, so every
stack gets the same running base ("our layer": CLAUDE.md, docs, ADRs, hooks, agents, Docker, CI, a health
check and a first test).

| How the project starts | Stacks (v1) |
|---|---|
| Official generator + our layer | Django, FastAPI, NestJS, Rails, Spring Boot; React with Vite, Next.js |
| Our small starter template + our layer | Go, Rust (no official web-service generator found) |
| By hand + our layer | .NET, Laravel, Kotlin, Vue / Nuxt, Angular, SvelteKit and "Other", until tested |

Planned layout of a pack (format to be fixed in build step 1, see docs/roadmap.md):

```
stack-packs/<stack>/
  pack.yaml          # generator command or template, install/run/test/lint/migrate commands
  Dockerfile.tmpl
  ci.yml.tmpl        # the stack's CI job
  conventions.md     # short conventions skill content for the generated repo
```

A stack is never marked down in the architecture comparison for lacking a pack.
