import { describe, expect, it } from 'vitest';
import { loadConfig } from './config.ts';
import { loggerOptions, QUIET_PATHS, REDACTED } from './logger.ts';

type Options = { transport?: unknown; redact?: unknown; level?: string };

function options(env: NodeJS.ProcessEnv): Options {
  return loggerOptions(loadConfig(env)) as Options;
}

describe('loggerOptions', () => {
  it('writes readable text in development', () => {
    expect(options({}).transport).toMatchObject({ target: 'pino-pretty' });
  });

  it('writes JSON when asked, and always in production', () => {
    expect(options({ LOG_FORMAT: 'json' }).transport).toBeUndefined();
    expect(
      options({ APP_ENV: 'production', DATABASE_URL: 'x' }).transport,
    ).toBeUndefined();
  });

  it('masks secrets and personal data', () => {
    expect(options({ LOG_LEVEL: 'warn' })).toMatchObject({
      level: 'warn',
      redact: { paths: REDACTED, censor: '[REDACTED]' },
    });
    expect(REDACTED).toContain('req.headers.authorization');
  });

  it('does not log the probes', () => {
    expect(QUIET_PATHS.has('/readyz')).toBe(true);
    expect(QUIET_PATHS.has('/api/v1/things')).toBe(false);
  });
});
