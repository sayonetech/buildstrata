import { type INestApplication, VersioningType } from '@nestjs/common';
import type { NestExpressApplication } from '@nestjs/platform-express';
import {
  DocumentBuilder,
  type OpenAPIObject,
  SwaggerModule,
} from '@nestjs/swagger';
import { apiReference } from '@scalar/nestjs-api-reference';
import type { Config } from './config/config.js';

// Where the API lives: /api/v1/... (the probes stay at /healthz and /readyz). The document and its reference page:
export const SCHEMA_PATH = '/api/v1/schema';
export const DOCS_PATH = '/api/v1/docs';
// Scalar's page script, pinned: change the version on purpose, never by accident.
const SCALAR_CDN = 'https://cdn.jsdelivr.net/npm/@scalar/api-reference@1.89.0';

/** The OpenAPI 3.1 document, built from the controllers and their @nestjs/swagger decorators. */
export function buildOpenApi(app: INestApplication): OpenAPIObject {
  const options = new DocumentBuilder()
    .setTitle('API')
    .setVersion('1.0.0')
    .setOpenAPIVersion('3.1.0')
    .build();
  return SwaggerModule.createDocument(app, options);
}

/** Everything main.ts and the tests share: routes, API docs, security headers, CORS, clean shutdown. */
export function configureApp(
  app: NestExpressApplication,
  config: Config,
): void {
  app.enableShutdownHooks();
  app.setGlobalPrefix('api', { exclude: ['healthz', 'readyz'] });
  app.enableVersioning({ type: VersioningType.URI, defaultVersion: '1' });
  if (config.apiDocsEnabled) {
    // Before the security headers: the page loads Scalar from its CDN, which the API's own policy forbids.
    SwaggerModule.setup(DOCS_PATH, app, () => buildOpenApi(app), {
      ui: false,
      raw: ['json'],
      jsonDocumentUrl: SCHEMA_PATH,
    });
    app.use(DOCS_PATH, apiReference({ url: SCHEMA_PATH, cdn: SCALAR_CDN }));
  }
  // helmet's headers and defaults (a strict Content-Security-Policy, HSTS, nosniff), built into Nest.
  app.useSecurityHeaders();
  app.enableCors({
    origin: config.corsOrigins.length > 0 ? config.corsOrigins : false,
    exposedHeaders: ['X-Request-Id'],
  });
}
