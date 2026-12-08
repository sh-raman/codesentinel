import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  RotateCcw,
  X,
  XCircle,
} from 'lucide-react';
import { isWorkflowBusy } from '../../hooks/useVerificationWorkflow';
import type {
  OverallVerificationOutcome,
  VerificationPipelineReport,
} from '../../types/apiVerification';
import type {
  PipelineStage,
  VerificationRequest,
  WorkflowLifecycleStatus,
} from '../../types/verification';
import { Badge, Button, Card } from '../common';
import { VerificationStageRow } from './VerificationStageRow';

interface VerificationProgressProps {
  lifecycleStatus: WorkflowLifecycleStatus;
  stages: readonly PipelineStage[];
  activeRequest: VerificationRequest | null;
  activeStage: PipelineStage | null;
  progress: number;
  errorMessage: string | null;
  isMockMode?: boolean;
  report?: VerificationPipelineReport | null;
  onRetry: () => void;
  onCancel?: () => void;
  onReset: () => void;
}

function getLiveOutcomeTitle(outcome: OverallVerificationOutcome): string {
  switch (outcome) {
    case 'completed':
      return 'Verification Completed';
    case 'completed_with_findings':
      return 'Verification Completed with Findings';
    case 'partially_completed':
      return 'Verification Partially Completed';
    case 'syntax_invalid':
      return 'Python Syntax Validation Failed';
    case 'inconclusive':
      return 'Verification Inconclusive';
    case 'failed':
      return 'Verification Failed';
  }
}

/**
 * Displays the 7-stage verification pipeline in either mock simulation mode
 * or live synchronous backend mode (indeterminate pending state until the
 * backend returns VerificationPipelineReport).
 */
