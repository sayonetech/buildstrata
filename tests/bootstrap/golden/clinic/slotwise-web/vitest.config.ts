import { configDefaults, defineConfig } from 'vitest/config'

// e2e/ holds Playwright tests, which Vitest must not run.
export default defineConfig({
  test: { exclude: [...configDefaults.exclude, 'e2e/**'] },
})
