import type { PipelineStage } from '../../types/verification';
import { Badge } from '../common';
import { getStageStatusMeta } from './stageStatusMeta';

interface VerificationStageRowProps {
  order: number;
  stage: PipelineStage;
  isLast: boolean;
}

/**
 * Single stage row in the 7-stage verification pipeline timeline.
 */
export function VerificationStageRow({
  order,
  stage,
  isLast,
}: VerificationStageRowProps) {
  const meta = getStageStatusMeta(stage.status);
  const Icon = meta.icon;
  const isRunning = stage.status === 'running';
  const isSkipped = stage.status === 'skipped';

  return (
    <li className="relative flex gap-3.5 pb-4 last:pb-0">
      {/* Vertical connector */}
      {!isLast && (
        <span
          aria-hidden="true"
          className="absolute top-8 bottom-0 left-4 w-px bg-border-subtle"
        />
      )}

      {/* Stage Icon */}
      <div
        className={`relative z-10 flex h-8 w-8 shrink-0 items-center justify-center rounded-full border ${
          isRunning
            ? 'border-accent-forest bg-accent-sage-soft'
            : 'border-border-subtle bg-bg-surface'
        }`}
      >
        <Icon className={`h-4 w-4 ${meta.iconClassName}`} />
      </div>

      {/* Stage Details */}
      <div
        className={`flex flex-1 flex-wrap items-start justify-between gap-2 rounded-xl border px-4 py-3 transition-colors ${
          isRunning
            ? 'border-accent-forest/40 bg-accent-sage-soft/45'
            : isSkipped
              ? 'border-border-subtle/70 bg-bg-base/40 opacity-70'
              : 'border-border-subtle bg-bg-base/70'
        }`}
      >
        <div className="min-w-0 space-y-0.5">
          <p className="text-xs font-semibold text-text-primary sm:text-sm">
            <span className="mr-1.5 font-mono text-xs text-text-muted">
              0{order}
            </span>
            {stage.label}
          </p>
          {stage.message && (
            <p className="text-xs leading-relaxed text-text-secondary">
              {stage.message}
            </p>
          )}
        </div>

        <Badge variant={meta.badgeVariant} className="shrink-0">
          {meta.label}
        </Badge>
      </div>
    </li>
  );
}
