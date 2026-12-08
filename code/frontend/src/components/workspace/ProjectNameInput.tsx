import { AlertCircle } from 'lucide-react';

interface ProjectNameInputProps {
  value: string;
  onChange: (value: string) => void;
  error?: string;
}

/**
 * Controlled project or function name input with accessible validation error display.
 */
export function ProjectNameInput({
  value,
  onChange,
  error,
}: ProjectNameInputProps) {
  const inputId = 'workspace-project-name';
  const errorId = 'workspace-project-name-error';

  return (
    <div className="space-y-1.5">
      <label
        htmlFor={inputId}
        className="block text-xs font-semibold tracking-wide text-text-primary uppercase"
      >
        Project / Function Name <span className="text-status-danger">*</span>
      </label>
      <input
        id={inputId}
        type="text"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder="e.g. Binary Search Implementation"
        aria-invalid={Boolean(error)}
        aria-describedby={error ? errorId : undefined}
        className={`w-full rounded-xl border bg-bg-surface px-4 py-2.5 text-sm text-text-primary placeholder:text-text-muted transition-colors focus:outline-none focus:ring-2 ${
          error
            ? 'border-status-danger focus:ring-status-danger/25'
            : 'border-border-strong focus:border-accent-forest focus:ring-accent-forest/20'
        }`}
      />
      {error && (
        <p
          id={errorId}
          role="alert"
          className="flex items-center gap-1.5 text-xs text-status-danger"
        >
          <AlertCircle className="h-3.5 w-3.5 shrink-0" />
          <span>{error}</span>
        </p>
      )}
    </div>
  );
}
