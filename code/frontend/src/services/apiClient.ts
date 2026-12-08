import { env } from '../config/env.ts';

export type ApiErrorCode =
  | 'bad_request'
  | 'payload_too_large'
  | 'validation_error'
  | 'not_found'
  | 'server_error'
  | 'http_error'
  | 'network_error'
  | 'timeout'
  | 'cancelled'
  | 'invalid_json'
  | 'unexpected_content_type';

export interface ApiClientErrorOptions {
  code: ApiErrorCode;
  message: string;
  status: number | null;
  detailCode?: string;
  isRetryable?: boolean;
  isTimeout?: boolean;
  isCancelled?: boolean;
}

/**
 * Normalized error thrown by the centralized API client.
 * Never exposes raw backend stack traces or internal file paths.
 */
export class ApiClientError extends Error {
  readonly code: ApiErrorCode;
  readonly status: number | null;
  readonly detailCode?: string;
  readonly isRetryable: boolean;
  readonly isTimeout: boolean;
  readonly isCancelled: boolean;

  constructor(options: ApiClientErrorOptions) {
    super(options.message);
    this.name = 'ApiClientError';
    this.code = options.code;
    this.status = options.status;
    this.detailCode = options.detailCode;
    this.isRetryable = options.isRetryable ?? false;
    this.isTimeout = options.isTimeout ?? false;
    this.isCancelled = options.isCancelled ?? false;
  }
}

export interface ApiRequestOptions {
  signal?: AbortSignal;
  timeoutMs?: number;
  headers?: Record<string, string>;
  fetchImpl?: typeof fetch;
}

export interface ApiClientConfig {
  baseUrl?: string;
  defaultTimeoutMs?: number;
  fetchImpl?: typeof fetch;
}

const DEFAULT_TIMEOUT_MS = 15_000;

function normalizeBaseUrl(baseUrl: string): string {
  return baseUrl.replace(/\/+$/, '');
}

function isJsonContentType(contentType: string): boolean {
  const normalized = contentType.toLowerCase();
  return normalized.includes('application/json') || normalized.includes('+json');
}

function extractSafeErrorDetails(
  payload: unknown,
  status: number,
): { message: string; detailCode?: string } {
  if (status >= 500) {
    return {
      message:
        'The verification service encountered an internal error. Please try again later.',
    };
  }

  if (payload && typeof payload === 'object') {
    const record = payload as Record<string, unknown>;

    // FastAPI HTTPException(detail={"error": ..., "message": ...})
    if (record.detail && typeof record.detail === 'object') {
      const detailObj = record.detail as Record<string, unknown>;
      const detailCode =
        typeof detailObj.error === 'string' ? detailObj.error : undefined;
      if (typeof detailObj.message === 'string' && detailObj.message.trim()) {
        return { message: detailObj.message, detailCode };
      }
    }

    // FastAPI HTTPException(detail="...")
    if (typeof record.detail === 'string' && record.detail.trim()) {
      return { message: record.detail };
    }

    // FastAPI 422 validation error array: detail: [{ msg: ... }]
    if (Array.isArray(record.detail) && record.detail.length > 0) {
      const first = record.detail[0];
      if (
        first &&
        typeof first === 'object' &&
        typeof (first as Record<string, unknown>).msg === 'string'
      ) {
        return {
          message: String((first as Record<string, unknown>).msg),
          detailCode: 'validation_error',
        };
      }
    }

    if (typeof record.message === 'string' && record.message.trim()) {
      const detailCode =
        typeof record.error === 'string' ? record.error : undefined;
      return { message: record.message, detailCode };
    }
  }

  switch (status) {
    case 400:
      return { message: 'The request could not be processed due to invalid input.' };
    case 404:
      return { message: 'The requested verification resource was not found.' };
    case 413:
      return {
        message:
          'The submitted Python source code exceeds the maximum allowed size.',
      };
    case 422:
      return { message: 'The submitted request failed validation.' };
    default:
      return { message: `Request failed with HTTP status ${status}.` };
  }
}

function mapStatusToErrorCode(status: number): ApiErrorCode {
  if (status === 400) return 'bad_request';
  if (status === 404) return 'not_found';
  if (status === 413) return 'payload_too_large';
  if (status === 422) return 'validation_error';
  if (status >= 500) return 'server_error';
  return 'http_error';
}

export interface ApiClient {
  get<T>(path: string, options?: ApiRequestOptions): Promise<T>;
  post<T>(path: string, body: unknown, options?: ApiRequestOptions): Promise<T>;
}

/**
 * Creates a reusable HTTP client for the CodeSentinel AI backend.
 */
