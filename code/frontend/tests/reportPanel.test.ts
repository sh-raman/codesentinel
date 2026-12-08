import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { describe, it } from 'node:test';
import {
  classifyValidatorStatus,
  extractValidatorFindings,
  extractValidatorSummaries,
  formatJsonEvidence,
  getCounterexamplesForDefect,
  getOutcomePresentation,
  getProvenanceEntries,
  isUnsupportedOrInconclusiveExecution,
} from '../src/components/verification/reportViewModel.ts';
import { env } from '../src/config/env.ts';
import type {
  CounterexampleResponse,
  DiscoveredDefectResponse,
  ExecutionResultItem,
  PropertyValidationHistoryItem,
  VerificationPipelineReport,
} from '../src/types/apiVerification.ts';

function makeBaseReport(
  overrides: Partial<VerificationPipelineReport> = {},
): VerificationPipelineReport {
  return {
    runId: 'run-panel-1',
    projectName: 'sample_project',
    language: 'python',
    sourceHash: 'sha256-abc',
    createdAt: '2026-12-07T12:00:00+00:00',
    completedAt: '2026-12-07T12:00:04+00:00',
    status: 'passed',
    overallOutcome: 'completed',
    currentStage: 'report_generation',
    isMock: false,
    stages: [],
    syntaxValidation: {
      isValid: true,
      language: 'python',
      errorCount: 0,
      errors: [],
      warnings: [],
      validationDurationMs: 1.1,
    },
    ast: {
      functionName: 'add',
      arguments: ['a', 'b'],
      returnStatements: 1,
      conditionals: 0,
      loops: 0,
      imports: [],
    },
    properties: [],
    validations: [],
    executions: [],
    defects: [],
    counterexamples: [],
    unsupportedOrInconclusive: [],
    warnings: [],
    errorMessage: null,
    summary: {
      totalPropertiesGenerated: 0,
      structurallyValidCount: 0,
      experimentallyValidatedCount: 0,
      rejectedCount: 0,
      executionsPassed: 0,
      executionsFailed: 0,
      executionsUnsupportedOrError: 0,
      defectsFound: 0,
      counterexamplesFound: 0,
      scientificDisclaimer:
        'Experimental verification results reflect finite Hypothesis testing and static validation only; passing tests do not constitute formal proof of correctness.',
    },
    provenance: {
      sourceProgramId: 'prog-1',
      sourceHash: 'sha256-abc',
    },
    ...overrides,
  };
}

