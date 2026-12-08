import { Menu } from 'lucide-react';
import { useLocation } from 'react-router-dom';
import { env } from '../../config/env';
import { Badge } from '../common';
import { NAV_ITEMS } from './navigation';

interface HeaderProps {
  onOpenMobileMenu: () => void;
}

/**
 * Top application header displaying current page title,
 * navigation context, mobile menu trigger, and active mode badge.
 */
export function Header({ onOpenMobileMenu }: HeaderProps) {
  const { pathname } = useLocation();
  const currentRoute =
    NAV_ITEMS.find((item) =>
      item.to === '/' ? pathname === '/' : pathname.startsWith(item.to),
    ) ?? NAV_ITEMS[0];

  return (
    <header className="sticky top-0 z-20 flex h-16 shrink-0 items-center justify-between gap-4 border-b border-border-subtle bg-bg-surface/95 px-4 sm:px-6 lg:px-8">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          className="inline-flex h-9 w-9 items-center justify-center rounded-full border border-border-subtle bg-bg-base text-text-primary transition-colors hover:bg-bg-elevated md:hidden"
        >
          <Menu className="h-4 w-4" />
        </button>

        <div className="min-w-0">
          <h1 className="truncate text-base font-semibold tracking-tight text-text-primary sm:text-lg">
            {currentRoute.title}
          </h1>
          <p className="truncate text-xs text-text-secondary">
            {currentRoute.context}
          </p>
        </div>
      </div>

      {env.useMockApi && (
        <Badge variant="demo" className="shrink-0">
          MOCK MODE
        </Badge>
      )}
    </header>
  );
}
