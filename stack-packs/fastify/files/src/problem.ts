import type { FastifyError, FastifyReply, FastifyRequest } from 'fastify';
import { STATUS_CODES } from 'node:http';

// API errors as RFC 9457 problem details (application/problem+json), with an error `code` and the `request_id`:
//   {"type": "about:blank", "title": "Not Found", "status": 404, "detail": "Route GET:/api/v1/things/9 not found",
//    "instance": "/api/v1/things/9", "code": "not_found", "request_id": "..."}
// For your own errors throw an HttpProblem: throw new HttpProblem(409, 'That slot is taken.', 'booking_taken').
// List each code your API returns in the docs. https://www.rfc-editor.org/rfc/rfc9457
export const PROBLEM_CONTENT_TYPE = 'application/problem+json';

const CODES: Record<number, string> = {
  400: 'bad_request',
  401: 'unauthorized',
  403: 'forbidden',
  404: 'not_found',
  405: 'method_not_allowed',
  409: 'conflict',
  413: 'payload_too_large',
  415: 'unsupported_media_type',
  422: 'invalid',
  429: 'rate_limited',
};

/** An error the API reports to the caller as it is: status, detail and code. */
export class HttpProblem extends Error {
  readonly statusCode: number;
  readonly code: string;

  constructor(statusCode: number, detail: string, code?: string) {
    super(detail);
    this.name = 'HttpProblem';
    this.statusCode = statusCode;
    this.code = code ?? CODES[statusCode] ?? 'error';
  }
}

export interface Problem {
  type: string;
  title: string;
  status: number;
  detail: string;
  instance: string;
  code: string;
  request_id: string;
}

export function problem(
  request: FastifyRequest,
  status: number,
  detail: string,
  code: string,
): Problem {
  return {
    type: 'about:blank',
    title: STATUS_CODES[status] ?? 'Error',
    status,
    detail,
    instance: request.url.split('?')[0] ?? request.url,
    code,
    request_id: request.id,
  };
}

/** Fastify's error handler: every error becomes a problem; a 5xx hides its message and is logged. */
export function sendProblem(
  error: FastifyError | HttpProblem,
  request: FastifyRequest,
  reply: FastifyReply,
): FastifyReply {
  const status =
    typeof error.statusCode === 'number' && error.statusCode >= 400
      ? error.statusCode
      : 500;
  let detail = error.message;
  let code: string;
  if (error instanceof HttpProblem) {
    code = error.code;
  } else if ('validation' in error && error.validation) {
    code = 'invalid';
  } else {
    code = CODES[status] ?? (status >= 500 ? 'server_error' : 'error');
  }
  if (status >= 500) {
    request.log.error({ err: error }, 'request failed');
    detail = 'The server could not complete the request.';
    code = 'server_error';
  }
  return reply
    .status(status)
    .type(PROBLEM_CONTENT_TYPE)
    .send(problem(request, status, detail, code));
}

export function sendNotFound(
  request: FastifyRequest,
  reply: FastifyReply,
): FastifyReply {
  return reply
    .status(404)
    .type(PROBLEM_CONTENT_TYPE)
    .send(
      problem(
        request,
        404,
        `Route ${request.method}:${request.url.split('?')[0]} not found`,
        'not_found',
      ),
    );
}
