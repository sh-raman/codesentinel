import { ArrowDown, ArrowRight } from 'lucide-react';
import { WORKFLOW_STEPS } from './overviewData';

/**
 * Six-step visual verification workflow.
 * Displays as a connected grid on desktop/tablet and a vertical sequence on mobile.
 */
export function WorkflowSection() {
  return (
    <section className="space-y-6">
      <div className="max-w-2xl space-y-2">
        <p className="text-xs font-semibold tracking-[0.16em] text-accent-sage uppercase">
          Verification Workflow
        </p>
        <h2 className="text-2xl font-semibold tracking-tight text-text-primary sm:text-3xl">
          Six-stage verification pipeline
        </h2>
        <p className="text-sm text-text-secondary">
          Intended end-to-end flow from Python source submission to structured
          defect reporting.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
        {WORKFLOW_STEPS.map((item, index) => {
          const Icon = item.icon;
          const isLast = index === WORKFLOW_STEPS.length - 1;

          return (
            <div key={item.step} className="relative flex flex-col">
              <div className="flex h-full flex-col justify-between rounded-2xl border border-border-subtle bg-bg-surface p-5 shadow-xs transition-colors duration-150 hover:border-border-strong">
                <div className="space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-forest-deep text-xs font-semibold text-text-on-dark">
                      0{item.step}
                    </span>
                    <span className="flex h-9 w-9 items-center justify-center rounded-full bg-bg-elevated text-accent-forest">
                      <Icon className="h-4 w-4" />
                    </span>
                  </div>

                  <div>
                    <h3 className="text-sm font-semibold text-text-primary">
                      {item.title}
                    </h3>
                    <p className="mt-1 text-xs leading-relaxed text-text-secondary">
                      {item.description}
                    </p>
                  </div>
                </div>

                {!isLast && (
                  <div className="mt-4 flex items-center justify-end text-accent-sage">
                    <span className="hidden items-center gap-1 text-[11px] font-medium md:inline-flex">
                      Next stage
                      <ArrowRight className="h-3.5 w-3.5" />
                    </span>
                    <span className="inline-flex items-center gap-1 text-[11px] font-medium md:hidden">
                      Next stage
                      <ArrowDown className="h-3.5 w-3.5" />
                    </span>
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
