import cors from '@fastify/cors';
import helmet from '@fastify/helmet';
import rateLimit from '@fastify/rate-limit';
import swagger from '@fastify/swagger';
import type { TypeBoxTypeProvider } from '@fastify/type-provider-typebox';
import scalar from '@scalar/fastify-api-reference';
import Fastify, { type FastifyInstance, LogController } from 'fastify';
import type { Config } from './config.ts';
import { healthRoutes } from './health/routes.ts';
import { createProbes, type Probes } from './health/probes.ts';
import { loggerOptions, QUIET_PATHS } from './logger.ts';
import { sendNotFound, sendProblem } from './problem.ts';
import { REQUEST_ID_HEADER, requestId } from './request-id.ts';
import { v1 } from './routes/v1.ts';

// Where the API lives: /api/v1/... (the probes stay at /healthz and /readyz). The document and its reference page
// (/api/v1/docs sends the browser on to /api/v1/docs/, where the page's script is found):
export const API_PREFIX = '/api/v1';
export const SCHEMA_PATH = '/api/v1/schema';
export const DOCS_PATH = '/api/v1/docs';

export interface AppOptions {
  /** What /readyz checks; the services in the config by default. */
  probes?: Probes;
}

/** The whole app, as server.ts runs it and the tests call it (`app.inject`). */
export async function buildApp(
  config: Config,
  options: AppOptions = {},
): Promise<FastifyInstance> {
  const probes = options.probes ?? createProbes(config);
  const app = Fastify({
    logger: loggerOptions(config),
    genReqId: (req) => requestId(req.headers['x-request-id']),
    logController: new LogController({
      requestIdLogLabel: 'request_id',
      disableRequestLogging: (req) => QUIET_PATHS.has(req.url.split('?')[0]!),
    }),
    trustProxy: config.trustProxy,
  }).withTypeProvider<TypeBoxTypeProvider>();

  app.addHook('onRequest', async (request, reply) => {
    reply.header(REQUEST_ID_HEADER, request.id);
  });
  app.addHook('onClose', async () => {
    await probes.close();
  });
  app.setErrorHandler(sendProblem);
  app.setNotFoundHandler(sendNotFound);

  await app.register(cors, {
    origin: config.corsOrigins.length > 0 ? config.corsOrigins : false,
    exposedHeaders: [REQUEST_ID_HEADER],
  });
  // OpenAPI 3.1 from the routes' schemas. Registered before the routes, so it sees every one.
  await app.register(swagger, {
    openapi: {
      openapi: '3.1.0',
      info: { title: 'API', version: '1.0.0' },
    },
  });

  await app.register(healthRoutes(probes));

  // The API: helmet's headers (a strict Content-Security-Policy, HSTS, nosniff) and rate limits apply in here
  // only, so the probes are never limited and the reference page can load its script. Every route under
  // /api/v1 is counted, and so is an unknown path there (its own not-found handler), so scanning for routes is
  // limited like calling them.
  await app.register(
    async (api) => {
      await api.register(helmet);
      await api.register(rateLimit, {
        max: config.rateLimit,
        timeWindow: '1 minute',
      });
      api.setNotFoundHandler({ preHandler: api.rateLimit() }, sendNotFound);
      await api.register(v1);
    },
    { prefix: API_PREFIX },
  );

  if (config.apiDocsEnabled) {
    app.get(SCHEMA_PATH, { schema: { hide: true } }, async () => app.swagger());
    await app.register(scalar, {
      routePrefix: DOCS_PATH,
      configuration: { url: SCHEMA_PATH },
    });
  }
  return app;
}
