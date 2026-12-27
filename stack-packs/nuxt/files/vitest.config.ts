import { defineVitestConfig } from '@nuxt/test-utils/config'

// Tests run inside a Nuxt app (happy-dom), so auto-imports, runtime config and components work as in the app.
export default defineVitestConfig({
  test: {
    environment: 'nuxt',
    include: ['test/**/*.test.ts'],
  },
})