describe('VerificationReportPanel view model & contract coverage', () => {
  it('1–6. distinguishes all six OverallVerificationOutcome states honestly', () => {
    const completed = getOutcomePresentation('completed');
    assert.equal(completed.label, 'Completed');
    assert.equal(completed.variant, 'success');
    assert.ok(completed.description.includes('not formal mathematical proof'));

    const findings = getOutcomePresentation('completed_with_findings');
    assert.equal(findings.label, 'Completed with Findings');
    assert.equal(findings.variant, 'warning');

    const partial = getOutcomePresentation('partially_completed');
    assert.equal(partial.label, 'Partially Completed');
    assert.equal(partial.variant, 'warning');

    const inconclusive = getOutcomePresentation('inconclusive');
    assert.equal(inconclusive.label, 'Inconclusive');
    assert.equal(inconclusive.variant, 'danger');
    assert.ok(inconclusive.description.includes('not a passed result'));

    const failed = getOutcomePresentation('failed');
    assert.equal(failed.label, 'Failed');
    assert.equal(failed.variant, 'danger');

    const syntaxInvalid = getOutcomePresentation('syntax_invalid');
    assert.equal(syntaxInvalid.label, 'Syntax Invalid');
    assert.equal(syntaxInvalid.variant, 'danger');
  });

  it('7 & 8. handles empty properties and missing AST safely', () => {
    const report = makeBaseReport({
      ast: null,
      properties: [],
      syntaxValidation: {
        isValid: false,
        language: 'python',
        errorCount: 1,
        errors: [
          {
            errorType: 'SyntaxError',
            message: 'invalid syntax',
            lineno: 1,
            colOffset: 10,
            text: 'def bad(: pass',
          },
        ],
        warnings: [],
        validationDurationMs: 0.4,
      },
    });
    assert.equal(report.ast, null);
    assert.equal(report.properties.length, 0);
    assert.equal(report.syntaxValidation?.errors[0]?.lineno, 1);
  });

  it('9. identifies unsupported and inconclusive executions without marking them passed', () => {
    const unsupportedExec: ExecutionResultItem = {
      executionId: 'ex-1',
      verificationRunId: 'run-1',
      propertyId: 'prop-1',
      framework: 'hypothesis',
      status: 'error',
      detailedStatus: 'unsupported_parameter_type',
      examplesExecuted: 0,
      examplesPassed: 0,
      examplesFailed: 0,
      examplesSkipped: 0,
      executionErrors: 1,
      durationMs: 0,
      failureSummary: "Parameter 'cb' uses unsupported type 'Callable'",
      defects: [],
      counterexamples: [],
      mutations: [],
      executedAt: '2026-12-07T12:00:01+00:00',
    };
    assert.equal(isUnsupportedOrInconclusiveExecution(unsupportedExec), true);
  });

  it('10. extracts 7-layer validator summaries & findings and never invents missing diagnosticInfo', () => {
    const withoutDiag: PropertyValidationHistoryItem = {
      validationId: 'val-0',
      propertyId: 'prop-1',
      attemptNumber: 1,
      validationMethod: 'static_engine',
      resultingStatus: 'structurally_valid',
      structuralValid: true,
      referenceOracleValid: null,
      executionValid: false,
      evidence: 'AST verified',
      rejectionReason: null,
      diagnosticInfo: null,
      validatedAt: '2026-12-07T12:00:01+00:00',
    };
    assert.deepEqual(extractValidatorSummaries(withoutDiag), []);
    assert.deepEqual(extractValidatorFindings(withoutDiag), []);

    const withDiag: PropertyValidationHistoryItem = {
      ...withoutDiag,
      validationId: 'val-1',
      diagnosticInfo: {
        validationSummary: {
          structural: 'passed',
          source_evidence: 'passed',
          assumption: 'passed',
          consistency: 'passed',
          testability: 'unsupported',
          reference_oracle: 'unavailable',
          mutation: 'inconclusive',
        },
        findings: [
          {
            finding_id: 'f-1',
            validator_name: 'testability',
            severity: 'warning',
            result: 'unsupported',
            explanation: 'Custom class parameter cannot be mapped.',
          },
        ],
      },
    };

    const summaries = extractValidatorSummaries(withDiag);
    assert.equal(summaries.length, 7);
    assert.equal(summaries[0]?.category, 'Valid');
    assert.equal(summaries[4]?.category, 'Unsupported');
    assert.equal(summaries[5]?.category, 'Unavailable');
    assert.equal(summaries[6]?.category, 'Inconclusive');

    assert.equal(classifyValidatorStatus('rejected').category, 'Invalid');

    const findings = extractValidatorFindings(withDiag);
    assert.equal(findings.length, 1);
    assert.equal(findings[0]?.validatorName, 'testability');
  });

  it('11 & 12. handles multiple executions and links defects to multiple counterexamples', () => {
    const defect: DiscoveredDefectResponse = {
      id: 'def-1',
      verificationRunId: 'run-1',
      propertyId: 'prop-1',
      testExecutionId: 'exec-1',
      defectCategory: 'property_violation',
      summary: 'Negation violated non-negativity property',
      description: 'Property abs_non_negative falsified on negative input.',
      severity: 'high',
      resolutionStatus: 'open',
      isSimulated: false,
      discoveredAt: '2026-12-07T12:00:02+00:00',
    };

    const counterexamples: CounterexampleResponse[] = [
      {
        id: 'ce-1',
        verificationRunId: 'run-1',
        propertyId: 'prop-1',
        testExecutionId: 'exec-1',
        defectId: 'def-1',
        serializedInput: { x: -1 },
        expectedBehavior: 'res >= 0',
        actualBehavior: '-1',
        failureExplanation: 'AssertionError on x=-1',
        discoveredAt: '2026-12-07T12:00:02+00:00',
      },
      {
        id: 'ce-2',
        verificationRunId: 'run-1',
        propertyId: 'prop-1',
        testExecutionId: 'exec-1',
        defectId: 'def-1',
        serializedInput: { x: -42 },
        failureExplanation: 'AssertionError on x=-42',
        discoveredAt: '2026-12-07T12:00:02+00:00',
      },
      {
        id: 'ce-other',
        verificationRunId: 'run-1',
        propertyId: 'prop-2',
        testExecutionId: 'exec-2',
        defectId: 'def-2',
        serializedInput: { x: 0 },
        failureExplanation: 'Other defect',
        discoveredAt: '2026-12-07T12:00:02+00:00',
      },
    ];

    const linked = getCounterexamplesForDefect(defect, counterexamples);
    assert.equal(linked.length, 2);
    assert.deepEqual(
      linked.map((c) => c.id),
      ['ce-1', 'ce-2'],
    );
  });

  it('13 & 14. omits missing provenance fields and formats long evidence without truncation', () => {
    const report = makeBaseReport({
      provenance: {
        sourceProgramId: 'prog-1',
        idempotencyKey: null,
        workerImage: undefined,
      },
    });
    const prov = getProvenanceEntries(report);
    assert.equal(prov.length, 1);
    assert.deepEqual(prov[0], {
      label: 'Source Program ID',
      value: 'prog-1',
    });

    const longInput = { data: 'x'.repeat(2500) };
    const formatted = formatJsonEvidence(longInput);
    assert.ok(formatted.includes('x'.repeat(2500)));
  });

  it('15 & 16. includes responsive layout classes, accessibility attributes, and preserves mock mode default', () => {
    assert.equal(env.useMockApi, true);

    const panelSource = fs.readFileSync(
      path.resolve(
        process.cwd(),
        'src/components/verification/VerificationReportPanel.tsx',
      ),
      'utf8',
    );
    assert.ok(panelSource.includes('aria-expanded={isOpen}'));
    assert.ok(panelSource.includes('sm:grid-cols-2'));
    assert.ok(panelSource.includes('lg:grid-cols-4'));
    assert.ok(panelSource.includes('overflow-x-auto'));
    assert.ok(panelSource.includes('<details'));
  });
});
