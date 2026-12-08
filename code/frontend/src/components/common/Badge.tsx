import type { ReactNode } from 'react';

export type BadgeVariant =
  | 'neutral'
  | 'info'
  | 'success'
  | 'warning'
  | 'danger'
  | 'demo';

interface BadgeProps {
  variant?: BadgeVariant;
  children: ReactNode;
  className?: string;
}

const variantClasses: Record<BadgeVariant, string> = {
  neutral:
    'bg-bg-elevated text-text-secondary border-border-subtle',
  info:
    'bg-accent-sage-soft text-status-info border-accent-sage/40',
  success:
    'bg-status-success/10 text-status-success border-status-success/25',
  warning:
    'bg-status-warning/10 text-status-warning border-status-warning/25',
  danger:
    'bg-status-danger/10 text-status-danger border-status-danger/25',
  demo:
    'bg-forest-deep text-text-on-dark border-forest-border font-semibold tracking-wide',
};

/**
 * Reusable status and indicator badge.
 * Use variant="demo" for all simulated/mock data indicators.
 */
export function Badge({
  variant = 'neutral',
  children,
  className = '',
}: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${variantClasses[variant]} ${className}`}
    >
      {children}
    </span>
  );
}
