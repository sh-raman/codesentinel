import { useMemo, useState } from 'react';
import {
  VerificationProgress,
  VerificationReportPanel,
} from '../components/verification';
import {
  CodeStatistics,
  EditorToolbar,
  ExamplePrograms,
  ProjectNameInput,
  PythonEditor,
  VerificationActions,
  WorkspaceHeader,
} from '../components/workspace';
import { PYTHON_EXAMPLES, type PythonExample } from '../data/pythonExamples';
import {
  isWorkflowBusy,
  useVerificationWorkflow,
} from '../hooks/useVerificationWorkflow';
import { prepareVerificationRequest } from '../services/verificationService';
import {
  computeCodeStats,
  validateWorkspaceInput,
} from '../utils/codeStats';

interface ValidationErrors {
  projectNameError?: string;
  sourceCodeError?: string;
}

/**
 * Python Verification Workspace (/verify).
 * Owns workspace input state, validation, and integrates the 7-stage workflow
 * in either mock simulation mode or live FastAPI backend mode.
 */
export function VerificationPage() {
  const [projectName, setProjectName] = useState('');
  const [sourceCode, setSourceCode] = useState('');
  const [selectedExampleId, setSelectedExampleId] = useState<string | null>(
    null,
  );
  const [confirmingClear, setConfirmingClear] = useState(false);
  const [validationErrors, setValidationErrors] = useState<ValidationErrors>(
    {},
  );

  const workflow = useVerificationWorkflow();
  const isWorkflowActive = isWorkflowBusy(workflow.lifecycleStatus);

  const stats = useMemo(() => computeCodeStats(sourceCode), [sourceCode]);

  const loadExample = (example: PythonExample) => {
    setSourceCode(example.code);
    setProjectName(example.suggestedProjectName);
    setSelectedExampleId(example.id);
    setConfirmingClear(false);
    setValidationErrors({});
  };

  const handleLoadDefaultExample = () => {
    const target =
      PYTHON_EXAMPLES.find((ex) => ex.id === selectedExampleId) ??
      PYTHON_EXAMPLES[0];
    if (target) {
      loadExample(target);
    }
  };

  const handleProjectNameChange = (value: string) => {
    setProjectName(value);
    if (validationErrors.projectNameError && value.trim().length > 0) {
      setValidationErrors((prev) => ({ ...prev, projectNameError: undefined }));
    }
  };

  const handleSourceCodeChange = (value: string) => {
    setSourceCode(value);
    setConfirmingClear(false);
    if (validationErrors.sourceCodeError && value.trim().length > 0) {
      setValidationErrors((prev) => ({ ...prev, sourceCodeError: undefined }));
    }
  };

  const handleConfirmClear = () => {
    setSourceCode('');
    setSelectedExampleId(null);
    setConfirmingClear(false);
  };

  const handleRunVerification = () => {
    if (isWorkflowActive) return;

    const validation = validateWorkspaceInput(projectName, sourceCode);
    if (!validation.isValid) {
      setValidationErrors({
        projectNameError: validation.projectNameError,
        sourceCodeError: validation.sourceCodeError,
      });
      return;
    }

    setValidationErrors({});
    const request = prepareVerificationRequest(projectName, sourceCode);
    workflow.startWorkflow(request);
  };

  return (
    <div className="space-y-6 pb-4">
      <WorkspaceHeader />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left Column — Project Info, Monaco Editor, Run Action & Pipeline */}
        <div className="space-y-4 lg:col-span-8">
          <ProjectNameInput
            value={projectName}
            onChange={handleProjectNameChange}
            error={validationErrors.projectNameError}
          />

          <EditorToolbar
            hasCode={sourceCode.length > 0}
            confirmingClear={confirmingClear}
            onLoadExample={handleLoadDefaultExample}
            onRequestClear={() => setConfirmingClear(true)}
            onConfirmClear={handleConfirmClear}
            onCancelClear={() => setConfirmingClear(false)}
          />

          <PythonEditor
            value={sourceCode}
            onChange={handleSourceCodeChange}
            error={validationErrors.sourceCodeError}
          />

          <VerificationActions
            onRunVerification={handleRunVerification}
            isRunning={isWorkflowActive}
            isMockMode={workflow.isMockMode}
          />

          {workflow.lifecycleStatus !== 'idle' && (
            <VerificationProgress
              lifecycleStatus={workflow.lifecycleStatus}
              stages={workflow.stages}
              activeRequest={workflow.activeRequest}
              activeStage={workflow.activeStage}
              progress={workflow.progress}
              errorMessage={workflow.errorMessage}
              isMockMode={workflow.isMockMode}
              report={workflow.report}
              onRetry={workflow.retryWorkflow}
              onCancel={workflow.cancelWorkflow}
              onReset={workflow.resetWorkflow}
            />
          )}

          {!workflow.isMockMode && workflow.report && (
            <VerificationReportPanel report={workflow.report} />
          )}
        </div>

        {/* Right Column — Code Statistics & Sample Programs */}
        <div className="space-y-6 lg:col-span-4">
          <CodeStatistics projectName={projectName} stats={stats} />
          <ExamplePrograms
            examples={PYTHON_EXAMPLES}
            selectedExampleId={selectedExampleId}
            onSelectExample={loadExample}
          />
        </div>
      </div>
    </div>
  );
}
