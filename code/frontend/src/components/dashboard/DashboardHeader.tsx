import { ArrowRight, Plus } from 'lucide-react';
import { Link } from 'react-router-dom';
import { Badge, Button } from '../common';

/**
 * Dashboard introduction banner with DEMO DATA indicator and New Verification CTA.
 */
export function DashboardHeader() {
  return (
    <section className="flex flex-col justify-between gap-4 rounded-2xl border border-border-subtle bg-bg-surface p-6 shadow-xs sm:flex-row sm:items-center">
      <div className="space-y-1.5">
        <div className="flex flex-wrap items-center gap-2.5">
          <h2 className="text-xl font-semibold tracking-tight text-text-primary sm:text-2xl">
            Verification Dashboard
          </h2>
          <Badge variant="demo">DEMO DATA</Badge>
        </div>
        <p className="text-sm text-text-secondary">
          Monitor verification activity, generated properties, testing outcomes,
          and potential defects.
        </p>
      </div>

      <Link to="/verify" className="shrink-0">
        <Button variant="primary" size="md">
          <Plus className="h-4 w-4" />
          <span>New Verification</span>
          <ArrowRight className="h-4 w-4" />
        </Button>
      </Link>
    </section>
  );
}