export function VerificationProgress({
  lifecycleStatus,
  stages,
  activeRequest,
  activeStage,
  progress,
  errorMessage,
  isMockMode = true,
  report = null,
  onRetry,
  onCancel,
  onReset,
}: VerificationProgressProps) {
  const isActive = isWorkflowBusy(lifecycleStatus);
  const isLivePending = !isMockMode && isActive;

  return (
    <Card
      title="Verification Pipeline Progress"
      subtitle={
        activeRequest
          ? `Target: ${activeRequest.projectName} · Language: Python`
          : isMockMode
            ? 'Simulated seven-stage workflow'
            : 'CodeSentinel AI verification pipeline'
      }
      action={
        isMockMode ? (
          <Badge variant="demo">MOCK SIMULATION</Badge>
        ) : (
          <Badge variant="info">LIVE BACKEND</Badge>
        )
      }
    >
      <div className="space-y-6">
        {/* Progress Header & Bar */}
        <div className="space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="font-medium text-text-secondary">
              {isMockMode ? (
                <>
                  {lifecycleStatus === 'preparing' &&
                    'Preparing mock workflow simulation...'}
                  {lifecycleStatus === 'running' &&
                    activeStage &&
                    `Active stage: ${activeStage.label}`}
                  {lifecycleStatus === 'completed' &&
                    'All seven simulated stages completed.'}
                  {lifecycleStatus === 'failed' && 'Simulated workflow stopped.'}
                </>
              ) : (
                <>
                  {isLivePending &&
                    'Running verification on backend (syntax, AST, LLM properties, validation, and isolated testing)...'}
                  {!isLivePending &&
                    report &&
                    `${getLiveOutcomeTitle(report.overallOutcome)} · Run ID: ${report.runId}`}
                  {!isLivePending &&
                    !report &&
                    lifecycleStatus === 'timed_out' &&
                    'Timed out waiting for backend response.'}
                  {!isLivePending &&
                    !report &&
                    lifecycleStatus === 'cancelled' &&
                    'Verification request cancelled in browser.'}
                  {!isLivePending &&
                    !report &&
                    lifecycleStatus === 'request_failed' &&
                    'Verification request failed.'}
                </>
              )}
            </span>
            <span className="font-mono font-semibold text-text-primary">
              {isLivePending ? 'Pending' : `${progress}%`}
            </span>
          </div>

          <div
            role="progressbar"
            aria-valuenow={isLivePending ? undefined : progress}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-label={
              isMockMode
                ? 'Mock verification workflow progress'
                : 'Live verification workflow progress'
            }
            className="h-2.5 w-full overflow-hidden rounded-full bg-bg-elevated"
          >
            {isLivePending ? (
              <div className="h-full w-1/3 animate-pulse rounded-full bg-accent-forest" />
            ) : (
              <div
                className={`h-full rounded-full transition-all duration-300 ${
                  lifecycleStatus === 'failed' ||
                  lifecycleStatus === 'request_failed' ||
                  lifecycleStatus === 'timed_out' ||
                  report?.overallOutcome === 'syntax_invalid' ||
                  report?.overallOutcome === 'failed' ||
                  report?.overallOutcome === 'inconclusive'
                    ? 'bg-status-danger'
                    : 'bg-accent-forest'
                }`}
                style={{ width: `${progress}%` }}
              />
            )}
          </div>
        </div>

        {/* Seven Stages Timeline */}
        <ol className="space-y-0" aria-label="Verification stages">
          {stages.map((stage, index) => (
            <VerificationStageRow
              key={stage.id}
              order={index + 1}
              stage={stage}
              isLast={index === stages.length - 1}
            />
          ))}
        </ol>

        {/* Mock Completion / Failure Banners */}
        {isMockMode && lifecycleStatus === 'completed' && (
          <div
            role="status"
            className="rounded-2xl border border-status-success/30 bg-status-success/10 p-4 text-xs"
          >
            <div className="flex items-center gap-2 font-semibold text-status-success">
              <CheckCircle2 className="h-4 w-4 shrink-0" />
              <span>Demo Workflow Completed</span>
            </div>
            <p className="mt-1.5 leading-relaxed text-text-secondary">
              The frontend simulation completed all seven workflow stages. No
              actual AST analysis, property generation, property validation, or
              property-based testing was executed.
            </p>
          </div>
        )}

        {isMockMode && lifecycleStatus === 'failed' && (
          <div
            role="alert"
            className="rounded-2xl border border-status-danger/30 bg-status-danger/10 p-4 text-xs"
          >
            <div className="flex items-center gap-2 font-semibold text-status-danger">
              <AlertTriangle className="h-4 w-4 shrink-0" />
              <span>Simulated Workflow Failed</span>
            </div>
            <p className="mt-1.5 leading-relaxed text-text-secondary">
              {errorMessage ??
                'The simulated workflow encountered a controlled failure state.'}
            </p>
          </div>
        )}

        {/* Live Mode Outcome / Error Banners */}
        {!isMockMode && report && (
          <div
            role={
              report.overallOutcome === 'syntax_invalid' ||
              report.overallOutcome === 'failed' ||
              report.overallOutcome === 'inconclusive'
                ? 'alert'
                : 'status'
            }
            className={`rounded-2xl border p-4 text-xs ${
              report.overallOutcome === 'completed'
                ? 'border-status-success/30 bg-status-success/10'
                : report.overallOutcome === 'completed_with_findings' ||
                    report.overallOutcome === 'partially_completed'
                  ? 'border-accent-sage/50 bg-accent-sage-soft/45'
                  : 'border-status-danger/30 bg-status-danger/10'
            }`}
          >
            <div
              className={`flex items-center gap-2 font-semibold ${
                report.overallOutcome === 'completed'
                  ? 'text-status-success'
                  : report.overallOutcome === 'completed_with_findings' ||
                      report.overallOutcome === 'partially_completed'
                    ? 'text-text-primary'
                    : 'text-status-danger'
              }`}
            >
              {report.overallOutcome === 'completed' ? (
                <CheckCircle2 className="h-4 w-4 shrink-0" />
              ) : (
                <AlertTriangle className="h-4 w-4 shrink-0" />
              )}
              <span>{getLiveOutcomeTitle(report.overallOutcome)}</span>
            </div>
            <p className="mt-1 font-mono text-[11px] text-text-muted">
              Request lifecycle: {lifecycleStatus} · Verification outcome:{' '}
              {report.overallOutcome}
            </p>
            {errorMessage && (
              <p className="mt-1.5 leading-relaxed text-text-secondary">
                {errorMessage}
              </p>
            )}
            <p className="mt-1.5 leading-relaxed text-text-secondary">
              Properties generated: {report.summary.totalPropertiesGenerated} ·
              Structurally valid: {report.summary.structurallyValidCount} ·
              Experimentally validated:{' '}
              {report.summary.experimentallyValidatedCount} · Defects:{' '}
              {report.summary.defectsFound} · Counterexamples:{' '}
              {report.summary.counterexamplesFound}
            </p>
            <p className="mt-1.5 text-[11px] leading-relaxed text-text-muted">
              {report.summary.scientificDisclaimer}
            </p>
          </div>
        )}

        {!isMockMode && !report && lifecycleStatus === 'timed_out' && (
          <div
            role="alert"
            className="rounded-2xl border border-status-danger/30 bg-status-danger/10 p-4 text-xs"
          >
            <div className="flex items-center gap-2 font-semibold text-status-danger">
              <Clock className="h-4 w-4 shrink-0" />
              <span>Request Timed Out</span>
            </div>
            <p className="mt-1.5 leading-relaxed text-text-secondary">
              {errorMessage ??
                'The browser stopped waiting for a response. Backend verification may still be running; retrying will reuse the same idempotency key.'}
            </p>
          </div>
        )}

        {!isMockMode && !report && lifecycleStatus === 'cancelled' && (
          <div
            role="status"
            className="rounded-2xl border border-border-subtle bg-bg-elevated p-4 text-xs"
          >
            <div className="flex items-center gap-2 font-semibold text-text-primary">
              <XCircle className="h-4 w-4 shrink-0" />
              <span>Request Cancelled</span>
            </div>
            <p className="mt-1.5 leading-relaxed text-text-secondary">
              {errorMessage ??
                'The verification request was cancelled in the browser.'}
            </p>
          </div>
        )}

        {!isMockMode && !report && lifecycleStatus === 'request_failed' && (
          <div
            role="alert"
            className="rounded-2xl border border-status-danger/30 bg-status-danger/10 p-4 text-xs"
          >
            <div className="flex items-center gap-2 font-semibold text-status-danger">
              <AlertTriangle className="h-4 w-4 shrink-0" />
              <span>Verification Request Failed</span>
            </div>
            <p className="mt-1.5 leading-relaxed text-text-secondary">
              {errorMessage ??
                'Unable to complete the verification request against the backend.'}
            </p>
          </div>
        )}

        {/* Controls */}
        <div className="flex flex-wrap items-center justify-end gap-2.5 border-t border-border-subtle pt-4">
          {isLivePending && onCancel && (
            <Button variant="ghost" size="sm" onClick={onCancel}>
              <XCircle className="h-3.5 w-3.5" />
              <span>Cancel Request</span>
            </Button>
          )}
          <Button variant="ghost" size="sm" onClick={onReset}>
            <X className="h-3.5 w-3.5" />
            <span>Reset / Return to Workspace</span>
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={onRetry}
            disabled={isActive}
          >
            <RotateCcw className="h-3.5 w-3.5" />
            <span>
              {isMockMode ? 'Retry Simulation' : 'Retry Verification'}
            </span>
          </Button>
        </div>
      </div>
    </Card>
  );
}
