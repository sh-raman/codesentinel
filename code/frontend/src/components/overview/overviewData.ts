import {
  Bug,
  CheckCircle2,
  Code2,
  FileCode2,
  FileText,
  FlaskConical,
  GitBranch,
  ShieldCheck,
  Sparkles,
  type LucideIcon,
} from 'lucide-react';

export interface WorkflowStep {
  step: number;
  title: string;
  description: string;
  icon: LucideIcon;
}

export interface CapabilityItem {
  title: string;
  description: string;
  icon: LucideIcon;
}

export const WORKFLOW_STEPS: readonly WorkflowStep[] = [
  {
    step: 1,
    title: 'Code Submission',
    description: 'User submits Python source code for inspection.',
    icon: FileCode2,
  },
  {
    step: 2,
    title: 'Syntax Validation',
    description: 'Checks whether the submitted Python code is syntactically valid.',
    icon: CheckCircle2,
  },
  {
    step: 3,
    title: 'AST Analysis',
    description: 'Analyzes program structure using its Abstract Syntax Tree.',
    icon: GitBranch,
  },
  {
    step: 4,
    title: 'Property Generation',
    description: 'Proposes candidate semantic properties for the program.',
    icon: Sparkles,
  },
  {
    step: 5,
    title: 'Property Validation & Testing',
    description: 'Evaluates candidate properties and runs property-based tests.',
    icon: FlaskConical,
  },
  {
    step: 6,
    title: 'Defect Analysis & Report',
    description: 'Presents test outcomes, potential defects, and counterexamples.',
    icon: FileText,
  },
] as const;

export const PLATFORM_CAPABILITIES: readonly CapabilityItem[] = [
  {
    title: 'Python Code Analysis',
    description:
      'Intended to parse and validate submitted Python functions before deeper verification stages begin.',
    icon: Code2,
  },
  {
    title: 'AST-Based Structural Inspection',
    description:
      'Designed to extract function signatures, parameters, conditionals, loops, and return paths.',
    icon: GitBranch,
  },
  {
    title: 'Semantic Property Generation',
    description:
      'Explores LLM-assisted synthesis of candidate invariants that describe intended program behavior.',
    icon: Sparkles,
  },
  {
    title: 'Property Validation',
    description:
      'Checks candidate properties against reference behavior and fault-injection strength criteria before use.',
    icon: ShieldCheck,
  },
  {
    title: 'Property-Based Testing',
    description:
      'Uses validated properties to drive automated test-case generation beyond fixed unit examples.',
    icon: FlaskConical,
  },
  {
    title: 'Defect and Counterexample Reporting',
    description:
      'Summarizes failing properties, execution outcomes, and minimal counterexamples for review.',
    icon: Bug,
  },
] as const;
