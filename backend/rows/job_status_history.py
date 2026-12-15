# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-15
"""The `job_status_history` row its repository returns.

tests/test_job_status_history_row.py holds the class to the migrated schema.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Self

from backend.rows.serialize import row_to_json


@dataclass(frozen=True, slots=True, kw_only=True)
class JobStatusHistoryRow:
    """One job status change: every column but user_id, which the caller already has."""

    id: int
    job_id: int
    from_status: str
    to_status: str
    changed_at: str
    trigger: str
    extra_data: str | None

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> Self:
        """Build from a row holding exactly this class's columns. A column the
        class doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)


# ai: claude-sonnet-5-5 | 2026-12-15
@dataclass(frozen=True, slots=True, kw_only=True)
class RecentStatusChangeRow(JobStatusHistoryRow):
    """A status change in the recent-changes list, with the job's title and
    company (jobs columns, both nullable)."""

    job_title: str | None
    company: str | None
