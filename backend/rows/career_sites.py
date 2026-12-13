# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-opus-5-5 | 2026-12-13
"""Rows of the `career_site_sources` table, as its repository returns them.

CareerSiteSourceRow is a full row. RecaptureDueSource is get_due_recapture's:
the same row plus the time its recapture fell due, which that query computes.
tests/test_career_site_source_row.py holds both to the migrated schema.

last_captured_at and created_at are TEXT columns (ISO strings), not timestamps.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from backend.rows.serialize import row_to_json


@dataclass(frozen=True, slots=True, kw_only=True)
class CareerSiteSourceRow:
    id: int
    user_id: int
    name: str
    url: str
    enabled: int | None
    collection_mode: str | None
    detected_platform: str | None
    last_captured_at: str | None
    recapture_interval_days: int | None
    created_at: str | None
    next_scan_offset: int
    needs_attention: int
    attention_reason: str | None

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> CareerSiteSourceRow:
        """Build from a `SELECT *` row of career_site_sources. A column the class
        doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class RecaptureDueSource(CareerSiteSourceRow):
    next_capture_due_at: str

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> RecaptureDueSource:
        return cls(**row)
