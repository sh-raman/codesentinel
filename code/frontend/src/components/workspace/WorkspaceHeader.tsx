import { Badge } from '../common';

/**
 * Workspace page header with Python-only indicator.
 */
export function WorkspaceHeader() {
  return (
    <section className="flex flex-col justify-between gap-3 rounded-2xl border border-border-subtle bg-bg-surface p-6 shadow-xs sm:flex-row sm:items-center">
      <div className="space-y-1">
        <div className="flex flex-wrap items-center gap-2.5">
          <h2 className="text-xl font-semibold tracking-tight text-text-primary sm:text-2xl">
            New Verification
          </h2>
          <Badge variant="info">PYTHON ONLY</Badge>
        </div>
        <p className="text-sm text-text-secondary">
          Submit a Python program to begin exploring semantic property
          generation and property-based testing.
        </p>
      </div>
    </section>
  );
}
