import type {
  CounterexampleResponse,
  DiscoveredDefectResponse,
  ExecutionResultItem,
  JsonObject,
  OverallVerificationOutcome,
  PropertyValidationHistoryItem,
  VerificationPipelineReport,
} from '../../types/apiVerification.ts';

export type OutcomeBadgeVariant =
  | 'success'
  | 'warning'
  | 'danger'
  | 'info'
  | 'neutral';

export interface OutcomePresentation {
  label: string;
  variant: OutcomeBadgeVariant;
  description: string;
}

export type ValidatorDisplayCategory =
  | 'Valid'
  | 'Invalid'
  | 'Unavailable'
  | 'Unsupported'
  | 'Inconclusive';

export interface ValidatorSummaryEntry {
  key: string;
  label: string;
  rawStatus: string;
  category: ValidatorDisplayCategory;
  variant: OutcomeBadgeVariant;
}

export interface ValidatorFindingDisplay {
  findingId: string;
  validatorName: string;
  severity: string;
  result: string;
  explanation: string;
  evidence?: string;
  sourceLocation?: string;
}

const VALIDATOR_LABELS: Record<string, string> = {
  structural: 'Structural Validation',
  source_evidence: 'Source Evidence',
  assumption: 'Assumption Assessment',
  consistency: 'Consistency',
  testability: 'Testability',
  reference_oracle: 'Reference Oracle',
  mutation: 'Mutation Analysis',
};

const VALIDATOR_ORDER = [
  'structural',
  'source_evidence',
  'assumption',
  'consistency',
  'testability',
  'reference_oracle',
  'mutation',
] as const;

export function getOutcomePresentation(
  outcome: OverallVerificationOutcome,
): OutcomePresentation {
  switch (outcome) {
    case 'completed':
      return {
        label: 'Completed',
        variant: 'success',
        description:
          'All pipeline stages completed and executed properties passed finite testing (not formal mathematical proof).',
      };
    case 'completed_with_findings':
      return {
        label: 'Completed with Findings',
        variant: 'warning',
        description:
          'Pipeline completed and discovered potential defects or counterexamples requiring review.',
      };
    case 'partially_completed':
      return {
        label: 'Partially Completed',
        variant: 'warning',
        description:
          'Some properties were tested, while others were unsupported, inconclusive, or encountered errors.',
      };
    case 'inconclusive':
      return {
        label: 'Inconclusive',
        variant: 'danger',
        description:
          'No properties could be experimentally validated. An inconclusive result is not a passed result.',
      };
    case 'syntax_invalid':
      return {
        label: 'Syntax Invalid',
        variant: 'danger',
        description:
          'Submitted Python code failed static syntax validation; AST analysis and downstream stages were skipped.',
      };
    case 'failed':
      return {
        label: 'Failed',
        variant: 'danger',
        description:
          'Verification failed because a required pipeline stage failed or all properties were rejected.',
      };
  }
}

export function classifyValidatorStatus(rawStatus: string): {
  category: ValidatorDisplayCategory;
  variant: OutcomeBadgeVariant;
} {
  const normalized = rawStatus.trim().toLowerCase();
  if (
    normalized === 'passed' ||
    normalized === 'valid' ||
    normalized === 'structurally_valid' ||
    normalized === 'available' ||
    normalized === 'testable' ||
    normalized === 'planned'
  ) {
    return { category: 'Valid', variant: 'success' };
  }
  if (
    normalized === 'failed' ||
    normalized === 'invalid' ||
    normalized === 'rejected'
  ) {
    return { category: 'Invalid', variant: 'danger' };
  }
  if (normalized === 'unavailable' || normalized === 'not_available') {
    return { category: 'Unavailable', variant: 'neutral' };
  }
  if (normalized === 'unsupported' || normalized === 'not_testable') {
    return { category: 'Unsupported', variant: 'warning' };
  }
  return { category: 'Inconclusive', variant: 'warning' };
}

/**
 * Extracts validator breakdown entries from `PropertyValidationHistoryItem.diagnosticInfo`
 * without inventing results when `diagnosticInfo` or `validationSummary` is absent.
 */
