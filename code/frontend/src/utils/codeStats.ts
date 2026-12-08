export interface CodeStatisticsData {
  totalLines: number;
  nonEmptyLines: number;
  tokenCount: number;
  characterCount: number;
}

export interface WorkspaceValidationResult {
  isValid: boolean;
  projectNameError?: string;
  sourceCodeError?: string;
}

/**
 * Computes basic, deterministic text statistics for Python source code.
 */
export function computeCodeStats(sourceCode: string): CodeStatisticsData {
  if (sourceCode.length === 0) {
    return {
      totalLines: 0,
      nonEmptyLines: 0,
      tokenCount: 0,
      characterCount: 0,
    };
  }

  const lines = sourceCode.split(/\r?\n/);
  const nonEmptyLines = lines.filter((line) => line.trim().length > 0).length;
  const trimmed = sourceCode.trim();
  const tokenCount = trimmed.length > 0 ? trimmed.split(/\s+/).length : 0;

  return {
    totalLines: lines.length,
    nonEmptyLines,
    tokenCount,
    characterCount: sourceCode.length,
  };
}

/**
 * Validates required workspace inputs before preparing a verification request.
 */
export function validateWorkspaceInput(
  projectName: string,
  sourceCode: string,
): WorkspaceValidationResult {
  const projectNameError =
    projectName.trim().length === 0
      ? 'Please enter a project or function name.'
      : undefined;

  const sourceCodeError =
    sourceCode.trim().length === 0
      ? 'Please enter or load Python source code before running verification.'
      : undefined;

  return {
    isValid: !projectNameError && !sourceCodeError,
    projectNameError,
    sourceCodeError,
  };
}
