import type { BadgeVariant } from '../common';
import type { VerificationStatus } from '../../types/verification';

interface StatusDisplay {
  label: string;
  variant: BadgeVariant;
}

const STATUS_MAP: Record<VerificationStatus, StatusDisplay> = {
  passed: { label: 'Completed', variant: 'success' },
  failed: { label: 'Failed', variant: 'danger' },
  running: { label: 'In Progress', variant: 'info' },
  pending: { label: 'Pending', variant: 'neutral' },
  error: { label: 'Error', variant: 'warning' },
};

/**
 * Maps VerificationStatus values to consistent UI labels and Badge variants.
 */
export function getStatusDisplay(status: VerificationStatus): StatusDisplay {
  return STATUS_MAP[status];
}
