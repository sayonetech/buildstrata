import {
  type ArgumentsHost,
  BadRequestException,
  HttpException,
  ServiceUnavailableException,
} from '@nestjs/common';
import { ProblemFilter } from './problem.filter.js';

function run(exception: unknown, id?: unknown) {
  const sent: {
    status?: number;
    type?: string;
    body?: Record<string, unknown>;
  } = {};
  const res = {
    status(code: number) {
      sent.status = code;
      return this;
    },
    type(value: string) {
      sent.type = value;
      return this;
    },
    json(body: Record<string, unknown>) {
      sent.body = body;
      return this;
    },
  };
  const req = { originalUrl: '/api/v1/things?page=2', id };
  const host = {
    switchToHttp: () => ({ getRequest: () => req, getResponse: () => res }),
  } as unknown as ArgumentsHost;
  new ProblemFilter().catch(exception, host);
  return sent;
}

describe('ProblemFilter', () => {
  it('writes a problem for an HttpException', () => {
    const sent = run(new BadRequestException('Bad page.'), 'r1');
    expect(sent.status).toBe(400);
    expect(sent.type).toBe('application/problem+json');
    expect(sent.body).toEqual({
      type: 'about:blank',
      title: 'Bad Request',
      status: 400,
      detail: 'Bad page.',
      instance: '/api/v1/things',
      code: 'bad_request',
      request_id: 'r1',
    });
  });

  it('joins a list of messages', () => {
    const sent = run(
      new BadRequestException(['name is empty', 'age is negative']),
    );
    expect(sent.body?.detail).toBe('name is empty; age is negative');
    expect(sent.body?.request_id).toBeNull();
  });

  it('uses a plain string response as the detail', () => {
    const sent = run(new HttpException('I am a teapot.', 418));
    expect(sent.body).toMatchObject({
      status: 418,
      detail: 'I am a teapot.',
      code: 'error',
    });
  });

  it('falls back to the exception message for an object without one', () => {
    const sent = run(new HttpException({ reason: 'x' }, 409));
    expect(sent.body).toMatchObject({
      code: 'conflict',
      detail: 'Http Exception',
    });
  });

  it('reports a 5xx HttpException as a server error', () => {
    const sent = run(new ServiceUnavailableException());
    expect(sent.body).toMatchObject({ status: 503, code: 'server_error' });
  });

  it('hides anything that is not an HttpException', () => {
    const sent = run('a thrown string');
    expect(sent.body).toMatchObject({
      status: 500,
      title: 'Internal Server Error',
      code: 'server_error',
    });
  });

  it('names an unknown status plainly', () => {
    const sent = run(new HttpException('Odd.', 599));
    expect(sent.body).toMatchObject({ title: 'Error', code: 'server_error' });
  });
});