export function createApiClient(config: ApiClientConfig = {}): ApiClient {
  const defaultTimeoutMs = config.defaultTimeoutMs ?? DEFAULT_TIMEOUT_MS;

  async function request<T>(
    method: 'GET' | 'POST',
    path: string,
    body: unknown,
    options: ApiRequestOptions = {},
  ): Promise<T> {
    const baseUrl = normalizeBaseUrl(config.baseUrl ?? env.apiBaseUrl);
    const normalizedPath = path.startsWith('/') ? path : `/${path}`;
    const url = `${baseUrl}${normalizedPath}`;
    const timeoutMs = options.timeoutMs ?? defaultTimeoutMs;
    const fetchFn = options.fetchImpl ?? config.fetchImpl ?? globalThis.fetch;

    if (typeof fetchFn !== 'function') {
      throw new ApiClientError({
        code: 'network_error',
        message: 'Fetch API is unavailable in this environment.',
        status: null,
        isRetryable: false,
      });
    }

    if (options.signal?.aborted) {
      throw new ApiClientError({
        code: 'cancelled',
        message: 'The request was cancelled before it was sent.',
        status: null,
        isCancelled: true,
        isRetryable: false,
      });
    }

    const controller = new AbortController();
    let timedOut = false;
    let callerCancelled = false;

    const onCallerAbort = () => {
      callerCancelled = true;
      controller.abort();
    };

    if (options.signal) {
      options.signal.addEventListener('abort', onCallerAbort, { once: true });
    }

    const timeoutId =
      timeoutMs > 0
        ? setTimeout(() => {
            timedOut = true;
            controller.abort();
          }, timeoutMs)
        : null;

    let response: Response;
    try {
      const headers: Record<string, string> = {
        Accept: 'application/json',
        ...options.headers,
      };
      const init: RequestInit = {
        method,
        headers,
        signal: controller.signal,
      };

      if (method === 'POST') {
        headers['Content-Type'] = 'application/json';
        init.body = JSON.stringify(body);
      }

      response = await fetchFn(url, init);
    } catch (error) {
      if (timedOut) {
        throw new ApiClientError({
          code: 'timeout',
          message:
            'The client timed out waiting for the backend response. Backend execution may still be running.',
          status: null,
          isTimeout: true,
          isCancelled: false,
          isRetryable: true,
        });
      }

      if (
        callerCancelled ||
        (error instanceof Error && error.name === 'AbortError')
      ) {
        throw new ApiClientError({
          code: 'cancelled',
          message: 'The request was cancelled.',
          status: null,
          isCancelled: true,
          isTimeout: false,
          isRetryable: false,
        });
      }

      throw new ApiClientError({
        code: 'network_error',
        message:
          'Unable to reach the CodeSentinel backend service. Check network connectivity and server status.',
        status: null,
        isRetryable: true,
      });
    } finally {
      if (timeoutId !== null) {
        clearTimeout(timeoutId);
      }
      if (options.signal) {
        options.signal.removeEventListener('abort', onCallerAbort);
      }
    }

    const contentType = response.headers.get('content-type') ?? '';

    if (!response.ok) {
      let parsedErrorBody: unknown = null;
      if (isJsonContentType(contentType)) {
        try {
          const text = await response.text();
          parsedErrorBody = text ? JSON.parse(text) : null;
        } catch {
          parsedErrorBody = null;
        }
      }
      const { message, detailCode } = extractSafeErrorDetails(
        parsedErrorBody,
        response.status,
      );
      const code = mapStatusToErrorCode(response.status);
      throw new ApiClientError({
        code,
        message,
        status: response.status,
        detailCode,
        isRetryable: response.status >= 500,
      });
    }

    if (!isJsonContentType(contentType)) {
      throw new ApiClientError({
        code: 'unexpected_content_type',
        message: 'Received an unexpected non-JSON response from the server.',
        status: response.status,
        isRetryable: false,
      });
    }

    let rawText: string;
    try {
      rawText = await response.text();
    } catch {
      throw new ApiClientError({
        code: 'invalid_json',
        message: 'Failed to read the JSON response body from the server.',
        status: response.status,
        isRetryable: false,
      });
    }

    try {
      return JSON.parse(rawText) as T;
    } catch {
      throw new ApiClientError({
        code: 'invalid_json',
        message: 'Received malformed JSON from the server.',
        status: response.status,
        isRetryable: false,
      });
    }
  }

  return {
    get<T>(path: string, options?: ApiRequestOptions): Promise<T> {
      return request<T>('GET', path, undefined, options);
    },
    post<T>(path: string, body: unknown, options?: ApiRequestOptions): Promise<T> {
      return request<T>('POST', path, body, options);
    },
  };
}

export const apiClient = createApiClient();
