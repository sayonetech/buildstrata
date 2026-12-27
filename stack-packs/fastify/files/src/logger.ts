import type { FastifyServerOptions } from 'fastify';
import type { Config } from './config.ts';

// Never logged as they are: header values and body fields that hold secrets or personal data. Add a key here
// before you log a new object that may carry one. Log ids, not personal data.
export const REDACTED = [
  'req.headers.authorization',
  'req.headers.cookie',
  'res.headers["set-cookie"]',
  '*.password',
  '*.token',
  '*.secret',
  '*.email',
  '*.phone',
];

// The probes run every few seconds: logging them would hide everything else.
export const QUIET_PATHS = new Set(['/healthz', '/readyz']);

/** Fastify's logger (pino): JSON lines when LOG_FORMAT=json, else readable text (never in production). */
export function loggerOptions(config: Config): FastifyServerOptions['logger'] {
  const pretty = config.logFormat !== 'json' && config.env !== 'production';
  return {
    level: config.logLevel,
    redact: { paths: REDACTED, censor: '[REDACTED]' },
    transport: pretty
      ? { target: 'pino-pretty', options: { singleLine: true } }
      : undefined,
  };
}
