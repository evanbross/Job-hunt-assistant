# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-13
"""The `browser_capture_queue` rows its repository returns: the full row, and the
narrower column sets of the claim, lookup and failure-report queries. Each class
holds exactly the columns its query selects, so reading one it didn't select is
a type error.

tests/test_browser_capture_queue_row.py holds the classes to the migrated schema.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Self

from backend.rows.serialize import row_to_json


@dataclass(frozen=True, slots=True, kw_only=True)
class CaptureQueueRef:
    """Which row, and which career-site source queued it -- what
    mark_failed_if_current() returns."""

    id: int
    source_id: int | None

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> Self:
        """Build from a row holding exactly this class's columns. A column the
        class doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class CaptureTarget(CaptureQueueRef):
    """What is to be captured and why -- shared by the claim, the lookup and the
    full row."""

    url: str
    site_name: str
    purpose: str
    job_id: int | None
    origin: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ClaimedCapture(CaptureTarget):
    """One claim_pending() result. to_json() is what the browser extension
    receives from the import listener's /queue, so renaming a field here breaks
    the extension."""

    retry_count: int


@dataclass(frozen=True, slots=True, kw_only=True)
class CaptureQueueLookup(CaptureTarget):
    """find_latest_for_url(): where a captured URL was queued from."""

    origin_detail: str
    created_at: str


@dataclass(frozen=True, slots=True, kw_only=True)
class CaptureQueueRow(ClaimedCapture):
    """A whole row (`SELECT *`). The timestamps are TEXT columns, already
    ISO-8601 strings."""

    user_id: int
    status: str
    origin_detail: str
    created_at: str
    updated_at: str
    error_msg: str
