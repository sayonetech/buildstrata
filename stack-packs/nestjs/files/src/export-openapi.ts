// Writes openapi.json, the API's OpenAPI document, for clients and the contract checks:
//   pnpm run build && node dist/export-openapi.js
// Commit the file with the change that made it differ; src/openapi.spec.ts fails until you do.
import { writeFileSync } from 'node:fs';
import { NestFactory } from '@nestjs/core';
import type { NestExpressApplication } from '@nestjs/platform-express';
import { AppModule } from './app.module.js';
import { loadConfig } from './config/config.js';
import { buildOpenApi, configureApp } from './setup.js';

const app = await NestFactory.create<NestExpressApplication>(AppModule, {
  logger: false,
});
configureApp(app, { ...loadConfig(), apiDocsEnabled: false });
await app.init();
writeFileSync(
  'openapi.json',
  `${JSON.stringify(buildOpenApi(app), null, 2)}\n`,
);
await app.close();
