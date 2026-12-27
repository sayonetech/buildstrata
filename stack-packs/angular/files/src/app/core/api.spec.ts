import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { firstValueFrom } from 'rxjs';
import { API_URL, Api, ApiError } from './api';

describe('Api', () => {
  let api: Api;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        { provide: API_URL, useValue: 'http://api.test/' },
      ],
    });
    api = TestBed.inject(Api);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
  });

  it('defaults to the local backend', () => {
    TestBed.resetTestingModule();
    expect(TestBed.inject(API_URL)).toBe('http://localhost:8000');
  });

  it('returns the JSON body', async () => {
    const answer = firstValueFrom(api.get<{ id: number }[]>('/api/v1/things'));
    http.expectOne('http://api.test/api/v1/things').flush([{ id: 1 }]);
    expect(await answer).toEqual([{ id: 1 }]);
  });

  it('sends the body', async () => {
    const created = firstValueFrom(api.post('/api/v1/things', { name: 'a' }));
    const req = http.expectOne('http://api.test/api/v1/things');
    expect(req.request.method).toBe('POST');
    expect(req.request.body).toEqual({ name: 'a' });
    req.flush({ id: 2 });
    expect(await created).toEqual({ id: 2 });
  });

  it('patches', async () => {
    const patched = firstValueFrom(api.patch('/api/v1/things/2', { done: true }));
    const req = http.expectOne({ method: 'PATCH', url: 'http://api.test/api/v1/things/2' });
    expect(req.request.body).toEqual({ done: true });
    req.flush({ id: 2 });
    expect(await patched).toEqual({ id: 2 });
  });

  it('puts and deletes', async () => {
    const put = firstValueFrom(api.put('/api/v1/things/2', { name: 'b' }));
    http.expectOne({ method: 'PUT', url: 'http://api.test/api/v1/things/2' }).flush({ id: 2 });
    expect(await put).toEqual({ id: 2 });
    const removed = firstValueFrom(api.delete('/api/v1/things/2'));
    http.expectOne({ method: 'DELETE', url: 'http://api.test/api/v1/things/2' }).flush(null);
    expect(await removed).toBeNull();
  });

  it('throws the problem the backend sent', async () => {
    const answer = firstValueFrom(api.get('/api/v1/things/9'));
    http
      .expectOne('http://api.test/api/v1/things/9')
      .flush(
        { title: 'Not Found', status: 404, detail: 'No such thing.' },
        { status: 404, statusText: 'Not Found' },
      );
    const error = await answer.catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 404, message: 'No such thing.' });
  });

  it('throws a plain error for a body that is not JSON', async () => {
    const answer = firstValueFrom(api.get('/api/v1/things'));
    http
      .expectOne('http://api.test/api/v1/things')
      .flush('Bad gateway', { status: 502, statusText: 'Bad Gateway' });
    await expect(answer).rejects.toMatchObject({
      status: 502,
      problem: null,
      message: 'Request failed with 502',
    });
  });
});
