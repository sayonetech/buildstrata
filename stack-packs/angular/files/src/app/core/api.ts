import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Injectable, InjectionToken, inject } from '@angular/core';
import { Observable, catchError, throwError } from 'rxjs';
import { environment } from '../../environments/environment';

/** The backend's address; environment.apiUrl unless a test or a provider sets another. */
export const API_URL = new InjectionToken<string>('API_URL', {
  factory: () => environment.apiUrl,
});

/** An RFC 9457 problem document, as the backend sends for every error. */
export interface Problem {
  type?: string;
  title?: string;
  status?: number;
  detail?: string;
  code?: string;
  request_id?: string | null;
}

/** A response that was not 2xx; `problem` holds the backend's problem+json body when it sent one. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly problem: Problem | null,
  ) {
    super(problem?.detail || problem?.title || `Request failed with ${status}`);
    this.name = 'ApiError';
  }
}

/** The one way to call the backend: `inject(Api).get<User[]>('/api/v1/users')`. Errors arrive as ApiError. */
@Injectable({ providedIn: 'root' })
export class Api {
  private readonly http = inject(HttpClient);
  private readonly base = inject(API_URL).replace(/\/+$/, '');

  get<T>(path: string): Observable<T> {
    return this.http.get<T>(this.url(path)).pipe(catchError(toApiError));
  }

  post<T>(path: string, body: unknown): Observable<T> {
    return this.http.post<T>(this.url(path), body).pipe(catchError(toApiError));
  }

  put<T>(path: string, body: unknown): Observable<T> {
    return this.http.put<T>(this.url(path), body).pipe(catchError(toApiError));
  }

  patch<T>(path: string, body: unknown): Observable<T> {
    return this.http.patch<T>(this.url(path), body).pipe(catchError(toApiError));
  }

  delete<T>(path: string): Observable<T> {
    return this.http.delete<T>(this.url(path)).pipe(catchError(toApiError));
  }

  private url(path: string): string {
    return `${this.base}${path}`;
  }
}

// HttpClient reports every failure as an HttpErrorResponse; its `error` is the parsed body.
function toApiError(error: HttpErrorResponse): Observable<never> {
  const body: unknown = error.error;
  const problem = body !== null && typeof body === 'object' ? (body as Problem) : null;
  return throwError(() => new ApiError(error.status, problem));
}
