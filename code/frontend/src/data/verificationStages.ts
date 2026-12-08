import type { PipelineStage, WorkflowStageDefinition } from '../types/verification';

/**
 * Static definitions for the 7-stage CodeSentinel AI verification workflow.
 * Total simulated duration: 12,000 ms (12 seconds).
 */
export const VERIFICATION_STAGE_DEFINITIONS: readonly WorkflowStageDefinition[] = [
  {
    id: 'submission',
    order: 1,
    label: 'Code Submission',
    description: 'Preparing the submitted Python program for analysis.',
    durationMs: 1200,
  },
  {
    id: 'syntax_validation',
    order: 2,
    label: 'Syntax Validation',
    description: 'Checking the submitted source for Python syntax validity.',
    durationMs: 1600,
  },
  {
    id: 'ast_analysis',
    order: 3,
    label: 'AST Analysis',
    description: 'Examining the structural elements of the Python program.',
    durationMs: 1800,
  },
  {
    id: 'property_generation',
    order: 4,
    label: 'Semantic Property Generation',
    description: 'Representing the generation of candidate semantic properties.',
    durationMs: 2200,
  },
  {
    id: 'property_validation',
    order: 5,
    label: 'Property Validation',
    description: 'Representing the validation of generated property candidates.',
    durationMs: 2000,
  },
  {
    id: 'property_testing',
    order: 6,
    label: 'Property-Based Testing',
    description: 'Representing the execution of property-based tests.',
    durationMs: 2000,
  },
  {
    id: 'report_generation',
    order: 7,
    label: 'Defect Analysis and Report',
    description: 'Preparing the workflow completion summary.',
    durationMs: 1200,
  },
] as const;

/**
 * Creates a fresh array of all seven stages initialized to 'pending'.
 */
export function createInitialPipelineStages(): PipelineStage[] {
  return VERIFICATION_STAGE_DEFINITIONS.map((def) => ({
    id: def.id,
    label: def.label,
    status: 'pending',
    message: def.description,
  }));
}
