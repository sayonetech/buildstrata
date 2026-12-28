import {
  Controller,
  Get,
  INestApplication,
  Module,
  NotFoundException,
} from '@nestjs/common';
import type { NestExpressApplication } from '@nestjs/platform-express';
import { Test } from '@nestjs/testing';
import request from 'supertest';
import { AppModule } from './app.module.js';
import { PROBLEM_CONTENT_TYPE } from './common/problem.filter.js';
import { CONFIG, type Config, loadConfig } from './config/config.js';
import { Probes } from './health/probes.js';
import { configureApp, DOCS_PATH, SCHEMA_PATH } from './setup.js';

// Routes that fail on purpose, to see the error format.
@Controller('boom')
class BoomController {
  @Get()
  crash(): never {
    throw new Error('boom');
  }

  @Get('missing')
  missing(): never {
    throw new NotFoundException({
      message: 'No such thing.',
      code: 'thing_not_found',
    });
  }
}

async function start(
  checks: Probes['checks'],
  overrides: Partial<Config> = {},
): Promise<INestApplication> {
  const moduleRef = await Test.createTestingModule({
    imports: [AppModule],
    controllers: [BoomController],
  })
    .overrideProvider(Probes)
    .useValue({ checks, onApplicationShutdown: () => undefined })
    .compile();
  const app = moduleRef.createNestApplication<NestExpressApplication>({
    logger: false,
  });
  configureApp(app, { ...app.get<Config>(CONFIG), ...overrides });
  await app.init();
  return app;
}

describe('the app', () => {
  let app: INestApplication;

  beforeEach(async () => {
    app = await start(
      { database: () => Promise.resolve() },
      {
        corsOrigins: ['http://localhost:3000'],
      },
    );
  });

  afterEach(async () => {
    await app.close();
  });

  it('answers /healthz with a request id', async () => {
    const res = await request(app.getHttpServer()).get('/healthz').expect(200);
    expect(res.body).toEqual({ status: 'ok' });
    expect(res.headers['x-request-id']).toMatch(/^[0-9a-f-]{36}$/);
  });

  it('keeps a valid incoming request id and replaces an invalid one', async () => {
    const kept = await request(app.getHttpServer())
      .get('/healthz')
      .set('X-Request-Id', 'abc-123');
    expect(kept.headers['x-request-id']).toBe('abc-123');
    const replaced = await request(app.getHttpServer())
      .get('/healthz')
      .set('X-Request-Id', 'not valid!');
    expect(replaced.headers['x-request-id']).not.toBe('not valid!');
  });

  it('is ready when every check passes', async () => {
    const res = await request(app.getHttpServer()).get('/readyz').expect(200);
    expect(res.body).toEqual({ status: 'ok', checks: { database: 'ok' } });
  });

  it('answers an unknown route with a problem', async () => {
    const res = await request(app.getHttpServer())
      .get('/api/v1/nothing-here?x=1')
      .set('X-Request-Id', 'req-1')
      .expect(404);
    expect(res.headers['content-type']).toContain(PROBLEM_CONTENT_TYPE);
    expect(res.body).toMatchObject({
      type: 'about:blank',
      title: 'Not Found',
      status: 404,
      instance: '/api/v1/nothing-here',
      code: 'not_found',
      request_id: 'req-1',
    });
  });

  it('keeps the code a route gives', async () => {
    const res = await request(app.getHttpServer())
      .get('/api/v1/boom/missing')
      .expect(404);
    expect(res.body).toMatchObject({
      detail: 'No such thing.',
      code: 'thing_not_found',
    });
  });

  it('hides the cause of a server error', async () => {
    const res = await request(app.getHttpServer())
      .get('/api/v1/boom')
      .expect(500);
    expect(res.body).toMatchObject({
      status: 500,
      code: 'server_error',
      detail: 'The server could not complete the request.',
    });
  });

  it('serves the OpenAPI 3.1 document and the reference page', async () => {
    const schema = await request(app.getHttpServer())
      .get(SCHEMA_PATH)
      .expect(200);
    expect(schema.body.openapi).toBe('3.1.0');
    expect(Object.keys(schema.body.paths)).toContain('/api/v1/boom');
    expect(Object.keys(schema.body.paths)).not.toContain('/healthz');
    const docs = await request(app.getHttpServer()).get(DOCS_PATH).expect(200);
    expect(docs.text).toContain('@scalar/api-reference@');
  });

  it('sends the security headers', async () => {
    const res = await request(app.getHttpServer()).get('/healthz');
    expect(res.headers['x-content-type-options']).toBe('nosniff');
    expect(res.headers['content-security-policy']).toContain(
      "default-src 'self'",
    );
    expect(res.headers['x-powered-by']).toBeUndefined();
  });

  it('lets only the configured origins call it from a browser', async () => {
    const allowed = await request(app.getHttpServer())
      .get('/healthz')
      .set('Origin', 'http://localhost:3000');
    expect(allowed.headers['access-control-allow-origin']).toBe(
      'http://localhost:3000',
    );
    const other = await request(app.getHttpServer())
      .get('/healthz')
      .set('Origin', 'https://elsewhere.example');
    expect(other.headers['access-control-allow-origin']).toBeUndefined();
  });
});

describe('the app, not ready', () => {
  it('answers /readyz with 503 and each check', async () => {
    const app = await start({
      database: () => Promise.resolve(),
      cache: () => Promise.reject(new Error('down')),
    });
    const res = await request(app.getHttpServer()).get('/readyz').expect(503);
    expect(res.body).toEqual({
      status: 'unavailable',
      checks: { database: 'ok', cache: 'error' },
    });
    await app.close();
  });
});

describe('the app with the docs off', () => {
  it('serves no document', async () => {
    const app = await start({}, { apiDocsEnabled: false });
    await request(app.getHttpServer()).get(SCHEMA_PATH).expect(404);
    await request(app.getHttpServer()).get(DOCS_PATH).expect(404);
    await app.close();
  });
});

// A feature added the documented way: its own module with its controller, imported beside AppModule (in the app,
// into AppModule's `imports`). The rate limit is checked on a route the app did not ship with.
@Controller('bookings')
class BookingsController {
  @Get()
  list(): string[] {
    return [];
  }
}

@Module({ controllers: [BookingsController] })
class BookingsModule {}

describe('rate limits', () => {
  it('cover a feature module and answer 429 as a problem, never on the probes', async () => {
    const moduleRef = await Test.createTestingModule({
      imports: [AppModule, BookingsModule],
    })
      .overrideProvider(CONFIG)
      .useValue({ ...loadConfig(), rateLimit: 1 })
      .overrideProvider(Probes)
      .useValue({ checks: {}, onApplicationShutdown: () => undefined })
      .compile();
    const app = moduleRef.createNestApplication<NestExpressApplication>({
      logger: false,
    });
    configureApp(app, app.get<Config>(CONFIG));
    await app.init();
    await request(app.getHttpServer()).get('/api/v1/bookings').expect(200);
    const res = await request(app.getHttpServer())
      .get('/api/v1/bookings')
      .expect(429);
    expect(res.headers['content-type']).toContain(PROBLEM_CONTENT_TYPE);
    expect(res.headers['retry-after']).toBeDefined();
    expect(res.body.code).toBe('rate_limited');
    for (let i = 0; i < 3; i += 1) {
      await request(app.getHttpServer()).get('/healthz').expect(200);
      await request(app.getHttpServer()).get('/readyz').expect(200);
    }
    await app.close();
  });
});
