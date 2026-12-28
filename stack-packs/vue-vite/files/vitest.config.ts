// Adapted from create-vue, Copyright (c) 2021-present vuejs (MIT); see stack-packs/THIRD_PARTY_NOTICES.md in Buildstrata.
import { fileURLToPath } from 'node:url'
import { configDefaults, defineConfig, mergeConfig } from 'vitest/config'
import viteConfig from './vite.config.ts'

// The app's Vite config (plugins, the `@/` alias) plus the test settings.
export default mergeConfig(
  viteConfig,
  defineConfig({
    // e2e/ holds Playwright tests, which Vitest must not run.
    test: {
      environment: 'jsdom',
      exclude: [...configDefaults.exclude, 'e2e/**'],
      root: fileURLToPath(new URL('./', import.meta.url)),
    },
  }),
)
