import { ArrowRight, BarChart3, Shield } from 'lucide-react';
import { Link } from 'react-router-dom';
import { Button } from '../common';

/**
 * Hero section introducing CodeSentinel AI, its research prototype scope,
 * and primary navigation actions to Verification and Dashboard.
 */
export function HeroSection() {
  return (
    <section className="bg-speckle-forest relative overflow-hidden rounded-3xl border border-forest-border bg-forest-deep px-6 py-10 text-text-on-dark shadow-sm sm:px-10 sm:py-14 lg:px-14 lg:py-16">
      {/* Subtle restrained green-to-ivory bottom edge transition */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 bottom-0 h-24 bg-gradient-to-t from-forest-surface/70 to-transparent"
      />

      <div className="relative max-w-3xl space-y-6">
        <div className="flex flex-wrap items-center gap-3">
          <span className="inline-flex items-center gap-2 rounded-full border border-forest-border bg-forest-surface px-3.5 py-1 text-xs font-medium text-accent-sage">
            <Shield className="h-3.5 w-3.5" />
            CodeSentinel AI
          </span>
          <span className="inline-flex items-center rounded-full border border-forest-border/80 bg-forest-elevated/60 px-3 py-1 text-xs font-medium text-text-on-dark-muted">
            Research Prototype · Python Only
          </span>
        </div>

        <p className="text-xs font-semibold tracking-[0.18em] text-accent-sage uppercase">
          AUTONOMOUS SOFTWARE VERIFICATION
        </p>

        <h2 className="text-3xl leading-[1.15] font-semibold tracking-tight text-text-on-dark sm:text-4xl lg:text-5xl">
          Discover what your code promises. Verify what it actually does.
        </h2>

        <p className="max-w-2xl text-base leading-relaxed text-text-on-dark-muted sm:text-lg">
          An experimental AI-assisted software verification platform that
          explores semantic property generation and property-based testing to
          identify potential defects in Python programs.
        </p>

        <div className="flex flex-wrap items-center gap-3 pt-2">
          <Link to="/verify">
            <Button
              variant="secondary"
              size="lg"
              className="border-transparent bg-bg-base text-text-primary hover:bg-bg-elevated"
            >
              <span>Start Verification</span>
              <ArrowRight className="h-4 w-4" />
            </Button>
          </Link>

          <Link to="/dashboard">
            <Button
              variant="ghost"
              size="lg"
              className="border border-forest-border bg-forest-surface/70 text-text-on-dark hover:bg-forest-elevated hover:text-text-on-dark"
            >
              <BarChart3 className="h-4 w-4" />
              <span>Explore Dashboard</span>
            </Button>
          </Link>
        </div>
      </div>
    </section>
  );
}
