# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-15
"""The rows backend/db/repositories/resumes.py returns: the resume's summary
(everything but the encrypted PDF) and, separately, the PDF itself.

tests/test_resumes_row.py holds the classes to the migrated schema.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Self

from backend.rows.serialize import row_to_json


@dataclass(frozen=True, slots=True, kw_only=True)
class ResumeRow:
    """The user's latest resume without its encrypted PDF: every column but
    user_id and file_encrypted, plus has_file (whether a PDF is stored).
    uploaded_at is a TEXT column, already an ISO-8601 string."""

    id: int
    filename: str | None
    content: str | None
    uploaded_at: str | None
    file_size: int | None
    file_sha256: str | None
    has_file: bool

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> Self:
        """Build from a row holding exactly this class's columns. A column the
        class doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class ResumeFileRow:
    """The latest resume's PDF as stored: its filename and the encrypted bytes
    (a base64 TEXT column), read only where the file itself is needed."""

    filename: str | None
    file_encrypted: str | None

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> Self:
        """Build from a row holding exactly this class's columns. A column the
        class doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)
