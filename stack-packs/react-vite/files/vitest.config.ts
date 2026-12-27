import { configDefaults, defineConfig, mergeConfig } from 'vitest/config'
import viteConfig from './vite.config'

// The app's Vite config (plugins, the `@/` alias) plus the test settings.
export default mergeConfig(
  viteConfig,
  defineConfig({
    // e2e/ holds Playwright tests, which Vitest must not run.
    test: {
      environment: 'jsdom',
      exclude: [...configDefaults.exclude, 'e2e/**'],
    },
  }),
)
