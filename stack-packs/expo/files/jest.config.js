/** @type {import('jest').Config} */
module.exports = {
  preset: 'jest-expo',
  // the @/ alias of tsconfig.json
  moduleNameMapper: { '^@/(.*)$': '<rootDir>/src/$1' },
  testPathIgnorePatterns: ['/node_modules/', '/android/', '/ios/'],
  collectCoverageFrom: ['src/**/*.{ts,tsx}', '!src/**/*.test.{ts,tsx}', '!**/*.d.ts'],
  coverageReporters: ['text', 'lcov'],
};
