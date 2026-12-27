import { defineConfig } from "vitest/config";

// Unit tests run without the Shopify CLI and without .env: the app's settings for tests are here. The secret
// signs the test webhooks (tests/helpers.ts).
export default defineConfig({
  test: {
    include: ["tests/**/*.test.ts"],
    environment: "node",
    env: {
      NODE_ENV: "test",
      SHOPIFY_API_KEY: "test-api-key",
      SHOPIFY_API_SECRET: "test-api-secret",
      SHOPIFY_APP_URL: "https://app.example.com",
      SCOPES: "write_products",
    },
    coverage: {
      provider: "v8",
      include: ["app/**/*.{ts,tsx}"],
      reporter: ["text", "lcov"],
    },
  },
});
