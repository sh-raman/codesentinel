import { FileCode2, Trash2 } from 'lucide-react';
import { Button } from '../common';

interface EditorToolbarProps {
  hasCode: boolean;
  confirmingClear: boolean;
  onLoadExample: () => void;
  onRequestClear: () => void;
  onConfirmClear: () => void;
  onCancelClear: () => void;
}

/**
 * Toolbar above the Python editor for loading a sample program
 * or clearing editor content with confirmation when non-empty.
 */
export function EditorToolbar({
  hasCode,
  confirmingClear,
  onLoadExample,
  onRequestClear,
  onConfirmClear,
  onCancelClear,
}: EditorToolbarProps) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border-subtle bg-bg-surface px-4 py-2.5">
      <div className="flex items-center gap-2 text-xs font-medium text-text-secondary">
        <FileCode2 className="h-4 w-4 text-accent-forest" />
        <span>Python Source Editor</span>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <Button variant="secondary" size="sm" onClick={onLoadExample}>
          <FileCode2 className="h-3.5 w-3.5" />
          <span>Load Example</span>
        </Button>

        {!confirmingClear ? (
          <Button
            variant="ghost"
            size="sm"
            onClick={onRequestClear}
            disabled={!hasCode}
          >
            <Trash2 className="h-3.5 w-3.5" />
            <span>Clear</span>
          </Button>
        ) : (
          <div className="flex items-center gap-1.5 rounded-full border border-status-danger/30 bg-status-danger/10 px-2.5 py-1 text-xs">
            <span className="font-medium text-status-danger">Clear code?</span>
            <Button variant="danger" size="sm" onClick={onConfirmClear}>
              Confirm
            </Button>
            <Button variant="ghost" size="sm" onClick={onCancelClear}>
              Cancel
            </Button>
          </div>
        )}
      </div>
    </div>
  );
}
