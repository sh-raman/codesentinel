import {
  Compass,
  History,
  LayoutDashboard,
  ShieldCheck,
  type LucideIcon,
} from 'lucide-react';

export interface NavItem {
  to: string;
  label: string;
  title: string;
  context: string;
  icon: LucideIcon;
}

export const NAV_ITEMS: readonly NavItem[] = [
  {
    to: '/',
    label: 'Overview',
    title: 'Overview',
    context: 'Research objective & verification pipeline',
    icon: Compass,
  },
  {
    to: '/dashboard',
    label: 'Dashboard',
    title: 'Dashboard',
    context: 'Verification activity & summary metrics',
    icon: LayoutDashboard,
  },
  {
    to: '/verify',
    label: 'New Verification',
    title: 'New Verification',
    context: 'Python code submission & property verification',
    icon: ShieldCheck,
  },
  {
    to: '/history',
    label: 'Project History',
    title: 'Project History',
    context: 'Previous verification runs & reports',
    icon: History,
  },
] as const;
