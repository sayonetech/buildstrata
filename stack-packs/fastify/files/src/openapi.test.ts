import { existsSync, readFileSync } from 'node:fs';
import { expect, it } from 'vitest';
import { buildApp } from './app.ts';
import { loadConfig } from './config.ts';

// The document builds from the code; once openapi.json is committed (`node src/export-openapi.ts`), it must match.
it('builds as OpenAPI 3.1 and matches the committed openapi.json', async () => {
  const app = await buildApp(
    loadConfig({ LOG_LEVEL: 'silent', LOG_FORMAT: 'json' }),
  );
  await app.ready();
  const document = app.swagger() as {
    openapi?: string;
    paths?: Record<string, unknown>;
  };
  await app.close();
  expect(document.openapi).toBe('3.1.0');
  expect(Object.keys(document.paths ?? {})).toContain('/api/v1/ping');
  if (existsSync('openapi.json')) {
    expect(JSON.parse(readFileSync('openapi.json', 'utf8'))).toEqual(
      JSON.parse(JSON.stringify(document)),
    );
  }
});
