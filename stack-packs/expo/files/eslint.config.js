// https://docs.expo.dev/guides/using-eslint/
const { defineConfig } = require('eslint/config');
const expoConfig = require('eslint-config-expo/flat');
const prettierConfig = require('eslint-config-prettier');

module.exports = defineConfig([
  expoConfig,
  // Prettier formats; ESLint leaves layout alone.
  prettierConfig,
  {
    ignores: ['dist/*', 'coverage/*', 'android/*', 'ios/*'],
  },
]);
