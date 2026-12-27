import { defineConfig } from 'vitest/config';

export default defineConfig({
  test: {
    include: ['src/**/*.test.ts'],
    // The tests' own settings: a developer's .env is never read (src/env.ts is not imported), and these win over
    // anything in the shell.
    env: { APP_ENV: 'test', LOG_LEVEL: 'silent', LOG_FORMAT: 'json' },
  },
});
