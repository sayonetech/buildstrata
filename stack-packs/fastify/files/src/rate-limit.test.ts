import type { FastifyPluginAsyncTypebox } from '@fastify/type-provider-typebox';
import type { FastifyInstance } from 'fastify';
import { Type } from 'typebox';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { buildApp } from './app.ts';
import { loadConfig } from './config.ts';

// A feature added the documented way: its own plugin with its routes, registered in src/routes/v1.ts. The test
// swaps in a v1 that registers it beside the real one, so the limit is checked on a route the app did not ship with.
const bookings: FastifyPluginAsyncTypebox = async (app) => {
  app.get(
    '/bookings',
    { schema: { response: { 200: Type.Array(Type.String()) } } },
    async () => [],
  );
};

vi.mock('./routes/v1.ts', async (importOriginal) => {
  const real = await importOriginal<typeof import('./routes/v1.ts')>();
  const v1: FastifyPluginAsyncTypebox = async (app) => {
    await app.register(real.v1);
    await app.register(bookings);
  };
  return { v1 };
});

let app: FastifyInstance;

afterEach(async () => {
  await app?.close();
});

async function start(limit: number): Promise<FastifyInstance> {
  app = await buildApp(loadConfig({ RATE_LIMIT_PER_MINUTE: String(limit) }), {
    probes: { checks: {}, close: async () => undefined },
  });
  return app;
}

describe('rate limits', () => {
  it('cover a feature plugin registered in v1, and answer 429 as a problem', async () => {
    await start(1);
    expect((await app.inject('/api/v1/bookings')).statusCode).toBe(200);
    const limited = await app.inject('/api/v1/bookings');
    expect(limited.statusCode).toBe(429);
    expect(limited.headers['content-type']).toContain(
      'application/problem+json',
    );
    expect(limited.headers['retry-after']).toBeDefined();
    expect(limited.json()).toMatchObject({ code: 'rate_limited' });
  });

  it('count unknown paths under /api/v1 with the routes, once each', async () => {
    await start(2);
    expect((await app.inject('/api/v1/nothing')).statusCode).toBe(404);
    expect((await app.inject('/api/v1/ping')).statusCode).toBe(200);
    expect((await app.inject('/api/v1/nothing')).statusCode).toBe(429);
    expect((await app.inject('/api/v1/bookings')).statusCode).toBe(429);
  });

  it('never limit the probes', async () => {
    await start(1);
    await app.inject('/api/v1/ping');
    for (let i = 0; i < 3; i += 1) {
      expect((await app.inject('/healthz')).statusCode).toBe(200);
      expect((await app.inject('/readyz')).statusCode).toBe(200);
    }
  });
});