export function extractValidatorSummaries(
  item: PropertyValidationHistoryItem,
): ValidatorSummaryEntry[] {
  const diag = item.diagnosticInfo;
  if (!diag || typeof diag !== 'object') {
    return [];
  }

  const rawSummary = (diag as JsonObject).validationSummary;
  if (!rawSummary || typeof rawSummary !== 'object' || Array.isArray(rawSummary)) {
    return [];
  }

  const summaryMap = rawSummary as Record<string, unknown>;
  const entries: ValidatorSummaryEntry[] = [];

  for (const key of VALIDATOR_ORDER) {
    const val = summaryMap[key];
    if (typeof val === 'string' && val.trim().length > 0) {
      const classified = classifyValidatorStatus(val);
      entries.push({
        key,
        label: VALIDATOR_LABELS[key] ?? key,
        rawStatus: val,
        category: classified.category,
        variant: classified.variant,
      });
    }
  }

  // Include any additional validator keys not in the standard order
  for (const [key, val] of Object.entries(summaryMap)) {
    if (
      !VALIDATOR_ORDER.includes(key as (typeof VALIDATOR_ORDER)[number]) &&
      typeof val === 'string' &&
      val.trim().length > 0
    ) {
      const classified = classifyValidatorStatus(val);
      entries.push({
        key,
        label: VALIDATOR_LABELS[key] ?? key,
        rawStatus: val,
        category: classified.category,
        variant: classified.variant,
      });
    }
  }

  return entries;
}

export function extractValidatorFindings(
  item: PropertyValidationHistoryItem,
): ValidatorFindingDisplay[] {
  const diag = item.diagnosticInfo;
  if (!diag || typeof diag !== 'object') {
    return [];
  }
  const rawFindings = (diag as JsonObject).findings;
  if (!Array.isArray(rawFindings)) {
    return [];
  }

  const out: ValidatorFindingDisplay[] = [];
  for (const raw of rawFindings) {
    if (!raw || typeof raw !== 'object' || Array.isArray(raw)) continue;
    const f = raw as Record<string, unknown>;
    if (
      typeof f.validator_name === 'string' &&
      typeof f.result === 'string' &&
      typeof f.explanation === 'string'
    ) {
      out.push({
        findingId:
          typeof f.finding_id === 'string'
            ? f.finding_id
            : `${f.validator_name}-${out.length}`,
        validatorName: f.validator_name,
        severity: typeof f.severity === 'string' ? f.severity : 'info',
        result: f.result,
        explanation: f.explanation,
        evidence: typeof f.evidence === 'string' ? f.evidence : undefined,
        sourceLocation:
          typeof f.source_location === 'string' ? f.source_location : undefined,
      });
    }
  }
  return out;
}

export function getCounterexamplesForDefect(
  defect: DiscoveredDefectResponse,
  counterexamples: readonly CounterexampleResponse[],
): CounterexampleResponse[] {
  return counterexamples.filter(
    (ce) =>
      ce.defectId === defect.id ||
      (defect.testExecutionId !== null &&
        defect.testExecutionId !== undefined &&
        ce.testExecutionId === defect.testExecutionId),
  );
}

export function isUnsupportedOrInconclusiveExecution(
  ex: ExecutionResultItem,
): boolean {
  const s = ex.status.toLowerCase();
  const ds = ex.detailedStatus.toLowerCase();
  return (
    s === 'unsupported' ||
    s === 'inconclusive' ||
    s === 'error' ||
    ds.includes('unsupported') ||
    ds.includes('inconclusive') ||
    ds.includes('unavailable')
  );
}

export function formatJsonEvidence(value: unknown): string {
  try {
    return JSON.stringify(value, null, 2) ?? String(value);
  } catch {
    return String(value);
  }
}

export function getProvenanceEntries(
  report: VerificationPipelineReport,
): Array<{ label: string; value: string }> {
  const entries: Array<{ label: string; value: string }> = [];
  const p = report.provenance ?? {};

  const knownLabels: Record<string, string> = {
    sourceProgramId: 'Source Program ID',
    sourceHash: 'Source Hash',
    idempotencyKey: 'Idempotency Key',
    llmProvider: 'LLM Provider',
    llmModel: 'LLM Model',
    promptVersion: 'Prompt Version',
    workerImage: 'Worker Image',
    workerProtocolVersion: 'Worker Protocol Version',
  };

  for (const [key, val] of Object.entries(p)) {
    if (val === undefined || val === null || val === '') continue;
    entries.push({
      label: knownLabels[key] ?? key,
      value: typeof val === 'string' ? val : formatJsonEvidence(val),
    });
  }

  return entries;
}
