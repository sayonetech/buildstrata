import type { FastifyBaseLogger } from 'fastify';
import type { Check } from './probes.ts';

export interface Readiness {
  status: 'ok' | 'unavailable';
  checks: Record<string, string>;
}

export const TIMEOUT_MS = 3000;

function withTimeout(check: Promise<void>, ms: number): Promise<void> {
  let timer: NodeJS.Timeout | undefined;
  const timeout = new Promise<never>((_, reject) => {
    timer = setTimeout(() => reject(new Error('timed out')), ms);
  });
  return Promise.race([check, timeout]).finally(() => clearTimeout(timer));
}

/** Every check, run together; "ok" or "error" each, and "ok" overall only when all pass. */
export async function readiness(
  checks: Record<string, Check>,
  log: FastifyBaseLogger,
  ms = TIMEOUT_MS,
): Promise<Readiness> {
  const names = Object.keys(checks);
  const results = await Promise.allSettled(
    names.map((name) => withTimeout(checks[name]!(), ms)),
  );
  const out: Record<string, string> = {};
  results.forEach((result, i) => {
    const name = names[i]!;
    if (result.status === 'fulfilled') {
      out[name] = 'ok';
    } else {
      log.warn(`readiness check ${name} failed: ${String(result.reason)}`);
      out[name] = 'error';
    }
  });
  const ready = results.every((result) => result.status === 'fulfilled');
  return { status: ready ? 'ok' : 'unavailable', checks: out };
}
