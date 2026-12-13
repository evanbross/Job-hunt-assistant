# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-13
"""EmailSourceRow: one row of the `email_sources` table, as its repository returns it.

tests/test_email_source_row.py holds the class to the migrated schema.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from backend.rows.serialize import row_to_json


@dataclass(frozen=True, slots=True, kw_only=True)
class EmailSourceRow:
    id: int
    user_id: int
    name: str | None
    match_type: str | None
    match_value: str | None
    subject_filter_mode: str | None
    subject_filter_value: str | None
    subject_filter_match_mode: str | None
    enabled: int | None

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> EmailSourceRow:
        """Build from a `SELECT *` row of email_sources. A column the class
        doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)
