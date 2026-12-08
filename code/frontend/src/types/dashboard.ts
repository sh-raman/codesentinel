import type { VerificationStatus } from '../types/verification';

/**
 * Dashboard-specific TypeScript interfaces.
 * These supplement the core domain interfaces in src/types/verification.ts.
 */

export interface DashboardMetric {
  id: string;
  label: string;
  value: number;
  description: string;
}

export interface ActivityRecord {
  id: string;
  programName: string;
  language: 'python';
  date: string;
  status: VerificationStatus;
  propertiesGenerated: number;
  propertiesValidated: number;
  potentialDefects: number;
  isMock: true;
}

export interface StatusDistribution {
  status: string;
  count: number;
  fill: string;
}

export interface RecentProgram {
  id: string;
  filename: string;
  functionName: string;
  submittedAt: string;
  status: VerificationStatus;
  candidateProperties: number;
  isMock: true;
}
