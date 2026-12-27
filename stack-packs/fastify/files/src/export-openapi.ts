// Writes openapi.json, the API's OpenAPI document, for clients and the contract checks: `node src/export-openapi.ts`.
// Commit the file with the change that made it differ; src/openapi.test.ts fails until you do.
import { writeFileSync } from 'node:fs';
import { buildApp } from './app.ts';
import { loadConfig } from './config.ts';

const app = await buildApp({ ...loadConfig(), logLevel: 'silent' });
await app.ready();
writeFileSync('openapi.json', `${JSON.stringify(app.swagger(), null, 2)}\n`);
await app.close();
