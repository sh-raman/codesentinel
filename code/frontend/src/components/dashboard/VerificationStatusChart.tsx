import { BarChart3 } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { StatusDistribution } from '../../types/dashboard';
import { Badge, Card, EmptyState } from '../common';

interface VerificationStatusChartProps {
  data: readonly StatusDistribution[];
}

/**
 * Recharts bar chart showing the distribution of demonstration verification runs.
 */
export function VerificationStatusChart({ data }: VerificationStatusChartProps) {
  return (
    <Card
      title="Verification Status Distribution"
      subtitle="Breakdown of demonstration runs by outcome"
      action={<Badge variant="demo">DEMO DATA</Badge>}
    >
      {data.length === 0 ? (
        <EmptyState
          icon={<BarChart3 className="h-5 w-5" />}
          title="No Chart Data Available"
          description="Status distribution will render once verification run data is available."
        />
      ) : (
        <div className="space-y-4">
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={[...data]}
                margin={{ top: 8, right: 12, left: -16, bottom: 4 }}
              >
                <CartesianGrid
                  strokeDasharray="3 3"
                  vertical={false}
                  stroke="#e2dccb"
                />
                <XAxis
                  dataKey="status"
                  tick={{ fill: '#43594b', fontSize: 12 }}
                  axisLine={{ stroke: '#c9c1ad' }}
                  tickLine={false}
                />
                <YAxis
                  allowDecimals={false}
                  tick={{ fill: '#43594b', fontSize: 12 }}
                  axisLine={false}
                  tickLine={false}
                />
                <Tooltip
                  cursor={{ fill: 'rgba(28, 69, 50, 0.06)' }}
                  contentStyle={{
                    backgroundColor: '#fcfaf5',
                    borderColor: '#c9c1ad',
                    borderRadius: '12px',
                    fontSize: '12px',
                    color: '#14261c',
                  }}
                />
                <Bar dataKey="count" name="Runs" radius={[8, 8, 0, 0]} maxBarSize={56}>
                  {data.map((entry) => (
                    <Cell key={entry.status} fill={entry.fill} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>

          <div className="flex flex-wrap items-center gap-4 border-t border-border-subtle pt-3 text-xs text-text-secondary">
            {data.map((entry) => (
              <div key={entry.status} className="flex items-center gap-2">
                <span
                  className="h-2.5 w-2.5 rounded-full"
                  style={{ backgroundColor: entry.fill }}
                />
                <span>
                  {entry.status}:{' '}
                  <strong className="font-semibold text-text-primary">
                    {entry.count}
                  </strong>
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </Card>
  );
}
