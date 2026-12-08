import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import { env } from '../src/config/env.ts';
import {
  deriveLiveOutcomeState,
  executeLiveVerification,
  isWorkflowBusy,
} from '../src/hooks/useVerificationWorkflow.ts';
import { ApiClientError } from '../src/services/apiClient.ts';
import { startMockWorkflowSimulation } from '../src/services/mockVerificationService.ts';
import type {
  VerificationPipelineReport,
  VerificationRunRequest,
} from '../src/types/apiVerification.ts';
import type {
  PipelineStage,
  VerificationRequest,
  WorkflowLifecycleStatus,
} from '../src/types/verification.ts';

function makeWorkspaceRequest(
  overrides: Partial<VerificationRequest> = {},
): VerificationRequest {
  return {
    projectName: 'add_project',
    sourceCode: 'def add(a: int, b: int) -> int:\n    return a + b\n',
    language: 'python',
    submittedAt: '2026-12-07T12:00:00.000Z',
    ...overrides,
  };
}

function makeBackendStages(
  overrides: Partial<Record<PipelineStage['id'], PipelineStage['status']>> = {},
): PipelineStage[] {
  const ids: PipelineStage['id'][] = [
    'submission',
    'syntax_validation',
    'ast_analysis',
    'property_generation',
    'property_validation',
    'property_testing',
    'report_generation',
  ];
  return ids.map((id) => ({
    id,
    label: id,
    status: overrides[id] ?? 'completed',
    message: `Stage ${id}`,
  }));
}

function makeReport(
  overrides: Partial<VerificationPipelineReport> = {},
): VerificationPipelineReport {
  return {
    runId: 'run-live-1',
    projectName: 'add_project',
    language: 'python',
    sourceHash: 'hash-1',
    createdAt: '2026-12-07T12:00:00+00:00',
    completedAt: '2026-12-07T12:00:02+00:00',
    status: 'passed',
    overallOutcome: 'completed',
    currentStage: 'report_generation',
    isMock: false,
    stages: makeBackendStages(),
    syntaxValidation: {
      isValid: true,
      language: 'python',
      errorCount: 0,
      errors: [],
      warnings: [],
      validationDurationMs: 1.0,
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
      sourceHash: 'hash-1',
      idempotencyKey: 'cs-1',
    },
    ...overrides,
  };
}

