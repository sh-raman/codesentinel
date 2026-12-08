/**
 * Core domain TypeScript interfaces for CodeSentinel AI.
 * Designed to align with the Python FastAPI verification pipeline.
 */

export type PipelineStageId =
  | 'submission'
  | 'syntax_validation'
  | 'ast_analysis'
  | 'property_generation'
  | 'property_validation'
  | 'property_testing'
  | 'report_generation';

export type StageStatus =
  | 'pending'
  | 'running'
  | 'completed'
  | 'failed'
  | 'skipped';

export interface PipelineStage {
  id: PipelineStageId;
  label: string;
  status: StageStatus;
  message?: string;
}

export type PropertyValidationStatus =
  | 'candidate'
  | 'structurally_valid'
  | 'experimentally_validated'
  | 'rejected';

export type VerificationStatus =
  | 'passed'
  | 'failed'
  | 'error'
  | 'running'
  | 'pending';

export interface AstSummary {
  functionName: string;
  arguments: string[];
  returnStatements: number;
  conditionals: number;
  loops: number;
  imports: string[];
}

export interface SemanticProperty {
  id: string;
  description: string;
  category: string;
  preconditions?: string;
  expectedBehavior: string;
  status: PropertyValidationStatus;
  explanation: string;
  structuralValid: boolean;
  referenceOracleValid?: boolean;
  executionValid: boolean;
  validationExplanation: string;
}

export interface TestExecutionSummary {
  totalExecuted: number;
  passed: number;
  failed: number;
  executionErrors: number;
  messages: string[];
}

export interface DiscoveredDefect {
  id: string;
  summary: string;
  relatedPropertyId: string;
  failureMessage: string;
  counterexample?: string;
  isSimulated: boolean;
}

export interface VerificationReport {
  runId: string;
  projectName: string;
  language: 'python';
  createdAt: string;
  status: VerificationStatus;
  isMock: boolean;
  sourceCode: string;
  ast: AstSummary;
  properties: SemanticProperty[];
  testExecution: TestExecutionSummary;
  defects: DiscoveredDefect[];
}

export interface VerificationRequest {
  projectName: string;
  sourceCode: string;
  language: 'python';
  submittedAt: string;
}

export interface VerificationSubmissionPreview {
  request: VerificationRequest;
  mode: 'mock_pending' | 'api_pending';
  message: string;
}

export type WorkflowLifecycleStatus =
  | 'idle'
  | 'preparing'
  | 'submitting'
  | 'running'
  | 'completed'
  | 'failed'
  | 'request_failed'
  | 'timed_out'
  | 'cancelled';

export interface WorkflowStageDefinition {
  id: PipelineStageId;
  order: number;
  label: string;
  description: string;
  durationMs: number;
}
