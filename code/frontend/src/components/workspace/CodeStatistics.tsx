import type { CodeStatisticsData } from '../../utils/codeStats';
import { Badge, Card } from '../common';

interface CodeStatisticsProps {
  projectName: string;
  stats: CodeStatisticsData;
}

/**
 * Displays live, deterministic statistics for the Python code in the editor.
 */
export function CodeStatistics({ projectName, stats }: CodeStatisticsProps) {
  const rows = [
    { label: 'Total Lines', value: stats.totalLines },
    { label: 'Non-Empty Lines', value: stats.nonEmptyLines },
    { label: 'Tokens (whitespace)', value: stats.tokenCount },
    { label: 'Characters', value: stats.characterCount },
  ];

  return (
    <Card
      title="Code Information"
      subtitle="Live metrics from current editor content"
      action={<Badge variant="info">Python</Badge>}
    >
      <div className="space-y-3 text-xs">
        <div className="flex items-center justify-between gap-2 border-b border-border-subtle pb-2.5">
          <span className="text-text-secondary">Target Name</span>
          <span className="max-w-[180px] truncate font-medium text-text-primary">
            {projectName.trim() || 'Untitled'}
          </span>
        </div>

        <dl className="grid grid-cols-2 gap-3">
          {rows.map((row) => (
            <div
              key={row.label}
              className="rounded-xl border border-border-subtle bg-bg-base/70 px-3 py-2.5"
            >
              <dt className="text-[11px] text-text-secondary">{row.label}</dt>
              <dd className="mt-0.5 font-mono text-base font-semibold text-text-primary">
                {row.value}
              </dd>
            </div>
          ))}
        </dl>
      </div>
    </Card>
  );
}
