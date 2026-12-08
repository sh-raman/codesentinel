import { Activity } from 'lucide-react';
import type { ActivityRecord } from '../../types/dashboard';
import { Badge, Card, EmptyState } from '../common';
import { getStatusDisplay } from './statusBadge';

interface RecentActivityProps {
  records: readonly ActivityRecord[];
}

/**
 * Displays recent demonstration verification runs in a responsive table (desktop/tablet)
 * and stacked cards (mobile), with a clean empty state when no records exist.
 */
export function RecentActivity({ records }: RecentActivityProps) {
  return (
    <Card
      title="Recent Verification Activity"
      subtitle="Illustrative Python verification runs (non-interactive demo records)"
      action={<Badge variant="demo">DEMO DATA</Badge>}
    >
      {records.length === 0 ? (
        <EmptyState
          icon={<Activity className="h-5 w-5" />}
          title="No Verification Runs Yet"
          description="Verification activity will appear here once Python programs are submitted."
        />
      ) : (
        <>
          {/* Desktop & Tablet Table */}
          <div className="hidden overflow-x-auto md:block">
            <table className="w-full border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-border-subtle text-xs font-semibold text-text-secondary">
                  <th className="py-3 pr-4">Program Name</th>
                  <th className="px-3 py-3">Language</th>
                  <th className="px-3 py-3">Verification Date</th>
                  <th className="px-3 py-3">Status</th>
                  <th className="px-3 py-3 text-right">Properties (Val / Gen)</th>
                  <th className="px-3 py-3 text-right">Potential Defects</th>
                  <th className="py-3 pl-3 text-right">Record</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle/70">
                {records.map((record) => {
                  const statusDisplay = getStatusDisplay(record.status);
                  return (
                    <tr
                      key={record.id}
                      className="transition-colors hover:bg-bg-elevated/45"
                    >
                      <td className="py-3 pr-4 font-mono text-xs font-medium text-text-primary">
                        {record.programName}
                      </td>
                      <td className="px-3 py-3 text-xs capitalize text-text-secondary">
                        {record.language}
                      </td>
                      <td className="px-3 py-3 text-xs text-text-secondary">
                        {record.date}
                      </td>
                      <td className="px-3 py-3">
                        <Badge variant={statusDisplay.variant}>
                          {statusDisplay.label}
                        </Badge>
                      </td>
                      <td className="px-3 py-3 text-right font-mono text-xs text-text-primary">
                        {record.propertiesValidated} / {record.propertiesGenerated}
                      </td>
                      <td className="px-3 py-3 text-right font-mono text-xs text-text-primary">
                        {record.potentialDefects}
                      </td>
                      <td className="py-3 pl-3 text-right">
                        <span className="text-[11px] font-medium text-text-muted">
                          Demo Record
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Mobile Stacked Cards */}
          <div className="space-y-3 md:hidden">
            {records.map((record) => {
              const statusDisplay = getStatusDisplay(record.status);
              return (
                <div
                  key={record.id}
                  className="rounded-xl border border-border-subtle bg-bg-base/60 p-4 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-medium text-text-primary">
                      {record.programName}
                    </span>
                    <Badge variant={statusDisplay.variant}>
                      {statusDisplay.label}
                    </Badge>
                  </div>
                  <div className="mt-2.5 grid grid-cols-2 gap-y-1.5 text-text-secondary">
                    <span>Date: {record.date}</span>
                    <span className="text-right capitalize">
                      {record.language}
                    </span>
                    <span>
                      Properties: {record.propertiesValidated} /{' '}
                      {record.propertiesGenerated}
                    </span>
                    <span className="text-right">
                      Defects: {record.potentialDefects}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </>
      )}
    </Card>
  );
}
