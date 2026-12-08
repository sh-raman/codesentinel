import { Play } from 'lucide-react';
import { Button } from '../common';

interface VerificationActionsProps {
  onRunVerification: () => void;
  isRunning?: boolean;
  isMockMode?: boolean;
}

/**
 * Primary Run Verification action bar for both mock simulation and live backend modes.
 */
export function VerificationActions({
  onRunVerification,
  isRunning = false,
  isMockMode = true,
}: VerificationActionsProps) {
  const titleText = isRunning
    ? isMockMode
      ? 'Mock workflow simulation in progress'
      : 'Running verification on backend...'
    : 'Ready to run verification workflow?';

  const descriptionText = isMockMode
    ? 'Validates required inputs, prepares a typed request, and runs the simulated seven-stage pipeline in mock mode.'
    : 'Validates inputs and submits Python source code to the CodeSentinel verification backend.';

  const buttonText = isRunning
    ? isMockMode
      ? 'Simulation Running...'
      : 'Verifying...'
    : 'Run Verification';

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-border-subtle bg-bg-surface px-5 py-4 shadow-xs">
        <div className="space-y-0.5">
          <p className="text-sm font-semibold text-text-primary">{titleText}</p>
          <p className="text-xs text-text-secondary">{descriptionText}</p>
        </div>

        <Button
          variant="primary"
          size="lg"
          onClick={onRunVerification}
          disabled={isRunning}
        >
          <Play className="h-4 w-4" />
          <span>{buttonText}</span>
        </Button>
      </div>
    </div>
  );
}
