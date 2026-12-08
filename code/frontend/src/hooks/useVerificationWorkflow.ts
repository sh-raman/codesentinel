import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { env } from '../config/env.ts';
import { createInitialPipelineStages } from '../data/verificationStages.ts';
import { ApiClientError } from '../services/apiClient.ts';
import {
  calculateWorkflowProgress,
  startMockWorkflowSimulation,
  type MockSimulationOptions,
} from '../services/mockVerificationService.ts';
import {
  type SubmissionKeyState,
  buildVerificationRunRequest,
  fetchVerificationReport,
  resolveSubmissionIdempotencyKey,
  runVerification,
} from '../services/verificationService.ts';
import type {
  OverallVerificationOutcome,
  VerificationPipelineReport,
  VerificationRunRequest,
} from '../types/apiVerification.ts';
import type {
  PipelineStage,
  VerificationRequest,
  WorkflowLifecycleStatus,
} from '../types/verification.ts';

export interface LiveWorkflowCallbacks {
  onSubmitting: (
    stages: PipelineStage[],
    runRequest: VerificationRunRequest,
    idempotencyKey: string,
  ) => void;
  onReportReceived: (
    report: VerificationPipelineReport,
    stages: PipelineStage[],
    status: WorkflowLifecycleStatus,
    errorMessage: string | null,
  ) => void;
  onError: (
    status: 'request_failed' | 'timed_out' | 'cancelled',
    errorMessage: string,
    apiError: ApiClientError | null,
  ) => void;
}

export interface LiveWorkflowDependencies {
  runVerificationFn?: typeof runVerification;
  fetchVerificationReportFn?: typeof fetchVerificationReport;
  useMockApi?: boolean;
}

export function deriveLiveOutcomeState(report: VerificationPipelineReport): {
  lifecycleStatus: WorkflowLifecycleStatus;
  errorMessage: string | null;
} {
  const outcome: OverallVerificationOutcome = report.overallOutcome;
  switch (outcome) {
    case 'syntax_invalid':
      return {
        lifecycleStatus: 'completed',
        errorMessage:
          report.errorMessage ??
          'Python syntax validation failed. Review syntax diagnostics below.',
      };
    case 'failed':
      return {
        lifecycleStatus: 'completed',
        errorMessage:
          report.errorMessage ??
          'Verification failed. One or more pipeline stages could not complete.',
      };
    case 'inconclusive':
      return {
        lifecycleStatus: 'completed',
        errorMessage:
          report.errorMessage ??
          'Verification was inconclusive: no properties could be experimentally validated.',
      };
    case 'completed_with_findings':
    case 'partially_completed':
    case 'completed':
      return {
        lifecycleStatus: 'completed',
        errorMessage: report.errorMessage ?? null,
      };
  }
}

export function isWorkflowBusy(status: WorkflowLifecycleStatus): boolean {
  return status === 'preparing' || status === 'submitting' || status === 'running';
}

/**
 * Pure coordinator for a single live backend verification execution.
 * Exported for deterministic unit testing without DOM/React dependencies.
 */
export async function executeLiveVerification(
  request: VerificationRequest,
  previousKeyState: SubmissionKeyState | null,
  signal: AbortSignal,
  callbacks: LiveWorkflowCallbacks,
  deps: LiveWorkflowDependencies = {},
): Promise<SubmissionKeyState> {
  const runFn = deps.runVerificationFn ?? runVerification;
  const keyState = resolveSubmissionIdempotencyKey(
    {
      projectName: request.projectName,
      sourceCode: request.sourceCode,
    },
    previousKeyState,
  );

  const runRequest = buildVerificationRunRequest({
    projectName: request.projectName,
    sourceCode: request.sourceCode,
    submittedAt: request.submittedAt,
    idempotencyKey: keyState.idempotencyKey,
  });

  callbacks.onSubmitting(
    createInitialPipelineStages(),
    runRequest,
    keyState.idempotencyKey,
  );

  try {
    const report = await runFn(runRequest, signal, {
      useMockApi: deps.useMockApi ?? false,
    });
    const stages =
      report.stages.length > 0 ? report.stages : createInitialPipelineStages();
    const { lifecycleStatus, errorMessage } = deriveLiveOutcomeState(report);
    callbacks.onReportReceived(report, stages, lifecycleStatus, errorMessage);
  } catch (err) {
    if (err instanceof ApiClientError) {
      if (err.isTimeout) {
        callbacks.onError('timed_out', err.message, err);
      } else if (err.isCancelled) {
        callbacks.onError('cancelled', err.message, err);
      } else {
        callbacks.onError('request_failed', err.message, err);
      }
    } else {
      callbacks.onError(
        'request_failed',
        'An unexpected error occurred while communicating with the verification backend.',
        null,
      );
    }
  }

  return keyState;
}

