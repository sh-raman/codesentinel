import {
  AlertTriangle,
  ChevronDown,
  ChevronRight,
  Cpu,
  FileCode2,
  FlaskConical,
  HelpCircle,
  Info,
  ShieldAlert,
  ShieldCheck,
  Terminal,
} from 'lucide-react';
import { useState, type ReactNode } from 'react';
import type { VerificationPipelineReport } from '../../types/apiVerification';
import { Badge, Card, EmptyState } from '../common';
import {
  extractValidatorFindings,
  extractValidatorSummaries,
  formatJsonEvidence,
  getCounterexamplesForDefect,
  getOutcomePresentation,
  getProvenanceEntries,
  isUnsupportedOrInconclusiveExecution,
} from './reportViewModel';

interface VerificationReportPanelProps {
  report: VerificationPipelineReport;
}

function CollapsibleSection({
  title,
  subtitle,
  badge,
  icon,
  defaultOpen = false,
  children,
}: {
  title: string;
  subtitle?: string;
  badge?: ReactNode;
  icon?: ReactNode;
  defaultOpen?: boolean;
  children: ReactNode;
}) {
  const [isOpen, setIsOpen] = useState(defaultOpen);

  return (
    <Card className="p-0 overflow-hidden">
      <button
        type="button"
        onClick={() => setIsOpen((prev) => !prev)}
        aria-expanded={isOpen}
        className="flex w-full items-center justify-between gap-4 px-6 py-4 text-left transition-colors hover:bg-bg-elevated/45 focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-accent-forest"
      >
        <div className="flex min-w-0 items-start gap-3">
          {icon && (
            <span className="mt-0.5 shrink-0 text-accent-forest">{icon}</span>
          )}
          <div className="min-w-0">
            <h3 className="text-sm font-semibold tracking-tight text-text-primary">
              {title}
            </h3>
            {subtitle && (
              <p className="mt-0.5 text-xs text-text-secondary">{subtitle}</p>
            )}
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-2.5">
          {badge}
          {isOpen ? (
            <ChevronDown className="h-4 w-4 text-text-muted" />
          ) : (
            <ChevronRight className="h-4 w-4 text-text-muted" />
          )}
        </div>
      </button>

      {isOpen && (
        <div className="border-t border-border-subtle px-6 py-5">{children}</div>
      )}
    </Card>
  );
}

/**
 * Renders the complete, structured VerificationPipelineReport returned by
 * POST /api/v1/verification/run or GET /api/v1/verification/{run_id}
 * without discarding backend evidence or exaggerating verification claims.
 */
