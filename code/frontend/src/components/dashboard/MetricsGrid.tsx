import {
  Activity,
  Bug,
  ShieldCheck,
  Sparkles,
  type LucideIcon,
} from 'lucide-react';
import type { DashboardMetric } from '../../types/dashboard';
import { Card } from '../common';

interface MetricsGridProps {
  metrics: readonly DashboardMetric[];
}

const METRIC_ICONS: Record<string, LucideIcon> = {
  'total-runs': Activity,
  'properties-generated': Sparkles,
  'properties-validated': ShieldCheck,
  'defects-detected': Bug,
};

/**
 * Displays the four summary metric cards derived from demonstration records.
 */
export function MetricsGrid({ metrics }: MetricsGridProps) {
  return (
    <section
      aria-label="Summary metrics"
      className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4"
    >
      {metrics.map((metric) => {
        const Icon = METRIC_ICONS[metric.id] ?? Activity;
        return (
          <Card key={metric.id} className="p-5">
            <div className="flex items-start justify-between gap-3">
              <div className="space-y-1">
                <p className="text-xs font-medium text-text-secondary">
                  {metric.label}
                </p>
                <p className="text-3xl font-semibold tracking-tight text-text-primary">
                  {metric.value}
                </p>
              </div>
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-accent-sage-soft text-accent-forest">
                <Icon className="h-4 w-4" />
              </span>
            </div>
            <p className="mt-3 text-xs leading-relaxed text-text-muted">
              {metric.description}
            </p>
          </Card>
        );
      })}
    </section>
  );
}
