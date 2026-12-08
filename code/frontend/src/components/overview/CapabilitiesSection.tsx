import { Card } from '../common';
import { PLATFORM_CAPABILITIES } from './overviewData';

/**
 * Restrained grid of intended CodeSentinel AI platform capabilities.
 */
export function CapabilitiesSection() {
  return (
    <section className="space-y-6">
      <div className="max-w-2xl space-y-2">
        <p className="text-xs font-semibold tracking-[0.16em] text-accent-sage uppercase">
          Platform Capabilities
        </p>
        <h2 className="text-2xl font-semibold tracking-tight text-text-primary sm:text-3xl">
          Designed for structured Python verification
        </h2>
        <p className="text-sm text-text-secondary">
          Core capabilities planned across the CodeSentinel AI workspace and
          verification backend.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {PLATFORM_CAPABILITIES.map((capability) => {
          const Icon = capability.icon;
          return (
            <Card
              key={capability.title}
              className="transition-colors duration-150 hover:border-border-strong"
            >
              <div className="space-y-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-full bg-accent-sage-soft text-accent-forest">
                  <Icon className="h-4 w-4" />
                </div>
                <div>
                  <h3 className="text-sm font-semibold text-text-primary">
                    {capability.title}
                  </h3>
                  <p className="mt-1.5 text-xs leading-relaxed text-text-secondary">
                    {capability.description}
                  </p>
                </div>
              </div>
            </Card>
          );
        })}
      </div>
    </section>
  );
}
