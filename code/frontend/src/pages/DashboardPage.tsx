import {
  DashboardHeader,
  MetricsGrid,
  RecentActivity,
  RecentPrograms,
  VerificationStatusChart,
} from '../components/dashboard';
import {
  MOCK_ACTIVITY_RECORDS,
  MOCK_DASHBOARD_METRICS,
  MOCK_RECENT_PROGRAMS,
  MOCK_STATUS_DISTRIBUTION,
} from '../data/dashboardData';

/**
 * Dashboard page providing an overview of demonstration verification activity,
 * derived summary metrics, status distribution chart, and recent example programs.
 */
export function DashboardPage() {
  return (
    <div className="space-y-6 pb-4">
      <DashboardHeader />
      <MetricsGrid metrics={MOCK_DASHBOARD_METRICS} />
      <RecentActivity records={MOCK_ACTIVITY_RECORDS} />
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="lg:col-span-5">
          <VerificationStatusChart data={MOCK_STATUS_DISTRIBUTION} />
        </div>
        <div className="lg:col-span-7">
          <RecentPrograms programs={MOCK_RECENT_PROGRAMS} />
        </div>
      </div>
    </div>
  );
}
