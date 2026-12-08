import {
  CheckCircle2,
  Circle,
  Loader2,
  SkipForward,
  XCircle,
  type LucideIcon,
} from 'lucide-react';
import type { BadgeVariant } from '../common';
import type { StageStatus } from '../../types/verification';

interface StageStatusMeta {
  label: string;
  badgeVariant: BadgeVariant;
  icon: LucideIcon;
  iconClassName: string;
}

const STAGE_STATUS_MAP: Record<StageStatus, StageStatusMeta> = {
  pending: {
    label: 'Pending',
    badgeVariant: 'neutral',
    icon: Circle,
    iconClassName: 'text-text-muted',
  },
  running: {
    label: 'Running',
    badgeVariant: 'info',
    icon: Loader2,
    iconClassName: 'text-accent-forest animate-spin',
  },
  completed: {
    label: 'Completed',
    badgeVariant: 'success',
    icon: CheckCircle2,
    iconClassName: 'text-status-success',
  },
  failed: {
    label: 'Failed',
    badgeVariant: 'danger',
    icon: XCircle,
    iconClassName: 'text-status-danger',
  },
  skipped: {
    label: 'Skipped',
    badgeVariant: 'neutral',
    icon: SkipForward,
    iconClassName: 'text-text-muted opacity-70',
  },
};

export function getStageStatusMeta(status: StageStatus): StageStatusMeta {
  return STAGE_STATUS_MAP[status];
}
