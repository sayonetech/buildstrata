import type { IncomingMessage } from 'node:http';
import type { Options } from 'pino-http';
import { loadConfig } from './config/config.js';
import { loggerParams, REDACTED } from './logger.js';

function pinoHttp(env: NodeJS.ProcessEnv): Options {
  return loggerParams(loadConfig(env)).pinoHttp as Options;
}

describe('loggerParams', () => {
  it('writes readable text in development', () => {
    expect(pinoHttp({}).transport).toMatchObject({ target: 'pino-pretty' });
  });

  it('writes JSON when asked, and always in production', () => {
    expect(pinoHttp({ LOG_FORMAT: 'json' }).transport).toBeUndefined();
    expect(
      pinoHttp({ APP_ENV: 'production', DATABASE_URL: 'x' }).transport,
    ).toBeUndefined();
  });

  it('masks secrets and personal data', () => {
    expect(pinoHttp({}).redact).toEqual({
      paths: REDACTED,
      censor: '[REDACTED]',
    });
    expect(REDACTED).toContain('req.headers.authorization');
  });

  it('does not log the probes', () => {
    const autoLogging = pinoHttp({}).autoLogging as {
      ignore: (req: IncomingMessage) => boolean;
    };
    expect(autoLogging.ignore({ url: '/readyz' } as IncomingMessage)).toBe(
      true,
    );
    expect(
      autoLogging.ignore({ url: '/api/v1/things' } as IncomingMessage),
    ).toBe(false);
  });
});
