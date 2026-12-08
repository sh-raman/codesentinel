"""Repository for SourceProgram persistence."""

from __future__ import annotations

import hashlib

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from codesentinel.database.models.source_program import SourceProgram


class SourceProgramRepository:
    """Data-access operations for submitted Python source programs."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    @staticmethod
    def compute_hash(source_code: str) -> str:
        """Compute deterministic SHA-256 hex digest of source code."""
        return hashlib.sha256(source_code.encode("utf-8")).hexdigest()

    async def create(
        self,
        *,
        source_code: str,
        language: str = "python",
        file_name: str | None = None,
        version_label: str | None = None,
    ) -> SourceProgram:
        """Persist a new SourceProgram record and flush to obtain its ID."""
        lines = source_code.splitlines()
        program = SourceProgram(
            source_code=source_code,
            language=language,
            file_name=file_name,
            version_label=version_label,
            content_hash=self.compute_hash(source_code),
            line_count=len(lines),
            char_count=len(source_code),
        )
        self.session.add(program)
        await self.session.flush()
        return program

    async def get_by_id(self, program_id: str) -> SourceProgram | None:
        """Retrieve a SourceProgram by primary key."""
        stmt = select(SourceProgram).where(SourceProgram.id == program_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_hash(self, content_hash: str) -> SourceProgram | None:
        """Retrieve the first SourceProgram matching a SHA-256 content hash."""
        stmt = (
            select(SourceProgram)
            .where(SourceProgram.content_hash == content_hash)
            .order_by(SourceProgram.created_at.asc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
