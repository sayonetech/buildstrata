import { defineConfig } from 'vitest/config';

export default defineConfig({
  resolve: { tsconfigPaths: true },
  test: {
    globals: true,
    root: './',
    include: ['**/*.spec.ts'],
    // The tests' own settings: a developer's .env is never read (src/env.ts is not imported), and these win
    // over anything in the shell.
    env: { APP_ENV: 'test', LOG_LEVEL: 'silent', LOG_FORMAT: 'json' },
    // Nest's own logger (used before pino takes over, and in unit tests) stays quiet too.
    setupFiles: ['./test/vitest.setup.ts'],
  },
});
