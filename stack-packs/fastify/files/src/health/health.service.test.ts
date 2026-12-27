import type { FastifyBaseLogger } from 'fastify';
import { expect, it, vi } from 'vitest';
import { readiness } from './health.service.ts';

const log = { warn: vi.fn() } as unknown as FastifyBaseLogger;

it('reports a check that takes too long', async () => {
  const result = await readiness(
    { slow: () => new Promise((resolve) => setTimeout(resolve, 1000)) },
    log,
    10,
  );
  expect(result).toEqual({ status: 'unavailable', checks: { slow: 'error' } });
  expect(log.warn).toHaveBeenCalled();
});

it('is ok with nothing to check', async () => {
  expect(await readiness({}, log)).toEqual({ status: 'ok', checks: {} });
});
