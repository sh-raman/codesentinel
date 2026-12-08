import type {
  ActivityRecord,
  DashboardMetric,
  RecentProgram,
  StatusDistribution,
} from '../types/dashboard';

/**
 * Centralized mock data for the CodeSentinel AI dashboard.
 *
 * IMPORTANT: Every record in this module is fictional demonstration data.
 * No real LLM generation, property validation, property-based testing,
 * or defect detection has occurred. All values are illustrative.
 */

// ─── Mock Activity Records ──────────────────────────────────────────────────

export const MOCK_ACTIVITY_RECORDS: readonly ActivityRecord[] = [
  {
    id: 'run-001',
    programName: 'palindrome_checker.py',
    language: 'python',
    date: '2026-11-29',
    status: 'passed',
    propertiesGenerated: 12,
    propertiesValidated: 10,
    potentialDefects: 0,
    isMock: true,
  },
  {
    id: 'run-002',
    programName: 'binary_search.py',
    language: 'python',
    date: '2026-11-28',
    status: 'failed',
    propertiesGenerated: 9,
    propertiesValidated: 7,
    potentialDefects: 2,
    isMock: true,
  },
  {
    id: 'run-003',
    programName: 'factorial.py',
    language: 'python',
    date: '2026-11-27',
    status: 'passed',
    propertiesGenerated: 6,
    propertiesValidated: 5,
    potentialDefects: 0,
    isMock: true,
  },
  {
    id: 'run-004',
    programName: 'prime_validator.py',
    language: 'python',
    date: '2026-11-26',
    status: 'running',
    propertiesGenerated: 8,
    propertiesValidated: 4,
    potentialDefects: 1,
    isMock: true,
  },
  {
    id: 'run-005',
    programName: 'sorting_algorithm.py',
    language: 'python',
    date: '2026-11-25',
    status: 'passed',
    propertiesGenerated: 15,
    propertiesValidated: 12,
    potentialDefects: 1,
    isMock: true,
  },
  {
    id: 'run-006',
    programName: 'matrix_multiply.py',
    language: 'python',
    date: '2026-11-24',
    status: 'passed',
    propertiesGenerated: 11,
    propertiesValidated: 9,
    potentialDefects: 0,
    isMock: true,
  },
  {
    id: 'run-007',
    programName: 'linked_list_reverse.py',
    language: 'python',
    date: '2026-11-23',
    status: 'failed',
    propertiesGenerated: 7,
    propertiesValidated: 5,
    potentialDefects: 2,
    isMock: true,
  },
  {
    id: 'run-008',
    programName: 'stack_implementation.py',
    language: 'python',
    date: '2026-11-22',
    status: 'passed',
    propertiesGenerated: 10,
    propertiesValidated: 8,
    potentialDefects: 0,
    isMock: true,
  },
] as const;

// ─── Derived Metrics ────────────────────────────────────────────────────────

function computeMetrics(records: readonly ActivityRecord[]): readonly DashboardMetric[] {
  const totalRuns = records.length;
  const totalGenerated = records.reduce((sum, r) => sum + r.propertiesGenerated, 0);
  const totalValidated = records.reduce((sum, r) => sum + r.propertiesValidated, 0);
  const totalDefects = records.reduce((sum, r) => sum + r.potentialDefects, 0);

  return [
    {
      id: 'total-runs',
      label: 'Total Verification Runs',
      value: totalRuns,
      description: 'Demonstration verification runs recorded.',
    },
    {
      id: 'properties-generated',
      label: 'Properties Generated',
      value: totalGenerated,
      description: 'Candidate semantic properties in demo data.',
    },
    {
      id: 'properties-validated',
      label: 'Properties Validated',
      value: totalValidated,
      description: 'Properties marked validated in demo data.',
    },
    {
      id: 'defects-detected',
      label: 'Potential Defects',
      value: totalDefects,
      description: 'Potential defects in demonstration data.',
    },
  ] as const;
}

export const MOCK_DASHBOARD_METRICS = computeMetrics(MOCK_ACTIVITY_RECORDS);

// ─── Status Distribution (derived from records) ────────────────────────────

function computeStatusDistribution(records: readonly ActivityRecord[]): StatusDistribution[] {
  const counts: Record<string, number> = {};
  for (const r of records) {
    const label =
      r.status === 'passed'
        ? 'Completed'
        : r.status === 'failed'
          ? 'Failed'
          : 'In Progress';
    counts[label] = (counts[label] ?? 0) + 1;
  }

  const fills: Record<string, string> = {
    Completed: '#1c4532',
    Failed: '#b91c1c',
    'In Progress': '#6c8c77',
  };

  return Object.entries(counts).map(([status, count]) => ({
    status,
    count,
    fill: fills[status] ?? '#6e8074',
  }));
}

export const MOCK_STATUS_DISTRIBUTION = computeStatusDistribution(MOCK_ACTIVITY_RECORDS);

// ─── Recent Programs ───────────────────────────────────────────────────────

export const MOCK_RECENT_PROGRAMS: readonly RecentProgram[] = [
  {
    id: 'prog-001',
    filename: 'palindrome_checker.py',
    functionName: 'is_palindrome',
    submittedAt: '2026-11-29T10:12:00Z',
    status: 'passed',
    candidateProperties: 12,
    isMock: true,
  },
  {
    id: 'prog-002',
    filename: 'binary_search.py',
    functionName: 'binary_search',
    submittedAt: '2026-11-28T14:35:00Z',
    status: 'failed',
    candidateProperties: 9,
    isMock: true,
  },
  {
    id: 'prog-003',
    filename: 'factorial.py',
    functionName: 'factorial',
    submittedAt: '2026-11-27T09:20:00Z',
    status: 'passed',
    candidateProperties: 6,
    isMock: true,
  },
  {
    id: 'prog-004',
    filename: 'prime_validator.py',
    functionName: 'is_prime',
    submittedAt: '2026-11-26T16:45:00Z',
    status: 'running',
    candidateProperties: 8,
    isMock: true,
  },
] as const;
