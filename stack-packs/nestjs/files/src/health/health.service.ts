import { Injectable, Logger } from '@nestjs/common';
import { Probes } from './probes.js';

export interface Readiness {
  status: 'ok' | 'unavailable';
  checks: Record<string, string>;
}

const TIMEOUT_MS = 3000;

function withTimeout(check: Promise<void>): Promise<void> {
  let timer: NodeJS.Timeout | undefined;
  const timeout = new Promise<never>((_, reject) => {
    timer = setTimeout(() => reject(new Error('timed out')), TIMEOUT_MS);
  });
  return Promise.race([check, timeout]).finally(() => clearTimeout(timer));
}

@Injectable()
export class HealthService {
  private readonly logger = new Logger(HealthService.name);

  constructor(private readonly probes: Probes) {}

  /** Every check, run together; "ok" or "error" each, and "ok" overall only when all pass. */
  async readiness(): Promise<Readiness> {
    const names = Object.keys(this.probes.checks);
    const results = await Promise.allSettled(
      names.map((name) => withTimeout(this.probes.checks[name]())),
    );
    const checks: Record<string, string> = {};
    results.forEach((result, i) => {
      if (result.status === 'fulfilled') {
        checks[names[i]] = 'ok';
      } else {
        this.logger.warn(
          `readiness check ${names[i]} failed: ${String(result.reason)}`,
        );
        checks[names[i]] = 'error';
      }
    });
    const ready = results.every((result) => result.status === 'fulfilled');
    return { status: ready ? 'ok' : 'unavailable', checks };
  }
}
