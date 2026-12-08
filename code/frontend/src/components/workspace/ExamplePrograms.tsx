import { Code2 } from 'lucide-react';
import type { PythonExample } from '../../data/pythonExamples';
import { Card } from '../common';

interface ExampleProgramsProps {
  examples: readonly PythonExample[];
  selectedExampleId: string | null;
  onSelectExample: (example: PythonExample) => void;
}

/**
 * Curated list of sample Python programs that load into the Monaco editor.
 */
export function ExamplePrograms({
  examples,
  selectedExampleId,
  onSelectExample,
}: ExampleProgramsProps) {
  return (
    <Card
      title="Sample Python Programs"
      subtitle="Select an unverified example to load into the editor"
    >
      <div className="space-y-2">
        {examples.map((example) => {
          const isSelected = example.id === selectedExampleId;
          return (
            <button
              key={example.id}
              type="button"
              onClick={() => onSelectExample(example)}
              className={`flex w-full items-start gap-3 rounded-xl border px-3.5 py-2.5 text-left transition-colors ${
                isSelected
                  ? 'border-accent-forest bg-accent-sage-soft/60'
                  : 'border-border-subtle bg-bg-base/50 hover:border-border-strong hover:bg-bg-elevated/60'
              }`}
            >
              <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-bg-surface text-accent-forest">
                <Code2 className="h-3.5 w-3.5" />
              </span>
              <div className="min-w-0">
                <p className="text-xs font-semibold text-text-primary">
                  {example.title}
                </p>
                <p className="mt-0.5 text-[11px] leading-snug text-text-secondary">
                  {example.description}
                </p>
              </div>
            </button>
          );
        })}
      </div>
    </Card>
  );
}
