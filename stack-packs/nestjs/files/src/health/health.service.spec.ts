import { HealthService } from './health.service.js';
import type { Probes } from './probes.js';

function service(checks: Probes['checks']): HealthService {
  return new HealthService({ checks } as Probes);
}

describe('HealthService', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('is ready with no checks', async () => {
    await expect(service({}).readiness()).resolves.toEqual({
      status: 'ok',
      checks: {},
    });
  });

  it('reports each check', async () => {
    const readiness = await service({
      database: () => Promise.resolve(),
      cache: () => Promise.reject(new Error('refused')),
    }).readiness();
    expect(readiness).toEqual({
      status: 'unavailable',
      checks: { database: 'ok', cache: 'error' },
    });
  });

  it('fails a check that does not answer in time', async () => {
    vi.useFakeTimers();
    const pending = service({
      database: () => new Promise<void>(() => undefined),
    }).readiness();
    await vi.advanceTimersByTimeAsync(3000);
    await expect(pending).resolves.toEqual({
      status: 'unavailable',
      checks: { database: 'error' },
    });
  });
});
