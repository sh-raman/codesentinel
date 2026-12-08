import { Check, Info } from 'lucide-react';
import { Card } from '../common';

const RESEARCH_CONCEPTS = [
  {
    title: 'Python Program Analysis',
    detail: 'Inspects source syntax and AST structure to understand program intent.',
  },
  {
    title: 'Candidate Semantic Property Generation',
    detail: 'Proposes invariant rules using an LLM — treated as unverified hypotheses.',
  },
  {
    title: 'Property Validation',
    detail: 'Evaluates candidate properties before use to filter out over- or under-constrained rules.',
  },
  {
    title: 'Property-Based Testing',
    detail: 'Tests experimentally validated properties across diverse generated inputs.',
  },
  {
    title: 'Potential Defect Discovery',
    detail: 'Surfaces failing cases and counterexamples that fixed unit tests may miss.',
  },
] as const;

/**
 * Explains the research problem and the distinction between
 * candidate properties and experimentally validated properties.
 */
export function ResearchObjectiveSection() {
  return (
    <section className="grid gap-6 lg:grid-cols-12">
      <div className="space-y-4 lg:col-span-6">
        <p className="text-xs font-semibold tracking-[0.16em] text-accent-sage uppercase">
          Research Objective
        </p>
        <h2 className="text-2xl leading-snug font-semibold tracking-tight text-text-primary sm:text-3xl">
          From code understanding to testable properties.
        </h2>
        <p className="text-sm leading-relaxed text-text-secondary sm:text-base">
          Conventional software tests usually depend on example cases written
          by developers, which can overlook edge cases and subtle logical
          mistakes. This project investigates whether a Large Language Model can
          propose semantic properties for Python functions and whether those
          properties can be validated and used in property-based testing.
        </p>

        <div className="flex items-start gap-3 rounded-2xl border border-border-subtle bg-bg-surface p-4 text-xs leading-relaxed text-text-secondary">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-accent-forest" />
          <p>
            <strong className="font-semibold text-text-primary">
              Candidate vs. Validated Properties:
            </strong>{' '}
            An LLM-generated property is never assumed to be correct by default.
            Candidate properties must pass structural and experimental
            validation checks before being used to evaluate target code.
          </p>
        </div>
      </div>

      <div className="lg:col-span-6">
        <Card
          title="Core Research Stages"
          subtitle="Conceptual pipeline under investigation"
        >
          <ul className="space-y-3">
            {RESEARCH_CONCEPTS.map((concept) => (
              <li key={concept.title} className="flex items-start gap-3">
                <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-accent-sage-soft text-accent-forest">
                  <Check className="h-3 w-3" />
                </span>
                <div>
                  <p className="text-sm font-medium text-text-primary">
                    {concept.title}
                  </p>
                  <p className="text-xs leading-relaxed text-text-secondary">
                    {concept.detail}
                  </p>
                </div>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </section>
  );
}
