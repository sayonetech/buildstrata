import type { Params } from 'nestjs-pino';
import { genReqId } from './common/request-id.js';
import type { Config } from './config/config.js';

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

/** nestjs-pino's settings: JSON lines when LOG_FORMAT=json, else readable text (never in production). */
export function loggerParams(config: Config): Params {
  const pretty = config.logFormat !== 'json' && config.env !== 'production';
  return {
    pinoHttp: {
      level: config.logLevel,
      genReqId,
      redact: { paths: REDACTED, censor: '[REDACTED]' },
      // The probes run every few seconds: logging them would hide everything else.
      autoLogging: {
        ignore: (req) => req.url === '/healthz' || req.url === '/readyz',
      },
      transport: pretty
        ? { target: 'pino-pretty', options: { singleLine: true } }
        : undefined,
    },
  };
}