describe('Phase 8.3 verification workflow integration', () => {
  it('1. preserves mock mode default and mock simulation behavior', () => {
    assert.equal(env.useMockApi, true);
    let initialCount = 0;
    const cancel = startMockWorkflowSimulation({
      onPreparing: (stages) => {
        initialCount = stages.length;
      },
      onStagesUpdate: () => {},
      onComplete: () => {},
      onFail: () => {},
    });
    cancel();
    assert.equal(initialCount, 7);
  });

  it('2, 3, 4 & 13. live mode calls runVerification without mock timers and stores report + actual backend stages', async () => {
    let calledWith: VerificationRunRequest | null = null;
    let submittingStages: PipelineStage[] = [];
    let receivedReport: VerificationPipelineReport | null = null;
    let receivedStages: PipelineStage[] = [];
    let finalStatus: WorkflowLifecycleStatus = 'idle';

    const backendStages = makeBackendStages({
      property_testing: 'completed',
      report_generation: 'completed',
    });
    const report = makeReport({ stages: backendStages });

    await executeLiveVerification(
      makeWorkspaceRequest(),
      null,
      new AbortController().signal,
      {
        onSubmitting: (stages, runReq) => {
          submittingStages = stages;
          calledWith = runReq;
        },
        onReportReceived: (r, stages, status) => {
          receivedReport = r;
          receivedStages = stages;
          finalStatus = status;
        },
        onError: () => {
          assert.fail('Should not error');
        },
      },
      {
        useMockApi: false,
        runVerificationFn: async () => report,
      },
    );

    assert.ok(calledWith !== null);
    // While submitting, no fake mock stage is marked 'running'
    assert.equal(
      submittingStages.every((s) => s.status === 'pending'),
      true,
    );
    assert.equal(receivedReport, report);
    assert.deepEqual(receivedStages, backendStages);
    assert.equal(finalStatus, 'completed');
  });

  it('5 & 6. separates completed request lifecycle from backend verification outcomes (syntax_invalid, failed, inconclusive, etc.)', () => {
    const syntaxInvalid = deriveLiveOutcomeState(
      makeReport({
        status: 'failed',
        overallOutcome: 'syntax_invalid',
        errorMessage: 'SyntaxError on line 1',
      }),
    );
    assert.equal(syntaxInvalid.lifecycleStatus, 'completed');
    assert.equal(syntaxInvalid.errorMessage, 'SyntaxError on line 1');

    const failed = deriveLiveOutcomeState(
      makeReport({ status: 'failed', overallOutcome: 'failed' }),
    );
    assert.equal(failed.lifecycleStatus, 'completed');

    const inconclusive = deriveLiveOutcomeState(
      makeReport({ status: 'error', overallOutcome: 'inconclusive' }),
    );
    assert.equal(inconclusive.lifecycleStatus, 'completed');

    const partial = deriveLiveOutcomeState(
      makeReport({ status: 'passed', overallOutcome: 'partially_completed' }),
    );
    assert.equal(partial.lifecycleStatus, 'completed');

    const withFindings = deriveLiveOutcomeState(
      makeReport({ status: 'failed', overallOutcome: 'completed_with_findings' }),
    );
    assert.equal(withFindings.lifecycleStatus, 'completed');

    const passed = deriveLiveOutcomeState(
      makeReport({ status: 'passed', overallOutcome: 'completed' }),
    );
    assert.equal(passed.lifecycleStatus, 'completed');
  });

  it('7. identifies active states to prevent duplicate submissions', () => {
    assert.equal(isWorkflowBusy('idle'), false);
    assert.equal(isWorkflowBusy('preparing'), true);
    assert.equal(isWorkflowBusy('submitting'), true);
    assert.equal(isWorkflowBusy('running'), true);
    assert.equal(isWorkflowBusy('completed'), false);
    assert.equal(isWorkflowBusy('failed'), false);
    assert.equal(isWorkflowBusy('request_failed'), false);
    assert.equal(isWorkflowBusy('timed_out'), false);
    assert.equal(isWorkflowBusy('cancelled'), false);
  });

  it('8, 9 & 10. preserves idempotency key on timeout/retry and rotates key when source changes', async () => {
    const sentKeys: string[] = [];
    const req1 = makeWorkspaceRequest();

    // First attempt times out
    let timeoutStatus: WorkflowLifecycleStatus = 'idle';
    const keyState1 = await executeLiveVerification(
      req1,
      null,
      new AbortController().signal,
      {
        onSubmitting: (_s, runReq) => {
          sentKeys.push(runReq.idempotencyKey ?? '');
        },
        onReportReceived: () => assert.fail('Expected timeout'),
        onError: (status) => {
          timeoutStatus = status;
        },
      },
      {
        useMockApi: false,
        runVerificationFn: async () => {
          throw new ApiClientError({
            code: 'timeout',
            message: 'Client timed out.',
            status: null,
            isTimeout: true,
          });
        },
      },
    );
    assert.equal(timeoutStatus, 'timed_out');

    // Retry of the same logical submission reuses the exact same key
    const keyState2 = await executeLiveVerification(
      req1,
      keyState1,
      new AbortController().signal,
      {
        onSubmitting: (_s, runReq) => {
          sentKeys.push(runReq.idempotencyKey ?? '');
        },
        onReportReceived: () => {},
        onError: () => assert.fail('Expected retry success'),
      },
      {
        useMockApi: false,
        runVerificationFn: async () => makeReport(),
      },
    );
    assert.equal(sentKeys[0], sentKeys[1]);

    // Changed source creates a new key
    const reqChanged = makeWorkspaceRequest({
      sourceCode: 'def add(a: int, b: int) -> int:\n    return a - b\n',
    });
    await executeLiveVerification(
      reqChanged,
      keyState2,
      new AbortController().signal,
      {
        onSubmitting: (_s, runReq) => {
          sentKeys.push(runReq.idempotencyKey ?? '');
        },
        onReportReceived: () => {},
        onError: () => assert.fail('Expected success'),
      },
      {
        useMockApi: false,
        runVerificationFn: async () => makeReport(),
      },
    );
    assert.notEqual(sentKeys[2], sentKeys[1]);
  });

  it('11 & 12. distinguishes explicit cancellation from timeout and restores usable non-busy state on errors', async () => {
    let cancelStatus: WorkflowLifecycleStatus = 'idle';
    await executeLiveVerification(
      makeWorkspaceRequest(),
      null,
      new AbortController().signal,
      {
        onSubmitting: () => {},
        onReportReceived: () => assert.fail('Expected cancel'),
        onError: (status) => {
          cancelStatus = status;
        },
      },
      {
        useMockApi: false,
        runVerificationFn: async () => {
          throw new ApiClientError({
            code: 'cancelled',
            message: 'Request cancelled.',
            status: null,
            isCancelled: true,
          });
        },
      },
    );
    assert.equal(cancelStatus, 'cancelled');
    assert.equal(isWorkflowBusy(cancelStatus), false);

    let failedStatus: WorkflowLifecycleStatus = 'idle';
    let failedMsg = '';
    await executeLiveVerification(
      makeWorkspaceRequest(),
      null,
      new AbortController().signal,
      {
        onSubmitting: () => {},
        onReportReceived: () => assert.fail('Expected 500 failure'),
        onError: (status, msg) => {
          failedStatus = status;
          failedMsg = msg;
        },
      },
      {
        useMockApi: false,
        runVerificationFn: async () => {
          throw new ApiClientError({
            code: 'server_error',
            message: 'Internal error.',
            status: 500,
          });
        },
      },
    );
    assert.equal(failedStatus, 'request_failed');
    assert.equal(failedMsg, 'Internal error.');
    assert.equal(isWorkflowBusy(failedStatus), false);
  });
});
