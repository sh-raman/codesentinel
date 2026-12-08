import { lazy, Suspense } from 'react';
import { AlertCircle } from 'lucide-react';

const MonacoEditor = lazy(() => import('@monaco-editor/react'));

interface PythonEditorProps {
  value: string;
  onChange: (value: string) => void;
  error?: string;
}

const EDITOR_OPTIONS = {
  tabSize: 4,
  insertSpaces: true,
  wordWrap: 'on' as const,
  lineNumbers: 'on' as const,
  minimap: { enabled: false },
  automaticLayout: true,
  fontSize: 13,
  fontFamily:
    '"JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace',
  scrollBeyondLastLine: false,
  padding: { top: 14, bottom: 14 },
};

/**
 * Lazy-loaded Monaco Editor configured for Python source code editing.
 */
export function PythonEditor({ value, onChange, error }: PythonEditorProps) {
  return (
    <div className="space-y-1.5">
      <div
        className={`overflow-hidden rounded-2xl border bg-[#1e1e1e] shadow-xs ${
          error ? 'border-status-danger' : 'border-forest-border'
        }`}
      >
        <Suspense
          fallback={
            <div className="flex h-[380px] items-center justify-center bg-forest-deep text-xs text-text-on-dark-muted">
              Loading Python editor...
            </div>
          }
        >
          <MonacoEditor
            height="380px"
            language="python"
            theme="vs-dark"
            value={value}
            onChange={(nextValue) => onChange(nextValue ?? '')}
            options={EDITOR_OPTIONS}
          />
        </Suspense>
      </div>

      {error && (
        <p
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
