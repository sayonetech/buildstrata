import { ApiError, apiFetch, backendIsUp } from './api';
import { apiUrl, DEFAULT_API_URL } from './config';

function reply(status: number, body?: unknown, type = 'application/json') {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: new Headers(body === undefined ? {} : { 'Content-Type': type }),
    json: async () => body,
  } as Response;
}

const fetchMock = jest.fn();

beforeEach(() => {
  fetchMock.mockReset();
  globalThis.fetch = fetchMock;
});

describe('apiUrl', () => {
  test('defaults to the backend on this computer', () => {
    expect(apiUrl(undefined)).toBe(DEFAULT_API_URL);
    expect(apiUrl('  ')).toBe(DEFAULT_API_URL);
  });

  test('drops trailing slashes', () => {
    expect(apiUrl('http://10.0.2.2:8000/')).toBe('http://10.0.2.2:8000');
  });
});

describe('apiFetch', () => {
  test('returns the JSON body', async () => {
    fetchMock.mockResolvedValue(reply(200, { id: 1 }));
    await expect(apiFetch('/api/v1/things/1', {}, 'http://api')).resolves.toEqual({ id: 1 });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('http://api/api/v1/things/1');
    expect(init.headers.get('Accept')).toContain('application/problem+json');
  });

  test('sends JSON when there is a body', async () => {
    fetchMock.mockResolvedValue(reply(201, { id: 2 }));
    await apiFetch('/api/v1/things', { method: 'POST', body: '{}' }, 'http://api');
    expect(fetchMock.mock.calls[0][1].headers.get('Content-Type')).toBe('application/json');
  });

  test('returns nothing for 204', async () => {
    fetchMock.mockResolvedValue(reply(204));
    await expect(apiFetch('/api/v1/things/1', { method: 'DELETE' }, 'http://api')).resolves.toBe(
      undefined,
    );
  });

  test('throws ApiError with the problem document', async () => {
    const problem = { title: 'Not found', status: 404, detail: 'No thing 9' };
    fetchMock.mockResolvedValue(reply(404, problem, 'application/problem+json'));
    const error = await apiFetch('/api/v1/things/9', {}, 'http://api').catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(404);
    expect((error as ApiError).problem).toEqual(problem);
    expect((error as ApiError).message).toBe('No thing 9');
  });

  test('throws ApiError without a body', async () => {
    fetchMock.mockResolvedValue(reply(502));
    await expect(apiFetch('/api/v1/things', {}, 'http://api')).rejects.toThrow('HTTP 502');
  });

  test('uses EXPO_PUBLIC_API_URL by default', async () => {
    fetchMock.mockResolvedValue(reply(200, {}));
    await apiFetch('/healthz');
    expect(fetchMock.mock.calls[0][0]).toBe(`${apiUrl()}/healthz`);
  });
});

describe('backendIsUp', () => {
  test('is true when /healthz says ok', async () => {
    fetchMock.mockResolvedValue(reply(200, { status: 'ok' }));
    await expect(backendIsUp('http://api')).resolves.toBe(true);
  });

  test('is false when the backend cannot be reached', async () => {
    fetchMock.mockRejectedValue(new TypeError('Network request failed'));
    await expect(backendIsUp('http://api')).resolves.toBe(false);
  });
});
