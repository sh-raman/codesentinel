"""
ORM models package for CodeSentinel AI.

Importing this package registers all SQLAlchemy models against Base.metadata
so Alembic autogenerate and relationship resolution can discover them.
"""

from codesentinel.database.models.counterexample import CounterexampleRecord
from codesentinel.database.models.discovered_defect import DiscoveredDefectRecord
from codesentinel.database.models.pipeline_stage import PipelineStageRecord
from codesentinel.database.models.property_validation import PropertyValidationRecord
from codesentinel.database.models.semantic_property import SemanticPropertyRecord
from codesentinel.database.models.source_program import SourceProgram
from codesentinel.database.models.test_execution import TestExecutionRecord
from codesentinel.database.models.verification_run import VerificationRun

__all__ = [
    "CounterexampleRecord",
    "DiscoveredDefectRecord",
    "PipelineStageRecord",
    "PropertyValidationRecord",
    "SemanticPropertyRecord",
    "SourceProgram",
    "TestExecutionRecord",
    "VerificationRun",
]
