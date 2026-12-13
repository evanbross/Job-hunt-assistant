# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-opus-5-5 | 2026-12-13
"""StageRow: one row of the `application_stages` table, as its repository returns it.

A typed row in place of a dict keyed by column name (see backend/rows/jobs.py
for the reasons). tests/test_stage_row.py holds the fields to the migrated
schema: NOT NULL columns are never None.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True, slots=True, kw_only=True)
class StageRow:
    id: int
    user_id: int
    job_id: int
    status: str
    date: str
    notes: str | None
    created_at: datetime

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> StageRow:
        """Build from a `SELECT *` row of application_stages. A column the class
        doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        """The row as the API has always sent it: every column, created_at as an
        ISO-8601 string to the second."""
        data = asdict(self)
        data["created_at"] = self.created_at.isoformat(timespec="seconds")
        return data