export function VerificationReportPanel({
  report,
}: VerificationReportPanelProps) {
  const outcome = getOutcomePresentation(report.overallOutcome);
  const provenanceEntries = getProvenanceEntries(report);
  const unsupportedExecutions = report.executions.filter(
    isUnsupportedOrInconclusiveExecution,
  );
  const hasUnsupportedOrInconclusive =
    report.unsupportedOrInconclusive.length > 0 ||
    report.summary.executionsUnsupportedOrError > 0 ||
    unsupportedExecutions.length > 0;

  return (
    <div className="space-y-4" aria-label="Detailed verification report">
      {/* A. Overall Verification Result */}
      <Card
        title="A. Overall Verification Result"
        subtitle={`Project: ${report.projectName} · Run ID: ${report.runId}`}
        action={<Badge variant={outcome.variant}>{outcome.label}</Badge>}
      >
        <div className="space-y-4">
          <p className="text-xs leading-relaxed text-text-secondary">
            {outcome.description}
          </p>

          <dl className="grid grid-cols-1 gap-3 rounded-xl border border-border-subtle bg-bg-elevated/45 p-4 text-xs sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <dt className="text-text-muted">Backend Run Status</dt>
              <dd className="mt-0.5 font-mono font-medium text-text-primary">
                {report.status}
              </dd>
            </div>
            <div>
              <dt className="text-text-muted">Created At</dt>
              <dd className="mt-0.5 font-mono text-text-primary break-all">
                {report.createdAt}
              </dd>
            </div>
            <div>
              <dt className="text-text-muted">Completed At</dt>
              <dd className="mt-0.5 font-mono text-text-primary break-all">
                {report.completedAt ?? 'Not completed'}
              </dd>
            </div>
            <div>
              <dt className="text-text-muted">Source Hash</dt>
              <dd className="mt-0.5 font-mono text-text-primary break-all">
                {report.sourceHash}
              </dd>
            </div>
          </dl>

          {/* Summary Counts */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
            <div className="rounded-xl border border-border-subtle bg-bg-base p-3">
              <p className="text-[11px] text-text-muted">Properties Generated</p>
              <p className="mt-1 font-mono text-lg font-semibold text-text-primary">
                {report.summary.totalPropertiesGenerated}
              </p>
            </div>
            <div className="rounded-xl border border-border-subtle bg-bg-base p-3">
              <p className="text-[11px] text-text-muted">Structurally Valid</p>
              <p className="mt-1 font-mono text-lg font-semibold text-text-primary">
                {report.summary.structurallyValidCount}
              </p>
            </div>
            <div className="rounded-xl border border-border-subtle bg-bg-base p-3">
              <p className="text-[11px] text-text-muted">
                Experimentally Validated
              </p>
              <p className="mt-1 font-mono text-lg font-semibold text-text-primary">
                {report.summary.experimentallyValidatedCount}
              </p>
            </div>
            <div className="rounded-xl border border-border-subtle bg-bg-base p-3">
              <p className="text-[11px] text-text-muted">Defects Found</p>
              <p className="mt-1 font-mono text-lg font-semibold text-text-primary">
                {report.summary.defectsFound}
              </p>
            </div>
            <div className="rounded-xl border border-border-subtle bg-bg-base p-3">
              <p className="text-[11px] text-text-muted">Counterexamples</p>
              <p className="mt-1 font-mono text-lg font-semibold text-text-primary">
                {report.summary.counterexamplesFound}
              </p>
            </div>
          </div>

          <div
            role="note"
            className="flex items-start gap-2.5 rounded-xl border border-accent-sage/40 bg-accent-sage-soft/35 p-3.5 text-xs text-text-secondary"
          >
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-accent-forest" />
            <p className="leading-relaxed">
              {report.summary.scientificDisclaimer}
            </p>
          </div>
        </div>
      </Card>

      {/* I. Unsupported & Inconclusive Results (prominent when present) */}
      {hasUnsupportedOrInconclusive && (
        <Card
          title="I. Unsupported and Inconclusive Results"
          subtitle="Unsupported or inconclusive items are never counted as passed verification"
          action={<Badge variant="warning">Attention Required</Badge>}
        >
          <div className="space-y-3 text-xs">
            {report.summary.executionsUnsupportedOrError > 0 && (
              <p className="font-medium text-text-primary">
                Executions unsupported or errored:{' '}
                <span className="font-mono">
                  {report.summary.executionsUnsupportedOrError}
                </span>
              </p>
            )}
            {report.unsupportedOrInconclusive.length > 0 && (
              <ul className="space-y-2">
                {report.unsupportedOrInconclusive.map((note, idx) => (
                  <li
                    key={`unsupported-${idx}`}
                    className="flex items-start gap-2 rounded-xl border border-status-warning/25 bg-status-warning/5 p-3 text-text-secondary"
                  >
                    <HelpCircle className="mt-0.5 h-4 w-4 shrink-0 text-status-warning" />
                    <span>{note}</span>
                  </li>
                ))}
              </ul>
            )}
            {unsupportedExecutions.map((ex) => (
              <div
                key={`unsupported-exec-${ex.executionId}`}
                className="rounded-xl border border-border-subtle bg-bg-base p-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono font-medium text-text-primary">
                    Execution {ex.executionId}
                  </span>
                  <Badge variant="warning">{ex.detailedStatus}</Badge>
                </div>
                {ex.failureSummary && (
                  <p className="mt-1.5 text-text-secondary">
                    {ex.failureSummary}
                  </p>
                )}
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* B. Syntax Validation */}
      <CollapsibleSection
        title="B. Syntax Validation"
        subtitle={
          report.syntaxValidation
            ? `${report.syntaxValidation.errorCount} syntax error(s) · ${report.syntaxValidation.validationDurationMs.toFixed(2)} ms`
            : 'Syntax validation metadata unavailable'
        }
        badge={
          report.syntaxValidation ? (
            <Badge
              variant={report.syntaxValidation.isValid ? 'success' : 'danger'}
            >
              {report.syntaxValidation.isValid ? 'Valid Syntax' : 'Invalid'}
            </Badge>
          ) : (
            <Badge variant="neutral">Not Reported</Badge>
          )
        }
        icon={<FileCode2 className="h-4 w-4" />}
        defaultOpen={report.syntaxValidation?.isValid === false}
      >
        {!report.syntaxValidation ? (
          <EmptyState
            title="No Syntax Validation Data"
            description="The backend report did not include syntax validation details."
          />
        ) : report.syntaxValidation.isValid ? (
          <div className="space-y-2 text-xs text-text-secondary">
            <p>
              Static <code className="font-mono">ast.parse()</code> succeeded
              without executing submitted code.
            </p>
            {report.syntaxValidation.warnings.length > 0 && (
              <ul className="list-disc space-y-1 pl-5">
                {report.syntaxValidation.warnings.map((w, i) => (
                  <li key={`syn-warn-${i}`}>{w}</li>
                ))}
              </ul>
            )}
          </div>
        ) : (
          <div className="space-y-3 text-xs">
            {!report.ast && (
              <p className="rounded-xl border border-status-danger/25 bg-status-danger/10 p-3 text-text-secondary">
                AST analysis, property generation, property validation, and
                property-based testing were skipped because Python syntax
                validation failed.
              </p>
            )}
            {report.syntaxValidation.errors.map((err, idx) => (
              <div
                key={`syn-err-${idx}`}
                className="rounded-xl border border-status-danger/25 bg-bg-base p-3.5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono font-semibold text-status-danger">
                    {err.errorType}
                  </span>
                  <span className="font-mono text-text-muted">
                    Line {err.lineno ?? '?'} · Col {err.colOffset ?? '?'}
                  </span>
                </div>
                <p className="mt-1.5 text-text-primary">{err.message}</p>
                {err.text && (
                  <pre className="mt-2 overflow-x-auto rounded-lg bg-forest-deep p-2.5 text-[11px] text-text-on-dark">
                    {err.text}
                  </pre>
                )}
              </div>
            ))}
          </div>
        )}
      </CollapsibleSection>

      {/* C. AST Analysis */}
      <CollapsibleSection
        title="C. AST Analysis"
        subtitle={
          report.ast
            ? `Primary function: ${report.ast.functionName}`
            : 'AST summary unavailable'
        }
        badge={
          <Badge variant={report.ast ? 'info' : 'neutral'}>
            {report.ast ? 'Extracted' : 'Skipped / None'}
          </Badge>
        }
        icon={<Cpu className="h-4 w-4" />}
        defaultOpen={Boolean(report.ast)}
      >
        {!report.ast ? (
          <EmptyState
            title="AST Analysis Not Available"
            description="No AST summary was produced (for example, when Python syntax validation fails)."
          />
        ) : (
          <div className="space-y-4 text-xs">
            <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-xl border border-border-subtle bg-bg-base p-3">
                <dt className="text-text-muted">Primary Function</dt>
                <dd className="mt-1 font-mono font-semibold text-text-primary">
                  {report.ast.functionName}
                </dd>
              </div>
              <div className="rounded-xl border border-border-subtle bg-bg-base p-3">
                <dt className="text-text-muted">Return Statements</dt>
                <dd className="mt-1 font-mono font-semibold text-text-primary">
                  {report.ast.returnStatements}
                </dd>
              </div>
              <div className="rounded-xl border border-border-subtle bg-bg-base p-3">
                <dt className="text-text-muted">Conditionals</dt>
                <dd className="mt-1 font-mono font-semibold text-text-primary">
                  {report.ast.conditionals}
                </dd>
              </div>
              <div className="rounded-xl border border-border-subtle bg-bg-base p-3">
                <dt className="text-text-muted">Loops</dt>
                <dd className="mt-1 font-mono font-semibold text-text-primary">
                  {report.ast.loops}
                </dd>
              </div>
            </dl>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="rounded-xl border border-border-subtle bg-bg-base p-3">
                <p className="font-medium text-text-primary">Parameters</p>
                {report.ast.arguments.length === 0 ? (
                  <p className="mt-1 text-text-muted">No parameters</p>
                ) : (
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {report.ast.arguments.map((arg) => (
                      <code
                        key={arg}
                        className="rounded-md bg-bg-elevated px-2 py-0.5 font-mono text-[11px] text-text-primary"
                      >
                        {arg}
                      </code>
                    ))}
                  </div>
                )}
              </div>

              <div className="rounded-xl border border-border-subtle bg-bg-base p-3">
                <p className="font-medium text-text-primary">Imports</p>
                {report.ast.imports.length === 0 ? (
                  <p className="mt-1 text-text-muted">No imports detected</p>
                ) : (
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {report.ast.imports.map((imp) => (
                      <code
                        key={imp}
                        className="rounded-md bg-bg-elevated px-2 py-0.5 font-mono text-[11px] text-text-primary"
                      >
                        {imp}
                      </code>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        )}
      </CollapsibleSection>

      {/* D. Generated Semantic Properties */}
      <CollapsibleSection
        title="D. Generated Semantic Properties"
        subtitle="LLM-generated properties are candidate specifications, not guaranteed truths"
        badge={
          <Badge variant="neutral">{report.properties.length} property(s)</Badge>
        }
        icon={<FlaskConical className="h-4 w-4" />}
        defaultOpen={report.properties.length > 0}
      >
        {report.properties.length === 0 ? (
          <EmptyState
            title="No Semantic Properties Generated"
            description="No candidate semantic properties were generated for this verification run."
          />
        ) : (
          <div className="space-y-3">
            {report.properties.map((prop) => (
              <div
                key={prop.id}
                className="rounded-xl border border-border-subtle bg-bg-base p-4 text-xs"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <span className="font-mono font-semibold text-text-primary">
                      {prop.functionName}
                    </span>
                    <span className="mx-1.5 text-text-muted">·</span>
                    <span className="font-mono text-[11px] text-text-muted">
                      {prop.id}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge variant="info">{prop.category}</Badge>
                    <Badge variant="neutral">{prop.status}</Badge>
                  </div>
                </div>

                <p className="mt-2 font-medium text-text-primary">
                  {prop.description}
                </p>
                <p className="mt-1 text-text-secondary">
                  Expected: {prop.expectedBehavior}
                </p>

                {prop.formalRepresentation && (
                  <pre className="mt-2.5 overflow-x-auto rounded-lg bg-forest-deep p-2.5 text-[11px] text-text-on-dark">
                    {prop.formalRepresentation}
                  </pre>
                )}

                {prop.preconditions.length > 0 && (
                  <div className="mt-2.5">
                    <p className="font-medium text-text-secondary">
                      Preconditions:
                    </p>
                    <ul className="mt-1 list-disc space-y-0.5 pl-5 text-text-secondary">
                      {prop.preconditions.map((pre, i) => (
                        <li key={`${prop.id}-pre-${i}`} className="font-mono">
                          {pre}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                <div className="mt-2.5 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-text-muted">
                  <span>Provider: {prop.provider}</span>
                  <span>Model: {prop.model}</span>
                  <span>Prompt: {prop.promptVersion}</span>
                  {prop.confidence !== null && prop.confidence !== undefined && (
                    <span>
                      Model-reported confidence: {prop.confidence.toFixed(2)}
                    </span>
                  )}
                </div>

                {(prop.sourceEvidence.length > 0 ||
                  prop.assumptions.length > 0) && (
                  <details className="mt-2.5 rounded-lg border border-border-subtle bg-bg-surface p-2.5">
                    <summary className="cursor-pointer font-medium text-text-secondary">
                      Source evidence & assumptions (
                      {prop.sourceEvidence.length} evidence,{' '}
                      {prop.assumptions.length} assumptions)
                    </summary>
                    <div className="mt-2 space-y-2 text-text-secondary">
                      <p>{prop.explanation}</p>
                      {prop.sourceEvidence.length > 0 && (
                        <div>
                          <p className="font-medium text-text-primary">
                            Source Evidence:
                          </p>
                          <ul className="mt-1 list-disc space-y-0.5 pl-5">
                            {prop.sourceEvidence.map((ev, i) => (
                              <li key={`${prop.id}-ev-${i}`}>{ev}</li>
                            ))}
                          </ul>
                        </div>
                      )}
                      {prop.assumptions.length > 0 && (
                        <div>
                          <p className="font-medium text-text-primary">
                            Assumptions:
                          </p>
                          <ul className="mt-1 list-disc space-y-0.5 pl-5">
                            {prop.assumptions.map((a, i) => (
                              <li key={`${prop.id}-asm-${i}`}>{a}</li>
                            ))}
                          </ul>
                        </div>
                      )}
                    </div>
                  </details>
                )}
              </div>
            ))}
          </div>
        )}
      </CollapsibleSection>

      {/* E. Property Validation */}
      <CollapsibleSection
        title="E. Property Validation"
        subtitle="Static structural validation does not prove semantic correctness"
        badge={
          <Badge variant="neutral">
            {report.validations.length} record(s)
          </Badge>
        }
        icon={<ShieldCheck className="h-4 w-4" />}
      >
        {report.validations.length === 0 ? (
          <EmptyState
            title="No Validation History"
            description="No property validation records were created for this run."
          />
        ) : (
          <div className="space-y-3 text-xs">
            {report.validations.map((val) => {
              const validatorSummaries = extractValidatorSummaries(val);
              const findings = extractValidatorFindings(val);

              return (
                <div
                  key={val.validationId}
                  className="rounded-xl border border-border-subtle bg-bg-base p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="font-mono text-text-primary">
                      Property {val.propertyId} · Attempt #{val.attemptNumber}
                    </div>
                    <Badge
                      variant={
                        val.resultingStatus === 'rejected'
                          ? 'danger'
                          : val.structuralValid
                            ? 'success'
                            : 'warning'
                      }
                    >
                      {val.resultingStatus}
                    </Badge>
                  </div>

                  <p className="mt-1.5 text-text-secondary">{val.evidence}</p>
                  {val.rejectionReason && (
                    <p className="mt-1.5 font-medium text-status-danger">
                      Rejection reason: {val.rejectionReason}
                    </p>
                  )}

                  {validatorSummaries.length > 0 && (
                    <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
                      {validatorSummaries.map((entry) => (
                        <div
                          key={`${val.validationId}-${entry.key}`}
                          className="flex items-center justify-between gap-2 rounded-lg border border-border-subtle bg-bg-surface px-3 py-2"
                        >
                          <span className="text-text-primary">
                            {entry.label}
                          </span>
                          <Badge variant={entry.variant}>
                            {entry.category} ({entry.rawStatus})
                          </Badge>
                        </div>
                      ))}
                    </div>
                  )}

                  {findings.length > 0 && (
                    <details className="mt-3 rounded-lg border border-border-subtle bg-bg-surface p-2.5">
                      <summary className="cursor-pointer font-medium text-text-secondary">
                        Validator findings ({findings.length})
                      </summary>
                      <ul className="mt-2 space-y-2">
                        {findings.map((f) => (
                          <li
                            key={f.findingId}
                            className="border-t border-border-subtle pt-2 first:border-t-0 first:pt-0"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="font-mono font-medium text-text-primary">
                                {f.validatorName}
                              </span>
                              <span className="font-mono text-[11px] text-text-muted">
                                {f.severity} · {f.result}
                              </span>
                            </div>
                            <p className="mt-0.5 text-text-secondary">
                              {f.explanation}
                            </p>
                          </li>
                        ))}
                      </ul>
                    </details>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </CollapsibleSection>

      {/* F. Test Execution */}
      <CollapsibleSection
        title="F. Test Execution"
        subtitle="Finite Hypothesis testing in isolated containers; mutation generation is not mutation killing"
        badge={
          <Badge variant="neutral">{report.executions.length} run(s)</Badge>
        }
        icon={<Terminal className="h-4 w-4" />}
        defaultOpen={report.executions.length > 0}
      >
        {report.executions.length === 0 ? (
          <EmptyState
            title="No Test Executions"
            description="No isolated Hypothesis property tests were executed in this run."
          />
        ) : (
          <div className="space-y-3 text-xs">
            {report.executions.map((ex) => (
              <div
                key={ex.executionId}
                className="rounded-xl border border-border-subtle bg-bg-base p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="font-mono text-text-primary">
                    {ex.executionId}
                    {ex.propertyId && (
                      <span className="text-text-muted">
                        {' '}
                        · Property {ex.propertyId}
                      </span>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge variant="neutral">{ex.framework}</Badge>
                    <Badge
                      variant={
                        ex.status === 'passed'
                          ? 'success'
                          : ex.status === 'failed'
                            ? 'danger'
                            : 'warning'
                      }
                    >
                      {ex.detailedStatus}
                    </Badge>
                  </div>
                </div>

                <dl className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-6">
                  <div>
                    <dt className="text-text-muted">Executed</dt>
                    <dd className="font-mono font-semibold text-text-primary">
                      {ex.examplesExecuted}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-text-muted">Passed</dt>
                    <dd className="font-mono font-semibold text-status-success">
                      {ex.examplesPassed}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-text-muted">Failed</dt>
                    <dd className="font-mono font-semibold text-status-danger">
                      {ex.examplesFailed}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-text-muted">Skipped</dt>
                    <dd className="font-mono font-semibold text-text-primary">
                      {ex.examplesSkipped}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-text-muted">Errors</dt>
                    <dd className="font-mono font-semibold text-text-primary">
                      {ex.executionErrors}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-text-muted">Duration</dt>
                    <dd className="font-mono font-semibold text-text-primary">
                      {ex.durationMs !== null && ex.durationMs !== undefined
                        ? `${ex.durationMs} ms`
                        : 'N/A'}
                    </dd>
                  </div>
                </dl>

                {ex.failureSummary && (
                  <p className="mt-2 text-status-danger">{ex.failureSummary}</p>
                )}

                {ex.mutations.length > 0 && (
                  <details className="mt-3 rounded-lg border border-border-subtle bg-bg-surface p-2.5">
                    <summary className="cursor-pointer font-medium text-text-secondary">
                      Mutation results ({ex.mutations.length})
                    </summary>
                    <ul className="mt-2 space-y-1.5">
                      {ex.mutations.map((m, idx) => (
                        <li
                          key={`${ex.executionId}-mut-${idx}`}
                          className="flex flex-wrap items-center justify-between gap-2 border-t border-border-subtle pt-1.5 first:border-t-0 first:pt-0"
                        >
                          <span className="text-text-secondary">
                            <code className="font-mono text-text-primary">
                              {m.operator}
                            </code>{' '}
                            (line {m.lineNumber}): {m.description}
                          </span>
                          <Badge
                            variant={
                              m.status === 'killed'
                                ? 'success'
                                : m.status === 'survived'
                                  ? 'warning'
                                  : 'neutral'
                            }
                          >
                            {m.status}
                          </Badge>
                        </li>
                      ))}
                    </ul>
                  </details>
                )}
              </div>
            ))}
          </div>
        )}
      </CollapsibleSection>

      {/* G. Discovered Defects */}
      <CollapsibleSection
        title="G. Discovered Defects"
        subtitle="Potential defects and property violations classified by backend evidence"
        badge={
          <Badge variant={report.defects.length > 0 ? 'danger' : 'neutral'}>
            {report.defects.length} defect(s)
          </Badge>
        }
        icon={<ShieldAlert className="h-4 w-4" />}
        defaultOpen={report.defects.length > 0}
      >
        {report.defects.length === 0 ? (
          <EmptyState
            title="No Defects Recorded"
            description="No potential defects were recorded during this verification run."
          />
        ) : (
          <div className="space-y-3 text-xs">
            {report.defects.map((defect) => {
              const linkedCounterexamples = getCounterexamplesForDefect(
                defect,
                report.counterexamples,
              );
              return (
                <div
                  key={defect.id}
                  className="rounded-xl border border-status-danger/25 bg-bg-base p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-text-primary">
                      {defect.summary}
                    </span>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge variant="danger">{defect.severity}</Badge>
                      <Badge variant="neutral">{defect.defectCategory}</Badge>
                      <Badge variant="info">{defect.resolutionStatus}</Badge>
                    </div>
                  </div>

                  <p className="mt-1.5 text-text-secondary">
                    {defect.description}
                  </p>
                  <p className="mt-1.5 font-mono text-[11px] text-text-muted">
                    Discovered: {defect.discoveredAt} · Simulated:{' '}
                    {defect.isSimulated ? 'true' : 'false'}
                  </p>

                  {linkedCounterexamples.length > 0 && (
                    <p className="mt-1.5 text-[11px] font-medium text-text-secondary">
                      Associated counterexamples: {linkedCounterexamples.length}{' '}
                      (see Section H below)
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </CollapsibleSection>

      {/* H. Counterexamples */}
      <CollapsibleSection
        title="H. Counterexamples"
        subtitle="Concrete falsifying inputs captured during Hypothesis property testing"
        badge={
          <Badge
            variant={report.counterexamples.length > 0 ? 'warning' : 'neutral'}
          >
            {report.counterexamples.length} counterexample(s)
          </Badge>
        }
        icon={<AlertTriangle className="h-4 w-4" />}
        defaultOpen={report.counterexamples.length > 0}
      >
        {report.counterexamples.length === 0 ? (
          <EmptyState
            title="No Counterexamples Captured"
            description="No falsifying counterexamples were recorded in this run."
          />
        ) : (
          <div className="space-y-3 text-xs">
            {report.counterexamples.map((ce) => (
              <div
                key={ce.id}
                className="rounded-xl border border-border-subtle bg-bg-base p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono font-medium text-text-primary">
                    Counterexample {ce.id}
                  </span>
                  <span className="font-mono text-[11px] text-text-muted">
                    {ce.discoveredAt}
                  </span>
                </div>

                <p className="mt-1.5 text-text-secondary">
                  {ce.failureExplanation}
                </p>

                <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {ce.expectedBehavior && (
                    <div className="rounded-lg border border-border-subtle bg-bg-surface p-2.5">
                      <span className="font-medium text-text-muted">
                        Expected:
                      </span>{' '}
                      <span className="text-text-primary">
                        {ce.expectedBehavior}
                      </span>
                    </div>
                  )}
                  {ce.actualBehavior && (
                    <div className="rounded-lg border border-border-subtle bg-bg-surface p-2.5">
                      <span className="font-medium text-text-muted">
                        Actual:
                      </span>{' '}
                      <span className="text-status-danger">
                        {ce.actualBehavior}
                      </span>
                    </div>
                  )}
                </div>

                <details className="mt-2.5 rounded-lg border border-border-subtle bg-bg-surface p-2.5" open>
                  <summary className="cursor-pointer font-medium text-text-secondary">
                    Serialized Input & Reproduction Metadata
                  </summary>
                  <pre className="mt-2 overflow-x-auto rounded-lg bg-forest-deep p-2.5 text-[11px] text-text-on-dark">
                    {formatJsonEvidence(ce.serializedInput)}
                  </pre>
                  {ce.reproductionMetadata && (
                    <pre className="mt-2 overflow-x-auto rounded-lg bg-bg-elevated p-2.5 text-[11px] text-text-primary">
                      {formatJsonEvidence(ce.reproductionMetadata)}
                    </pre>
                  )}
                </details>
              </div>
            ))}
          </div>
        )}
      </CollapsibleSection>

      {/* J. Warnings and Provenance */}
      <CollapsibleSection
        title="J. Warnings and Provenance"
        subtitle="Pipeline warnings and traceable backend execution metadata"
        badge={
          <Badge variant="neutral">
            {report.warnings.length} warning(s)
          </Badge>
        }
        icon={<Info className="h-4 w-4" />}
      >
        <div className="space-y-4 text-xs">
          <div>
            <h4 className="font-semibold text-text-primary">
              Pipeline Warnings
            </h4>
            {report.warnings.length === 0 ? (
              <p className="mt-1 text-text-muted">No warnings reported.</p>
            ) : (
              <ul className="mt-1.5 list-disc space-y-1 pl-5 text-text-secondary">
                {report.warnings.map((w, idx) => (
                  <li key={`rep-warn-${idx}`}>{w}</li>
                ))}
              </ul>
            )}
          </div>

          <div>
            <h4 className="font-semibold text-text-primary">Provenance</h4>
            {provenanceEntries.length === 0 ? (
              <p className="mt-1 text-text-muted">
                No provenance metadata recorded.
              </p>
            ) : (
              <dl className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
                {provenanceEntries.map((entry) => (
                  <div
                    key={entry.label}
                    className="rounded-lg border border-border-subtle bg-bg-base p-2.5"
                  >
                    <dt className="text-[11px] text-text-muted">
                      {entry.label}
                    </dt>
                    <dd className="mt-0.5 font-mono text-text-primary break-all">
                      {entry.value}
                    </dd>
                  </div>
                ))}
              </dl>
            )}
          </div>
        </div>
      </CollapsibleSection>
    </div>
  );
}
