import type {
  AstSummary,
  PipelineStage,
  VerificationStatus,
} from './verification.ts';

/**
 * JSON-safe recursive value type (avoids `any` while supporting arbitrary JSON payloads).
 */
export type JsonPrimitive = string | number | boolean | null;
export type JsonValue = JsonPrimitive | JsonObject | JsonValue[];
export interface JsonObject {
  [key: string]: JsonValue | undefined;
}

export type OverallVerificationOutcome =
  | 'completed'
  | 'completed_with_findings'
  | 'partially_completed'
  | 'inconclusive'
  | 'failed'
  | 'syntax_invalid';

export interface ExecutionConfigInput {
  maxExamples?: number;
  deadlineMs?: number;
  maxExecutionSeconds?: number;
  runMutations?: boolean;
}

export interface OracleSourceInput {
  oracleType: 'reference_implementation' | 'specification' | 'contract';
  source: string;
  referenceCode?: string | null;
}

export interface VerificationRunRequest {
  projectName?: string;
  sourceCode: string;
  language?: 'python';
  fileName?: string | null;
  submittedAt?: string | null;
  functionNames?: string[] | null;
  executionConfig?: ExecutionConfigInput;
  oracleSource?: OracleSourceInput | null;
  idempotencyKey?: string | null;
}

export interface SyntaxErrorDetail {
  errorType: string;
  message: string;
  lineno?: number | null;
  colOffset?: number | null;
  endLineno?: number | null;
  endOffset?: number | null;
  text?: string | null;
}

export interface SyntaxValidationResult {
  isValid: boolean;
  language: 'python';
  errorCount: number;
  errors: SyntaxErrorDetail[];
  warnings: string[];
  validationDurationMs: number;
}

export interface GeneratedPropertyResponse {
  id: string;
  verificationRunId: string;
  functionName: string;
  codeLocation?: string | null;
  category: string;
  description: string;
  preconditions: string[];
  expectedBehavior: string;
  formalRepresentation?: string | null;
  explanation: string;
  assumptions: string[];
  sourceEvidence: string[];
  confidence?: number | null;
  status: 'candidate' | string;
  provider: string;
  model: string;
  promptVersion: string;
  generationAttempt: number;
  generatedAt: string;
}

export interface PropertyValidationHistoryItem {
  validationId: string;
  propertyId: string;
  attemptNumber: number;
  validationMethod: string;
  resultingStatus: string;
  structuralValid: boolean;
  referenceOracleValid?: boolean | null;
  executionValid: boolean;
  evidence: string;
  rejectionReason?: string | null;
  diagnosticInfo?: JsonObject | null;
  validatedAt: string;
}

export interface DiscoveredDefectResponse {
  id: string;
  verificationRunId: string;
  propertyId?: string | null;
  testExecutionId?: string | null;
  defectCategory: string;
  summary: string;
  description: string;
  severity: string;
  resolutionStatus: string;
  isSimulated: boolean;
  discoveredAt: string;
}

export interface CounterexampleResponse {
  id: string;
  verificationRunId: string;
  propertyId: string;
  testExecutionId: string;
  defectId?: string | null;
  serializedInput: JsonValue;
  expectedBehavior?: string | null;
  actualBehavior?: string | null;
  failureExplanation: string;
  reproductionMetadata?: JsonObject | null;
  discoveredAt: string;
}

export interface MutationResult {
  operator: string;
  description: string;
  lineNumber: number;
  status: string;
  detail?: string | null;
}

export interface ExecutionResultItem {
  executionId: string;
  verificationRunId: string;
  propertyId?: string | null;
  framework: string;
  status: string;
  detailedStatus: string;
  examplesExecuted: number;
  examplesPassed: number;
  examplesFailed: number;
  examplesSkipped: number;
  executionErrors: number;
  durationMs?: number | null;
  failureSummary?: string | null;
  executionMetadata?: JsonObject | null;
  defects: DiscoveredDefectResponse[];
  counterexamples: CounterexampleResponse[];
  mutations: MutationResult[];
  executedAt: string;
}

export type UnsupportedOrInconclusive = string;

export interface VerificationSummary {
  totalPropertiesGenerated: number;
  structurallyValidCount: number;
  experimentallyValidatedCount: number;
  rejectedCount: number;
  executionsPassed: number;
  executionsFailed: number;
  executionsUnsupportedOrError: number;
  defectsFound: number;
  counterexamplesFound: number;
  scientificDisclaimer: string;
}

export interface Provenance {
  sourceProgramId?: string;
  sourceHash?: string;
  idempotencyKey?: string | null;
  [key: string]: JsonValue | undefined;
}

export interface VerificationPipelineReport {
  runId: string;
  projectName: string;
  language: 'python';
  sourceHash: string;
  createdAt: string;
  completedAt?: string | null;
  status: VerificationStatus | string;
  overallOutcome: OverallVerificationOutcome;
  currentStage?: string | null;
  isMock: boolean;
  stages: PipelineStage[];
  syntaxValidation?: SyntaxValidationResult | null;
  ast?: AstSummary | null;
  properties: GeneratedPropertyResponse[];
  validations: PropertyValidationHistoryItem[];
  executions: ExecutionResultItem[];
  defects: DiscoveredDefectResponse[];
  counterexamples: CounterexampleResponse[];
  unsupportedOrInconclusive: UnsupportedOrInconclusive[];
  warnings: string[];
  errorMessage?: string | null;
  summary: VerificationSummary;
  provenance: Provenance;
}

export type { AstSummary, PipelineStage, VerificationStatus };
