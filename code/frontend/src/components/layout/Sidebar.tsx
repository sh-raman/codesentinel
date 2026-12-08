import { Shield, X } from 'lucide-react';
import { NavLink } from 'react-router-dom';
import { env } from '../../config/env';
import { NAV_ITEMS } from './navigation';

interface SidebarProps {
  onNavigate?: () => void;
  onClose?: () => void;
  showCloseButton?: boolean;
}

/**
 * Primary navigation sidebar with CodeSentinel AI branding,
 * route links, and a compact system status indicator.
 */
export function Sidebar({
  onNavigate,
  onClose,
  showCloseButton = false,
}: SidebarProps) {
  return (
    <aside className="bg-speckle-forest flex h-full w-68 flex-col justify-between border-r border-forest-border bg-forest-deep px-4 py-6 text-text-on-dark">
      <div className="space-y-8">
        {/* Brand Header */}
        <div className="flex items-start justify-between gap-2 px-2">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-forest-border bg-forest-surface text-accent-sage">
              <Shield className="h-5 w-5" />
            </div>
            <div>
              <span className="block text-base font-semibold tracking-tight text-text-on-dark">
                CodeSentinel AI
              </span>
              <span className="block text-[11px] leading-snug text-text-on-dark-muted">
                Autonomous AI Red-Team for Software Verification
              </span>
            </div>
          </div>

          {showCloseButton && onClose && (
            <button
              type="button"
              onClick={onClose}
              aria-label="Close navigation menu"
              className="rounded-full p-1.5 text-text-on-dark-muted transition-colors hover:bg-forest-elevated hover:text-text-on-dark"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>

        {/* Navigation Links */}
        <nav aria-label="Primary navigation" className="space-y-1.5">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === '/'}
                onClick={onNavigate}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-full border px-4 py-2.5 text-sm font-medium transition-colors duration-150 ${
                    isActive
                      ? 'border-forest-border bg-forest-elevated text-text-on-dark shadow-xs'
                      : 'border-transparent text-text-on-dark-muted hover:bg-forest-surface hover:text-text-on-dark'
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </nav>
      </div>

      {/* System Status Area */}
      <div className="rounded-2xl border border-forest-border bg-forest-surface/80 p-3.5 text-xs">
        <div className="flex items-center justify-between gap-2">
          <span className="font-medium text-text-on-dark">System Status</span>
          <span className="inline-flex items-center gap-1.5 text-[11px] text-accent-sage">
            <span className="h-2 w-2 rounded-full bg-accent-sage" />
            {env.useMockApi ? 'Mock Ready' : 'API Ready'}
          </span>
        </div>
        <p className="mt-1.5 text-[11px] leading-relaxed text-text-on-dark-muted">
          Target: Python Verification MVP
        </p>
      </div>
    </aside>
  );
}
