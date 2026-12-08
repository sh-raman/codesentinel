import {
  VERIFICATION_STAGE_DEFINITIONS,
  createInitialPipelineStages,
} from '../data/verificationStages.ts';
import type { PipelineStage } from '../types/verification';

export interface MockSimulationCallbacks {
  onPreparing: (stages: PipelineStage[]) => void;
  onStagesUpdate: (stages: PipelineStage[]) => void;
  onComplete: (stages: PipelineStage[]) => void;
  onFail: (stages: PipelineStage[], errorMessage: string) => void;
}

export interface MockSimulationOptions {
  /**
   * Optional test-only index (0-6) to deterministically simulate a stage failure.
   * Never triggered randomly.
   */
  simulateFailureAtStageIndex?: number;
}

/**
 * Calculates overall percentage progress directly from completed stages.
 */
export function calculateWorkflowProgress(
  stages: readonly PipelineStage[],
): number {
  if (stages.length === 0) return 0;
  const completedCount = stages.filter((s) => s.status === 'completed').length;
  return Math.round((completedCount / stages.length) * 100);
}

/**
 * Runs a deterministic, timer-driven 7-stage visual simulation (~12 seconds).
 * Returns a cleanup function that cancels all scheduled timers.
 */
export function startMockWorkflowSimulation(
  callbacks: MockSimulationCallbacks,
  options: MockSimulationOptions = {},
): () => void {
  let cancelled = false;
  let activeTimer: ReturnType<typeof setTimeout> | null = null;

  const stages = createInitialPipelineStages();
  callbacks.onPreparing(stages.map((s) => ({ ...s })));

  const clearTimer = () => {
    if (activeTimer !== null) {
      clearTimeout(activeTimer);
      activeTimer = null;
    }
  };

  const advanceStage = (index: number) => {
    if (cancelled) return;

    if (index >= VERIFICATION_STAGE_DEFINITIONS.length) {
      callbacks.onComplete(stages.map((s) => ({ ...s })));
      return;
    }

    const stageDef = VERIFICATION_STAGE_DEFINITIONS[index];
    stages[index] = {
      ...stages[index],
      status: 'running',
    };
    callbacks.onStagesUpdate(stages.map((s) => ({ ...s })));

    activeTimer = setTimeout(() => {
      if (cancelled) return;

      if (
        options.simulateFailureAtStageIndex !== undefined &&
        options.simulateFailureAtStageIndex === index
      ) {
        stages[index] = {
          ...stages[index],
          status: 'failed',
        };
        for (let i = index + 1; i < stages.length; i += 1) {
          stages[i] = {
            ...stages[i],
            status: 'skipped',
          };
        }
        callbacks.onFail(
          stages.map((s) => ({ ...s })),
          `Simulated workflow stopped at stage "${stageDef.label}" (test-only failure state).`,
        );
        return;
      }

      stages[index] = {
        ...stages[index],
        status: 'completed',
      };
      callbacks.onStagesUpdate(stages.map((s) => ({ ...s })));
      advanceStage(index + 1);
    }, stageDef.durationMs);
  };

  // Brief preparing pause before Stage 1 begins
  activeTimer = setTimeout(() => {
    advanceStage(0);
  }, 350);

  return () => {
    cancelled = true;
    clearTimer();
  };
}
