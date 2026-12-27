import { randomUUID } from 'node:crypto';
import type { IncomingMessage, ServerResponse } from 'node:http';

// One id per request: in every log line, in the X-Request-Id response header and in API errors. An incoming
// X-Request-Id (from a load balancer or the caller) is kept when it is 1 to 255 letters, digits, `_`, `-` or `@`;
// anything else is replaced by a new UUID.
export const REQUEST_ID_HEADER = 'X-Request-Id';
const VALID = /^[\w\-@]{1,255}$/;

export function requestId(incoming: unknown): string {
  return typeof incoming === 'string' && VALID.test(incoming)
    ? incoming
    : randomUUID();
}

/** pino-http's `genReqId`: picks the id and sends it back. pino-http puts it on `req.id`. */
export function genReqId(req: IncomingMessage, res: ServerResponse): string {
  const id = requestId(req.headers['x-request-id']);
  res.setHeader(REQUEST_ID_HEADER, id);
  return id;
}
