# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-15
"""The `career_scan_results` row its repository returns.

tests/test_career_scan_results_row.py holds the class to the migrated schema.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Self

from backend.rows.serialize import row_to_json


@dataclass(frozen=True, slots=True, kw_only=True)
class CareerScanResultRow:
    """One career-scan result: every column but user_id, which the caller already has."""

    id: int
    site_source_id: int | None
    site_name: str
    site_url: str
    job_title: str
    job_url: str
    job_text: str | None
    confidence_level: str | None
    confidence_score: int | None
    match_score: int | None
    match_reasoning: str | None
    tracking_status: str | None
    tracking_source: str | None
    rejection_reason: str | None
    rejection_source: str | None
    scanned_at: str
    posted_at: str | None
    company: str | None

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> Self:
        """Build from a row holding exactly this class's columns. A column the
        class doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)
