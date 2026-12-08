import { History } from 'lucide-react';
import { Badge, Card, EmptyState } from '../components/common';

/**
 * Placeholder Project History page for Phase 2.
 * Verification run history table and filtering will be implemented in Phase 8.
 */
export function HistoryPage() {
  return (
    <div className="space-y-6">
      <Card
        title="Project History"
        subtitle="Archive of previous Python verification runs and generated reports"
        action={<Badge variant="info">Phase 8 Pending</Badge>}
      >
        <EmptyState
          icon={<History className="h-5 w-5" />}
          title="Verification History Coming in Phase 8"
          description="The run history table, status filtering, and report inspection links will be implemented in Phase 8."
        />
      </Card>
    </div>
  );
}
