import { ArrowRight } from 'lucide-react';
import { Link } from 'react-router-dom';
import { Button } from '../common';

/**
 * Closing call-to-action banner directing users to the verification workspace.
 */
export function FinalCtaSection() {
  return (
    <section className="bg-speckle-forest rounded-3xl border border-forest-border bg-forest-deep px-6 py-10 text-text-on-dark sm:px-10 sm:py-12">
      <div className="flex flex-col items-start justify-between gap-6 md:flex-row md:items-center">
        <div className="max-w-xl space-y-2">
          <h2 className="text-2xl font-semibold tracking-tight text-text-on-dark sm:text-3xl">
            Ready to examine your Python code?
          </h2>
          <p className="text-sm leading-relaxed text-text-on-dark-muted sm:text-base">
            Start a verification workflow and explore how semantic properties
            can support software testing.
          </p>
        </div>

        <Link to="/verify" className="shrink-0">
          <Button
            variant="secondary"
            size="lg"
            className="border-transparent bg-bg-base text-text-primary hover:bg-bg-elevated"
          >
            <span>Start New Verification</span>
            <ArrowRight className="h-4 w-4" />
          </Button>
        </Link>
      </div>
    </section>
  );
}
