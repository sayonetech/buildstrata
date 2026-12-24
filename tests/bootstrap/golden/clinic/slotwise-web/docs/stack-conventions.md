# Stack conventions

Paths are relative to this project's folder.

## Commands

Run them in this folder.

- `pnpm install`: install dependencies.
- `pnpm run dev`: run the app.
- `pnpm exec vitest run`: tests.
- `pnpm run lint`: lint.
- `pnpm run build`: production build.

## Layout

- `app/`: routes (App Router). `app/api/<name>/route.ts` is an API route.
- `tests/*.test.ts`: Vitest tests (`pnpm exec vitest run`).
- `next.config.ts`: keep `output: "standalone"`, which the Docker image needs, and the `turbopack` rules, which load Tailwind.

## Health check

`GET /api/health` on port 3000 returns `{"status": "ok"}`. Docker calls it; change both together.

## Rules

- There is no separate type check: `pnpm run build` checks types, so run it before a pull request.
- There is no formatter; `pnpm run lint` runs ESLint.
- Add a dependency with `pnpm add` and commit `pnpm-lock.yaml`.
