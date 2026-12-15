# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-15
"""The `backup_runs` row its repository returns.

tests/test_backup_runs_row.py holds the class to the migrated schema.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Self

from backend.rows.serialize import row_to_json


@dataclass(frozen=True, slots=True, kw_only=True)
class BackupRunRow:
    """One backup attempt, as recorded in backup_runs: every column."""

    id: int
    object_key: str
    schema_hash: str
    status: str
    started_at: datetime
    finished_at: datetime | None
    size_bytes: int | None
    sha256: str | None
    error: str | None

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> Self:
        """Build from a row holding exactly this class's columns. A column the
        class doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)
