import type { FastifyInstance } from 'fastify';
import { afterEach, describe, expect, it } from 'vitest';
import { buildApp, DOCS_PATH, SCHEMA_PATH } from './app.ts';
import { loadConfig } from './config.ts';
import type { Probes } from './health/probes.ts';
import { HttpProblem, PROBLEM_CONTENT_TYPE } from './problem.ts';

function probes(checks: Probes['checks'] = {}): Probes {
  return { checks, close: async () => undefined };
}

let app: FastifyInstance;

async function start(
  env: NodeJS.ProcessEnv = {},
  checks: Probes['checks'] = {},
): Promise<FastifyInstance> {
  app = await buildApp(
    loadConfig({ LOG_LEVEL: 'silent', LOG_FORMAT: 'json', ...env }),
    {
      probes: probes(checks),
    },
  );
  return app;
}

afterEach(async () => {
  await app?.close();
});

describe('the probes', () => {
  it('/healthz answers ok', async () => {
    const res = await (await start()).inject('/healthz');
    expect(res.statusCode).toBe(200);
    expect(res.json()).toEqual({ status: 'ok' });
  });

  it('/readyz is ok when every check passes', async () => {
    const res = await (
      await start({}, { database: async () => undefined })
    ).inject('/readyz');
    expect(res.statusCode).toBe(200);
    expect(res.json()).toEqual({ status: 'ok', checks: { database: 'ok' } });
  });

  it('/readyz is 503 with each check when one fails', async () => {
    const res = await (
      await start(
        {},
        {
          database: async () => undefined,
          cache: () => Promise.reject(new Error('down')),
        },
      )
    ).inject('/readyz');
    expect(res.statusCode).toBe(503);
    expect(res.json()).toEqual({
      status: 'unavailable',
      checks: { database: 'ok', cache: 'error' },
    });
  });
});

describe('the API', () => {
  it('serves version 1 under /api/v1', async () => {
    const res = await (await start()).inject('/api/v1/ping');
    expect(res.statusCode).toBe(200);
    expect(res.json()).toEqual({ pong: true });
    expect(res.headers['x-content-type-options']).toBe('nosniff');
  });

  it('keeps a valid request id and makes one otherwise', async () => {
    await start();
    const kept = await app.inject({
      url: '/api/v1/ping',
      headers: { 'x-request-id': 'abc-123' },
    });
    expect(kept.headers['x-request-id']).toBe('abc-123');
    const made = await app.inject({
      url: '/api/v1/ping',
      headers: { 'x-request-id': 'not valid!' },
    });
    expect(made.headers['x-request-id']).toMatch(/^[0-9a-f-]{36}$/);
  });

  it('answers an unknown route with a problem', async () => {
    const res = await (await start()).inject('/api/v1/nothing?x=1');
    expect(res.statusCode).toBe(404);
    expect(res.headers['content-type']).toContain(PROBLEM_CONTENT_TYPE);
    expect(res.json()).toMatchObject({
      type: 'about:blank',
      title: 'Not Found',
      status: 404,
      instance: '/api/v1/nothing',
      code: 'not_found',
      request_id: res.headers['x-request-id'],
    });
  });

  it('turns errors into problems', async () => {
    await start();
    app.get('/boom', async () => {
      throw new Error('secret detail');
    });
    app.get('/taken', async () => {
      throw new HttpProblem(409, 'That slot is taken.', 'booking_taken');
    });
    app.get('/gone', async () => {
      throw new HttpProblem(410, 'Gone for good.');
    });
    app.post(
      '/things',
      { schema: { body: { type: 'object', required: ['name'] } } },
      async () => ({}),
    );
    const boom = await app.inject('/boom');
    expect(boom.statusCode).toBe(500);
    expect(boom.json()).toMatchObject({
      code: 'server_error',
      detail: 'The server could not complete the request.',
    });
    expect((await app.inject('/taken')).json()).toMatchObject({
      status: 409,
      title: 'Conflict',
      detail: 'That slot is taken.',
      code: 'booking_taken',
    });
    expect((await app.inject('/gone')).json()).toMatchObject({
      status: 410,
      code: 'error',
    });
    const invalid = await app.inject({
      method: 'POST',
      url: '/things',
      payload: {},
    });
    expect(invalid.statusCode).toBe(400);
    expect(invalid.json()).toMatchObject({ code: 'invalid' });
  });

  it('rate-limits the API but not the probes', async () => {
    await start({ RATE_LIMIT_PER_MINUTE: '1' });
    expect((await app.inject('/api/v1/ping')).statusCode).toBe(200);
    const limited = await app.inject('/api/v1/ping');
    expect(limited.statusCode).toBe(429);
    expect(limited.json()).toMatchObject({ code: 'rate_limited' });
    expect((await app.inject('/healthz')).statusCode).toBe(200);
    expect((await app.inject('/healthz')).statusCode).toBe(200);
  });

  it('allows only the configured CORS origins', async () => {
    await start({ CORS_ORIGINS: 'http://localhost:3000' });
    const allowed = await app.inject({
      url: '/api/v1/ping',
      headers: { origin: 'http://localhost:3000' },
    });
    expect(allowed.headers['access-control-allow-origin']).toBe(
      'http://localhost:3000',
    );
    const other = await app.inject({
      url: '/api/v1/ping',
      headers: { origin: 'http://elsewhere.test' },
    });
    expect(other.headers['access-control-allow-origin']).toBeUndefined();
  });
});

describe('the API docs', () => {
  it('serve the OpenAPI document and the reference page', async () => {
    await start();
    const schema = await app.inject(SCHEMA_PATH);
    expect(schema.statusCode).toBe(200);
    expect(schema.json()).toMatchObject({ openapi: '3.1.0' });
    const moved = await app.inject(DOCS_PATH);
    expect(moved.statusCode).toBe(301);
    expect(moved.headers.location).toBe(`${DOCS_PATH}/`);
    const page = await app.inject(`${DOCS_PATH}/`);
    expect(page.statusCode).toBe(200);
    expect(page.headers['content-type']).toContain('text/html');
  });

  it('are off when asked', async () => {
    await start({ API_DOCS_ENABLED: 'false' });
    expect((await app.inject(SCHEMA_PATH)).statusCode).toBe(404);
  });
});
