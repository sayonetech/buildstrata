# Stack conventions

Paths are relative to this project's folder. Commands: the `Makefile`.

## Layout

- `app/`: routes (App Router). `app/api/<name>/route.ts` is an API route.
- `tests/*.test.ts`: Vitest tests (`make test`).
- `next.config.ts`: keep `output: "standalone"`, which the Docker image needs, and the `turbopack` rules, which load Tailwind.

## Health check

`GET /api/health` on port 3000 returns `{"status": "ok"}`. Docker calls it; change both together.

## Rules

- There is no separate type check: `make build` checks types, so run it before a pull request.
- There is no formatter; `make lint` runs ESLint.
- Add a dependency with `pnpm add` and commit `pnpm-lock.yaml`.
