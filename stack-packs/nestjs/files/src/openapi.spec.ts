import type { NestExpressApplication } from '@nestjs/platform-express';
import { Test } from '@nestjs/testing';
import { existsSync, readFileSync } from 'node:fs';
import { AppModule } from './app.module.js';
import { loadConfig } from './config/config.js';
import { buildOpenApi, configureApp } from './setup.js';

// The document builds from the code; once openapi.json is committed (src/export-openapi.ts), it must match.
describe('the OpenAPI document', () => {
  it('builds as OpenAPI 3.1 and matches the committed openapi.json', async () => {
    const moduleRef = await Test.createTestingModule({
      imports: [AppModule],
    }).compile();
    const app = moduleRef.createNestApplication<NestExpressApplication>();
    configureApp(app, { ...loadConfig(), apiDocsEnabled: false });
    await app.init();
    const document = buildOpenApi(app);
    await app.close();
    expect(document.openapi).toBe('3.1.0');
    if (existsSync('openapi.json')) {
      expect(JSON.parse(readFileSync('openapi.json', 'utf8'))).toEqual(
        JSON.parse(JSON.stringify(document)),
      );
    }
  });
});
