# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-15
"""The `contact_employment_history` row its repository returns.

tests/test_contact_employment_history_row.py holds the class to the migrated schema.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Self

from backend.rows.serialize import row_to_json


@dataclass(frozen=True, slots=True, kw_only=True)
class ContactEmploymentHistoryRow:
    """One employment stint: every column but user_id, which the caller already
    has. start_date/end_date are free-text ("2015", "Mar 2018") and captured_at
    is a TEXT column, already an ISO-8601 string."""

    id: int
    contact_id: int
    company: str
    title: str
    start_date: str | None
    end_date: str | None
    source: str
    captured_at: str

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> Self:
        """Build from a row holding exactly this class's columns. A column the
        class doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)
