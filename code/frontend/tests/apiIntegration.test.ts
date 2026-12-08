import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import { env } from '../src/config/env.ts';
import { ApiClientError, createApiClient } from '../src/services/apiClient.ts';
import {
  VERIFICATION_RUN_TIMEOUT_MS,
  buildVerificationRunRequest,
  fetchVerificationReport,
  prepareVerificationRequest,
  resolveSubmissionIdempotencyKey,
  runVerification,
  submitVerificationWorkspace,
} from '../src/services/verificationService.ts';
import type { VerificationPipelineReport } from '../src/types/apiVerification.ts';

function jsonResponse(
  body: unknown,
  init: { status?: number; headers?: Record<string, string> } = {},
): Response {
  const status = init.status ?? 200;
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      'Content-Type': 'application/json',
      ...init.headers,
    },
  });
}

function makeSampleReport(
  overrides: Partial<VerificationPipelineReport> = {},
): VerificationPipelineReport {
  return {
    runId: 'run-123',
    projectName: 'add_project',
    language: 'python',
    sourceHash: 'abc123',
    createdAt: '2026-12-07T10:00:00+00:00',
    completedAt: '2026-12-07T10:00:03+00:00',
    status: 'passed',
    overallOutcome: 'completed',
    currentStage: 'report_generation',
    isMock: false,
    stages: [],
    syntaxValidation: {
      isValid: true,
      language: 'python',
      errorCount: 0,
      errors: [],
      warnings: [],
      validationDurationMs: 1.2,
    },
    ast: null,
    properties: [],
    validations: [],
    executions: [],
    defects: [],
    counterexamples: [],
    unsupportedOrInconclusive: [],
    warnings: [],
    errorMessage: null,
    summary: {
      totalPropertiesGenerated: 1,
      structurallyValidCount: 1,
      experimentallyValidatedCount: 1,
      rejectedCount: 0,
      executionsPassed: 1,
      executionsFailed: 0,
      executionsUnsupportedOrError: 0,
      defectsFound: 0,
      counterexamplesFound: 0,
      scientificDisclaimer:
        'Experimental verification results reflect finite Hypothesis testing and static validation only; passing tests do not constitute formal proof of correctness.',
    },
    provenance: {
      sourceProgramId: 'prog-1',
      sourceHash: 'abc123',
      idempotencyKey: 'cs-key-1',
    },
    ...overrides,
  };
}

