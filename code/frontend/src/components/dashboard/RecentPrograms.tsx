import { ArrowRight, FileCode2 } from 'lucide-react';
import { Link } from 'react-router-dom';
import type { RecentProgram } from '../../types/dashboard';
import { Badge, Button, Card, EmptyState } from '../common';
import { getStatusDisplay } from './statusBadge';

interface RecentProgramsProps {
  programs: readonly RecentProgram[];
}

/**
 * Displays recently submitted example Python programs with a link to /history.
 */
export function RecentPrograms({ programs }: RecentProgramsProps) {
  return (
    <Card
      title="Recent Submitted Programs"
      subtitle="Example Python targets in the demonstration dataset"
      action={
        <div className="flex items-center gap-2">
          <Badge variant="demo">DEMO DATA</Badge>
          <Link to="/history">
            <Button variant="secondary" size="sm">
              <span>View All History</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </Link>
        </div>
      }
    >
      {programs.length === 0 ? (
        <EmptyState
          icon={<FileCode2 className="h-5 w-5" />}
          title="No Submitted Programs"
          description="Example or submitted Python programs will appear here."
        />
      ) : (
        <div className="space-y-3">
          {programs.map((prog) => {
            const statusDisplay = getStatusDisplay(prog.status);
            return (
              <div
                key={prog.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border-subtle bg-bg-base/60 px-4 py-3"
              >
                <div className="flex min-w-0 items-center gap-3">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-bg-elevated text-accent-forest">
                    <FileCode2 className="h-4 w-4" />
                  </span>
                  <div className="min-w-0">
                    <p className="truncate font-mono text-xs font-medium text-text-primary">
                      {prog.filename}
                    </p>
                    <p className="truncate text-xs text-text-secondary">
                      <code className="text-[11px]">def {prog.functionName}()</code> ·{' '}
                      {prog.candidateProperties} candidate properties
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-3">
                  <span className="text-[11px] text-text-muted">
                    {prog.submittedAt.slice(0, 10)}
                  </span>
                  <Badge variant={statusDisplay.variant}>
                    {statusDisplay.label}
                  </Badge>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </Card>
  );
}
