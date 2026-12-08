import { env } from '../config/env.ts';
import type {
  ExecutionConfigInput,
  OracleSourceInput,
  VerificationPipelineReport,
  VerificationRunRequest,
} from '../types/apiVerification.ts';
import type {
  VerificationRequest,
  VerificationSubmissionPreview,
} from '../types/verification.ts';
import {
  type ApiClient,
  ApiClientError,
  apiClient,
} from './apiClient.ts';

/**
 * Default timeout (120 seconds) for synchronous end-to-end verification runs
 * involving LLM generation and isolated Docker Hypothesis execution.
 */
export const VERIFICATION_RUN_TIMEOUT_MS = 120_000;

export interface BuildVerificationRunRequestInput {
  projectName: string;
  sourceCode: string;
  submittedAt?: string;
  fileName?: string | null;
  functionNames?: string[] | null;
  executionConfig?: ExecutionConfigInput;
  oracleSource?: OracleSourceInput | null;
  idempotencyKey?: string;
}

export interface SubmissionKeyState {
  fingerprint: string;
  idempotencyKey: string;
}

export interface VerificationServiceOptions {
  client?: ApiClient;
  timeoutMs?: number;
  useMockApi?: boolean;
}

function generateIdempotencyKey(): string {
  if (
    typeof globalThis.crypto !== 'undefined' &&
    typeof globalThis.crypto.randomUUID === 'function'
  ) {
    return `cs-${globalThis.crypto.randomUUID()}`;
  }
  const randomPart = Math.random().toString(36).slice(2, 10);
  return `cs-${Date.now().toString(36)}-${randomPart}`;
}

/**
 * Computes a stable fingerprint of the logical verification payload
 * so retries reuse the same idempotency key while edits generate a new key.
 */
export function computeSubmissionFingerprint(
  input: Pick<
    BuildVerificationRunRequestInput,
    | 'projectName'
    | 'sourceCode'
    | 'fileName'
    | 'functionNames'
    | 'executionConfig'
    | 'oracleSource'
  >,
): string {
  return JSON.stringify({
    projectName: input.projectName.trim(),
    sourceCode: input.sourceCode,
    fileName: input.fileName ?? null,
    functionNames: input.functionNames ?? null,
    executionConfig: input.executionConfig ?? null,
    oracleSource: input.oracleSource ?? null,
  });
}

/**
 * Resolves the idempotency key for a workspace submission:
 * - Reuses the existing key when retrying the same logical submission (including after timeout).
 * - Generates a fresh key when source code, project name, or execution config changes.
 */
export function resolveSubmissionIdempotencyKey(
  input: BuildVerificationRunRequestInput,
  previous?: SubmissionKeyState | null,
): SubmissionKeyState {
  const fingerprint = computeSubmissionFingerprint(input);
  if (previous && previous.fingerprint === fingerprint) {
    return previous;
  }
  return {
    fingerprint,
    idempotencyKey: input.idempotencyKey ?? generateIdempotencyKey(),
  };
}

/**
 * Builds a backend-aligned VerificationRunRequest from workspace values,
 * keeping request construction separate from HTTP transport.
 */
export function buildVerificationRunRequest(
  input: BuildVerificationRunRequestInput,
): VerificationRunRequest {
  const request: VerificationRunRequest = {
    projectName: input.projectName.trim() || 'python_verification',
    sourceCode: input.sourceCode,
    language: 'python',
    submittedAt: input.submittedAt ?? new Date().toISOString(),
    idempotencyKey: input.idempotencyKey ?? generateIdempotencyKey(),
  };

  if (input.fileName !== undefined) {
    request.fileName = input.fileName;
  }
  if (input.functionNames !== undefined) {
    request.functionNames = input.functionNames;
  }
  if (input.executionConfig !== undefined) {
    request.executionConfig = input.executionConfig;
  }
  if (input.oracleSource !== undefined) {
    request.oracleSource = input.oracleSource;
  }

  return request;
}

function assertLiveApiEnabled(useMockApi?: boolean): void {
  const mockEnabled = useMockApi ?? env.useMockApi;
  if (mockEnabled) {
    throw new ApiClientError({
      code: 'bad_request',
      message:
        'Live verification API cannot be called while mock mode (VITE_USE_MOCK_API) is enabled.',
      status: null,
      isRetryable: false,
    });
  }
}

/**
 * Executes the synchronous end-to-end verification pipeline via POST /api/v1/verification/run.
 * Never silently converts failed/syntax_invalid/inconclusive reports into passed reports.
 */
export async function runVerification(
  request: VerificationRunRequest,
  signal?: AbortSignal,
  options: VerificationServiceOptions = {},
): Promise<VerificationPipelineReport> {
  assertLiveApiEnabled(options.useMockApi);
  const client = options.client ?? apiClient;
  const timeoutMs = options.timeoutMs ?? VERIFICATION_RUN_TIMEOUT_MS;

  return client.post<VerificationPipelineReport>(
    '/api/v1/verification/run',
    request,
    {
      signal,
      timeoutMs,
    },
  );
}

/**
 * Retrieves a persisted VerificationPipelineReport by run ID via GET /api/v1/verification/{runId}.
 */
export async function fetchVerificationReport(
  runId: string,
  signal?: AbortSignal,
  options: VerificationServiceOptions = {},
): Promise<VerificationPipelineReport> {
  assertLiveApiEnabled(options.useMockApi);
  const trimmedRunId = runId.trim();
  if (!trimmedRunId) {
    throw new ApiClientError({
      code: 'bad_request',
      message: 'A non-empty verification run ID is required.',
      status: null,
      isRetryable: false,
    });
  }

  const client = options.client ?? apiClient;
  const encodedRunId = encodeURIComponent(trimmedRunId);

  return client.get<VerificationPipelineReport>(
    `/api/v1/verification/${encodedRunId}`,
    {
      signal,
      timeoutMs: options.timeoutMs,
    },
  );
}

/**
 * Builds a typed VerificationRequest compatible with existing mock workflow state.
 */
export function prepareVerificationRequest(
  projectName: string,
  sourceCode: string,
): VerificationRequest {
  return {
    projectName: projectName.trim(),
    sourceCode,
    language: 'python',
    submittedAt: new Date().toISOString(),
  };
}

/**
 * Preserved Phase 5 workspace submission boundary for non-integrated callers.
 */
export function submitVerificationWorkspace(
  request: VerificationRequest,
): VerificationSubmissionPreview {
  if (env.useMockApi) {
    return {
      request,
      mode: 'mock_pending',
      message:
        'Workspace input validated and request prepared locally. Simulated verification execution will be enabled in Phase 6.',
    };
  }

  return {
    request,
    mode: 'api_pending',
    message: `Workspace input validated and request prepared for ${env.apiBaseUrl}. Backend API integration will be connected in Phase 9.`,
  };
}