/**
 * Manages the 7-stage verification workflow lifecycle in both mock mode
 * (VITE_USE_MOCK_API=true) and live FastAPI backend mode (VITE_USE_MOCK_API=false).
 */
export function useVerificationWorkflow(deps: LiveWorkflowDependencies = {}) {
  const isMockMode = deps.useMockApi ?? env.useMockApi;

  const [lifecycleStatus, setLifecycleStatus] =
    useState<WorkflowLifecycleStatus>('idle');
  const [stages, setStages] = useState<PipelineStage[]>(() =>
    createInitialPipelineStages(),
  );
  const [activeRequest, setActiveRequest] =
    useState<VerificationRequest | null>(null);
  const [activeRunRequest, setActiveRunRequest] =
    useState<VerificationRunRequest | null>(null);
  const [report, setReport] = useState<VerificationPipelineReport | null>(null);
  const [apiError, setApiError] = useState<ApiClientError | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [idempotencyKey, setIdempotencyKey] = useState<string | null>(null);

  const cancelMockRef = useRef<(() => void) | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);
  const keyStateRef = useRef<SubmissionKeyState | null>(null);
  const busyRef = useRef(false);

  const cleanupActiveExecution = useCallback(() => {
    if (cancelMockRef.current) {
      cancelMockRef.current();
      cancelMockRef.current = null;
    }
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    busyRef.current = false;
  }, []);

  useEffect(() => {
    return () => {
      cleanupActiveExecution();
    };
  }, [cleanupActiveExecution]);

  const runLive = useCallback(
    async (request: VerificationRequest) => {
      if (busyRef.current) return;
      busyRef.current = true;

      const controller = new AbortController();
      abortControllerRef.current = controller;

      setActiveRequest(request);
      setReport(null);
      setApiError(null);
      setErrorMessage(null);

      try {
        keyStateRef.current = await executeLiveVerification(
          request,
          keyStateRef.current,
          controller.signal,
          {
            onSubmitting: (initialStages, runReq, key) => {
              setStages(initialStages);
              setActiveRunRequest(runReq);
              setIdempotencyKey(key);
              setLifecycleStatus('submitting');
            },
            onReportReceived: (
              receivedReport,
              reportStages,
              nextStatus,
              nextError,
            ) => {
              setReport(receivedReport);
              setStages(reportStages);
              setLifecycleStatus(nextStatus);
              setErrorMessage(nextError);
            },
            onError: (status, message, err) => {
              setLifecycleStatus(status);
              setErrorMessage(message);
              setApiError(err);
            },
          },
          { ...deps, useMockApi: false },
        );
      } finally {
        if (abortControllerRef.current === controller) {
          abortControllerRef.current = null;
        }
        busyRef.current = false;
      }
    },
    [deps],
  );

  const startWorkflow = useCallback(
    (request: VerificationRequest, options?: MockSimulationOptions) => {
      if (busyRef.current || isWorkflowBusy(lifecycleStatus)) {
        return;
      }

      if (!isMockMode) {
        void runLive(request);
        return;
      }

      cleanupActiveExecution();
      busyRef.current = true;
      setActiveRequest(request);
      setActiveRunRequest(null);
      setReport(null);
      setApiError(null);
      setErrorMessage(null);
      setLifecycleStatus('preparing');

      cancelMockRef.current = startMockWorkflowSimulation(
        {
          onPreparing: (initialStages) => {
            setStages(initialStages);
            setLifecycleStatus('preparing');
          },
          onStagesUpdate: (updatedStages) => {
            setStages(updatedStages);
            setLifecycleStatus('running');
          },
          onComplete: (finalStages) => {
            setStages(finalStages);
            setLifecycleStatus('completed');
            cancelMockRef.current = null;
            busyRef.current = false;
          },
          onFail: (failedStages, message) => {
            setStages(failedStages);
            setErrorMessage(message);
            setLifecycleStatus('failed');
            cancelMockRef.current = null;
            busyRef.current = false;
          },
        },
        options,
      );
    },
    [cleanupActiveExecution, isMockMode, lifecycleStatus, runLive],
  );

  const retryWorkflow = useCallback(() => {
    if (!activeRequest) return;
    if (busyRef.current || isWorkflowBusy(lifecycleStatus)) {
      return;
    }

    if (!isMockMode) {
      void runLive(activeRequest);
      return;
    }

    startWorkflow(activeRequest);
  }, [activeRequest, isMockMode, lifecycleStatus, runLive, startWorkflow]);

  const retrieveReportByRunId = useCallback(
    async (runId: string) => {
      if (isMockMode || busyRef.current) return null;
      busyRef.current = true;
      const controller = new AbortController();
      abortControllerRef.current = controller;
      setLifecycleStatus('submitting');
      setErrorMessage(null);
      setApiError(null);

      try {
        const fetchFn = deps.fetchVerificationReportFn ?? fetchVerificationReport;
        const fetched = await fetchFn(runId, controller.signal, {
          useMockApi: false,
        });
        const reportStages =
          fetched.stages.length > 0
            ? fetched.stages
            : createInitialPipelineStages();
        const { lifecycleStatus: nextStatus, errorMessage: nextErr } =
          deriveLiveOutcomeState(fetched);
        setReport(fetched);
        setStages(reportStages);
        setLifecycleStatus(nextStatus);
        setErrorMessage(nextErr);
        return fetched;
      } catch (err) {
        if (err instanceof ApiClientError) {
          setLifecycleStatus(
            err.isTimeout
              ? 'timed_out'
              : err.isCancelled
                ? 'cancelled'
                : 'request_failed',
          );
          setErrorMessage(err.message);
          setApiError(err);
        } else {
          setLifecycleStatus('request_failed');
          setErrorMessage('Failed to retrieve verification report.');
        }
        return null;
      } finally {
        if (abortControllerRef.current === controller) {
          abortControllerRef.current = null;
        }
        busyRef.current = false;
      }
    },
    [deps.fetchVerificationReportFn, isMockMode],
  );

  const cancelWorkflow = useCallback(() => {
    if (!isMockMode && abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
      busyRef.current = false;
    }
  }, [isMockMode]);

  const resetWorkflow = useCallback(() => {
    cleanupActiveExecution();
    setLifecycleStatus('idle');
    setStages(createInitialPipelineStages());
    setActiveRequest(null);
    setActiveRunRequest(null);
    setReport(null);
    setApiError(null);
    setErrorMessage(null);
  }, [cleanupActiveExecution]);

  const progress = useMemo(
    () => calculateWorkflowProgress(stages),
    [stages],
  );

  const activeStage = useMemo(
    () => stages.find((stage) => stage.status === 'running') ?? null,
    [stages],
  );

  return {
    isMockMode,
    lifecycleStatus,
    stages,
    activeRequest,
    activeRunRequest,
    report,
    apiError,
    idempotencyKey,
    activeStage,
    progress,
    errorMessage,
    startWorkflow,
    retryWorkflow,
    cancelWorkflow,
    retrieveReportByRunId,
    resetWorkflow,
  };
}