describe('apiClient', () => {
  it('1. performs successful GET with JSON parsing and base URL normalization', async () => {
    let capturedUrl = '';
    let capturedMethod = '';
    const client = createApiClient({
      baseUrl: 'http://localhost:8000/',
      fetchImpl: async (input, init) => {
        capturedUrl = String(input);
        capturedMethod = init?.method ?? '';
        return jsonResponse({ status: 'ok' });
      },
    });

    const data = await client.get<{ status: string }>('/api/v1/health');
    assert.equal(capturedUrl, 'http://localhost:8000/api/v1/health');
    assert.equal(capturedMethod, 'GET');
    assert.deepEqual(data, { status: 'ok' });
  });

  it('2 & 3. performs successful POST with accurate JSON serialization and headers', async () => {
    let capturedBody = '';
    let capturedContentType = '';
    const client = createApiClient({
      baseUrl: 'http://127.0.0.1:8000',
      fetchImpl: async (_input, init) => {
        capturedBody = String(init?.body ?? '');
        const headers = init?.headers as Record<string, string>;
        capturedContentType = headers['Content-Type'] ?? '';
        return jsonResponse({ accepted: true });
      },
    });

    const payload = { projectName: 'demo', sourceCode: 'def f(x): return x' };
    const result = await client.post<{ accepted: boolean }>(
      '/api/v1/verification/run',
      payload,
    );

    assert.equal(capturedContentType, 'application/json');
    assert.deepEqual(JSON.parse(capturedBody), payload);
    assert.deepEqual(result, { accepted: true });
  });

  it('4. defaults base URL to env.apiBaseUrl', async () => {
    let capturedUrl = '';
    const client = createApiClient({
      fetchImpl: async (input) => {
        capturedUrl = String(input);
        return jsonResponse({ ok: true });
      },
    });

    await client.get('/health');
    assert.equal(capturedUrl, `${env.apiBaseUrl}/health`);
  });

  it('5. normalizes HTTP 413 and 422 errors safely', async () => {
    const client413 = createApiClient({
      baseUrl: 'http://localhost:8000',
      fetchImpl: async () =>
        jsonResponse(
          {
            detail: {
              error: 'source_size_exceeded',
              message: 'Source code exceeds 50000 characters.',
            },
          },
          { status: 413 },
        ),
    });

    await assert.rejects(
      () => client413.post('/api/v1/verification/run', {}),
      (err: unknown) => {
        assert.ok(err instanceof ApiClientError);
        assert.equal(err.code, 'payload_too_large');
        assert.equal(err.status, 413);
        assert.equal(err.detailCode, 'source_size_exceeded');
        assert.equal(err.message, 'Source code exceeds 50000 characters.');
        assert.equal(err.isRetryable, false);
        return true;
      },
    );

    const client422 = createApiClient({
      baseUrl: 'http://localhost:8000',
      fetchImpl: async () =>
        jsonResponse(
          { detail: [{ msg: 'Field required' }] },
          { status: 422 },
        ),
    });

    await assert.rejects(
      () => client422.post('/api/v1/verification/run', {}),
      (err: unknown) => {
        assert.ok(err instanceof ApiClientError);
        assert.equal(err.code, 'validation_error');
        assert.equal(err.status, 422);
        assert.equal(err.message, 'Field required');
        return true;
      },
    );
  });

  it('6. normalizes HTTP 404 errors', async () => {
    const client = createApiClient({
      baseUrl: 'http://localhost:8000',
      fetchImpl: async () =>
        jsonResponse(
          {
            detail: {
              error: 'verification_run_not_found',
              message: 'Run missing-id was not found.',
            },
          },
          { status: 404 },
        ),
    });

    await assert.rejects(
      () => client.get('/api/v1/verification/missing-id'),
      (err: unknown) => {
        assert.ok(err instanceof ApiClientError);
        assert.equal(err.code, 'not_found');
        assert.equal(err.status, 404);
        assert.equal(err.detailCode, 'verification_run_not_found');
        return true;
      },
    );
  });

  it('7. normalizes HTTP 500 errors without exposing internal details', async () => {
    const client = createApiClient({
      baseUrl: 'http://localhost:8000',
      fetchImpl: async () =>
        jsonResponse(
          { detail: 'Traceback (most recent call last): /secret/path.py' },
          { status: 500 },
        ),
    });

    await assert.rejects(
      () => client.get('/api/v1/verification/run-1'),
      (err: unknown) => {
        assert.ok(err instanceof ApiClientError);
        assert.equal(err.code, 'server_error');
        assert.equal(err.status, 500);
        assert.equal(err.isRetryable, true);
        assert.ok(!err.message.includes('Traceback'));
        assert.ok(!err.message.includes('/secret/path.py'));
        return true;
      },
    );
  });

  it('8. normalizes network failures', async () => {
    const client = createApiClient({
      baseUrl: 'http://localhost:8000',
      fetchImpl: async () => {
        throw new TypeError('Failed to fetch');
      },
    });

    await assert.rejects(
      () => client.get('/api/v1/health'),
      (err: unknown) => {
        assert.ok(err instanceof ApiClientError);
        assert.equal(err.code, 'network_error');
        assert.equal(err.status, null);
        assert.equal(err.isRetryable, true);
        return true;
      },
    );
  });

  it('9. detects invalid JSON responses', async () => {
    const client = createApiClient({
      baseUrl: 'http://localhost:8000',
      fetchImpl: async () =>
        new Response('{not valid json', {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
    });

    await assert.rejects(
      () => client.get('/api/v1/health'),
      (err: unknown) => {
        assert.ok(err instanceof ApiClientError);
        assert.equal(err.code, 'invalid_json');
        assert.equal(err.status, 200);
        return true;
      },
    );
  });

  it('10. detects unexpected non-JSON content types', async () => {
    const client = createApiClient({
      baseUrl: 'http://localhost:8000',
      fetchImpl: async () =>
        new Response('<html>502 Bad Gateway</html>', {
          status: 200,
          headers: { 'Content-Type': 'text/html' },
        }),
    });

    await assert.rejects(
      () => client.get('/api/v1/health'),
      (err: unknown) => {
        assert.ok(err instanceof ApiClientError);
        assert.equal(err.code, 'unexpected_content_type');
        assert.equal(err.status, 200);
        return true;
      },
    );
  });

  it('11. distinguishes client timeout from explicit cancellation', async () => {
    const client = createApiClient({
      baseUrl: 'http://localhost:8000',
      fetchImpl: async (_input, init) =>
        new Promise<Response>((_resolve, reject) => {
          init?.signal?.addEventListener('abort', () => {
            const abortErr = new Error('Aborted');
            abortErr.name = 'AbortError';
            reject(abortErr);
          });
        }),
    });

    await assert.rejects(
      () => client.get('/api/v1/verification/slow', { timeoutMs: 15 }),
      (err: unknown) => {
        assert.ok(err instanceof ApiClientError);
        assert.equal(err.code, 'timeout');
        assert.equal(err.isTimeout, true);
        assert.equal(err.isCancelled, false);
        assert.equal(err.isRetryable, true);
        return true;
      },
    );
  });

  it('12 & 13. supports caller-provided AbortSignal and explicit cancellation', async () => {
    const client = createApiClient({
      baseUrl: 'http://localhost:8000',
      fetchImpl: async (_input, init) =>
        new Promise<Response>((_resolve, reject) => {
          init?.signal?.addEventListener('abort', () => {
            const abortErr = new Error('Aborted');
            abortErr.name = 'AbortError';
            reject(abortErr);
          });
        }),
    });

    // Pre-aborted signal
    const preAborted = new AbortController();
    preAborted.abort();
    await assert.rejects(
      () => client.get('/api/v1/health', { signal: preAborted.signal }),
      (err: unknown) => {
        assert.ok(err instanceof ApiClientError);
        assert.equal(err.code, 'cancelled');
        assert.equal(err.isCancelled, true);
        assert.equal(err.isTimeout, false);
        return true;
      },
    );

    // Mid-flight caller abort
    const midController = new AbortController();
    setTimeout(() => midController.abort(), 10);
    await assert.rejects(
      () =>
        client.get('/api/v1/health', {
          signal: midController.signal,
          timeoutMs: 5000,
        }),
      (err: unknown) => {
        assert.ok(err instanceof ApiClientError);
        assert.equal(err.code, 'cancelled');
        assert.equal(err.isCancelled, true);
        assert.equal(err.isTimeout, false);
        assert.equal(err.isRetryable, false);
        return true;
      },
    );
  });
});

describe('verificationService', () => {
  it('14 & 15. reuses idempotency key on retries and rotates key when source or config changes', () => {
    const baseInput = {
      projectName: 'sample',
      sourceCode: 'def add(a: int, b: int) -> int:\n    return a + b\n',
    };

    const first = resolveSubmissionIdempotencyKey(baseInput);
    const retry = resolveSubmissionIdempotencyKey(
      { ...baseInput, projectName: '  sample  ' },
      first,
    );
    assert.equal(retry.idempotencyKey, first.idempotencyKey);

    const editedSource = resolveSubmissionIdempotencyKey(
      { ...baseInput, sourceCode: 'def add(a: int, b: int) -> int:\n    return a - b\n' },
      first,
    );
    assert.notEqual(editedSource.idempotencyKey, first.idempotencyKey);

    const editedConfig = resolveSubmissionIdempotencyKey(
      { ...baseInput, executionConfig: { maxExamples: 100 } },
      first,
    );
    assert.notEqual(editedConfig.idempotencyKey, first.idempotencyKey);

    const req = buildVerificationRunRequest({
      ...baseInput,
      idempotencyKey: first.idempotencyKey,
    });
    assert.equal(req.projectName, 'sample');
    assert.equal(req.language, 'python');
    assert.equal(req.idempotencyKey, first.idempotencyKey);
    assert.ok(typeof req.submittedAt === 'string' && req.submittedAt.length > 0);
  });

  it('16. encodes runId safely in fetchVerificationReport URL', async () => {
    let capturedUrl = '';
    const sample = makeSampleReport({ runId: 'run/with spaces?and#hash' });
    const client = createApiClient({
      baseUrl: 'http://localhost:8000',
      fetchImpl: async (input) => {
        capturedUrl = String(input);
        return jsonResponse(sample);
      },
    });

    const report = await fetchVerificationReport(
      'run/with spaces?and#hash',
      undefined,
      { client, useMockApi: false },
    );

    assert.equal(
      capturedUrl,
      'http://localhost:8000/api/v1/verification/run%2Fwith%20spaces%3Fand%23hash',
    );
    assert.equal(report.runId, 'run/with spaces?and#hash');
  });

  it('17. enforces mock/live separation and preserves failed backend reports', async () => {
    let fetchCalled = false;
    const client = createApiClient({
      baseUrl: 'http://localhost:8000',
      fetchImpl: async () => {
        fetchCalled = true;
        return jsonResponse(makeSampleReport());
      },
    });

    const req = buildVerificationRunRequest({
      projectName: 'demo',
      sourceCode: 'def f(): return 1',
    });

    // Must not call API when mock mode is enabled
    await assert.rejects(
      () => runVerification(req, undefined, { client, useMockApi: true }),
      (err: unknown) => err instanceof ApiClientError,
    );
    await assert.rejects(
      () => fetchVerificationReport('run-1', undefined, { client, useMockApi: true }),
      (err: unknown) => err instanceof ApiClientError,
    );
    assert.equal(fetchCalled, false);

    // Preserves failed / syntax_invalid backend report without converting to passed
    const syntaxInvalidReport = makeSampleReport({
      status: 'failed',
      overallOutcome: 'syntax_invalid',
      errorMessage: 'SyntaxError at line 1',
    });
    const liveClient = createApiClient({
      baseUrl: 'http://localhost:8000',
      fetchImpl: async () => jsonResponse(syntaxInvalidReport),
    });

    const result = await runVerification(req, undefined, {
      client: liveClient,
      useMockApi: false,
      timeoutMs: VERIFICATION_RUN_TIMEOUT_MS,
    });
    assert.equal(result.overallOutcome, 'syntax_invalid');
    assert.equal(result.status, 'failed');

    // Mock boundary remains functional when env.useMockApi is true
    const mockReq = prepareVerificationRequest('demo', 'def f(): return 1');
    const preview = submitVerificationWorkspace(mockReq);
    assert.equal(preview.mode, 'mock_pending');
  });
});
