# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-15
"""The `outreach_batches` row its repository returns.

tests/test_outreach_batches_row.py holds the class to the migrated schema.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Self

from backend.rows.serialize import row_to_json


@dataclass(frozen=True, slots=True, kw_only=True)
class OutreachBatchRow:
    """The caller's one in-progress auto-send outreach run: every column. remaining_contact_ids is a JSONB list of contact ids. Timestamps are TEXT columns, already ISO-8601 strings."""

    id: int
    user_id: int
    template_id: int
    use_ai: bool
    current_contact_id: int | None
    remaining_contact_ids: list[int]
    total_count: int
    completed_count: int
    started_at: str
    updated_at: str
    obt_claimed_contact_id: int | None

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> Self:
        """Build from a row holding exactly this class's columns. A column the
        class doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)
