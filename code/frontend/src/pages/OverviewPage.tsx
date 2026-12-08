import {
  CapabilitiesSection,
  FinalCtaSection,
  HeroSection,
  ResearchObjectiveSection,
  WorkflowSection,
} from '../components/overview';

/**
 * Landing / Overview page — the first screen visible when the application loads.
 *
 * Composed of five modular sections:
 *   A. HeroSection          — Branding, tagline, research-status badge, CTAs
 *   B. ResearchObjectiveSection — Problem statement, candidate vs. validated distinction
 *   C. WorkflowSection      — Six-stage verification pipeline
 *   D. CapabilitiesSection   — Platform capability cards
 *   E. FinalCtaSection       — Closing CTA banner
 */
export function OverviewPage() {
  return (
    <div className="space-y-12 pb-4 lg:space-y-16">
      <HeroSection />
      <ResearchObjectiveSection />
      <WorkflowSection />
      <CapabilitiesSection />
      <FinalCtaSection />
    </div>
  );
}
