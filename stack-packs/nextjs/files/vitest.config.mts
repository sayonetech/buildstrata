import { configDefaults, defineConfig } from "vitest/config";

// e2e/ holds Playwright tests, which Vitest must not run. A component test starts with
// `// @vitest-environment jsdom`; the others run in Node.
export default defineConfig({
  resolve: { tsconfigPaths: true },
  test: { exclude: [...configDefaults.exclude, "e2e/**"] },
});
