# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-opus-5-5 | 2026-12-13
"""JobRow: one full row of the `jobs` table, as the jobs repository returns it.

A typed row instead of a dict keyed by column name, so pyright checks every field
a caller reads and a rename is one refactoring action. Each field's type follows
its column: NOT NULL columns are never None. tests/test_job_row.py checks the
fields against the live schema, so the two can't drift apart.

Rows are frozen. To change a job, write through the repository and use the row
it returns; dataclasses.replace() builds a modified copy where one is needed.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from backend.rows.serialize import row_to_json


@dataclass(frozen=True, slots=True, kw_only=True)
class JobRow:
    id: int
    user_id: int
    dedup_key: str | None
    company: str | None
    company_normalized: str
    job_title: str | None
    url: str | None
    source: str | None
    origin: str
    raw_jd_snippet: str | None
    job_description: str | None
    summary_html: str | None
    industry_summary: str | None
    linkedin_ai_insight: str | None
    fit_score: int | None
    fit_reasoning: str | None
    job_queue_status: str
    certainty_level: str | None
    certainty_score: int | None
    certainty_reason: str | None
    on_sheet: int
    duplicate_hint: str | None
    duplicate_of_id: int | None
    dismissed_duplicate_ids: str | None
    sender_email: str | None
    capture_label: str | None
    skip_reason: str | None
    skip_feedback: str | None
    skip_mismatch_reasons: str | None
    import_warnings: str | None
    snoozed_until: str | None
    notes: str | None
    salary_min: int | None
    salary_max: int | None
    unreachable_since: str | None
    next_follow_up: str | None
    detail_revision: int
    date_posted: str | None
    found_at: datetime
    found_at_has_time: bool

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> JobRow:
        """Build from a `SELECT *` (or `RETURNING *`) row of jobs. A column the
        class doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        """The row as the API has always sent it: every column, found_at as an
        ISO-8601 string to the second."""
        return row_to_json(self)  # ai: claude-opus-5-5 | 2026-12-13 -- the shared rule


# ai: claude-opus-5-5 | 2026-12-13
@dataclass(frozen=True, slots=True, kw_only=True)
class DuplicateCandidate:
    """One row of the jobs repository's get_duplicate_candidates: the columns in
    JobColumns.duplicate_candidate() plus is_req_closed, which that query computes
    by walking the duplicate_of_id chain (see backend/scoring/skip_reasons.py's
    is_req_closed_job_row). The one row type the duplicate checks accept."""

    id: int
    company: str | None
    company_normalized: str
    job_title: str | None
    url: str | None
    job_queue_status: str
    skip_reason: str | None
    skip_feedback: str | None
    on_sheet: int
    found_at: datetime
    duplicate_of_id: int | None
    dismissed_duplicate_ids: str | None
    is_req_closed: bool

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> DuplicateCandidate:
        return cls(**row)

    @classmethod
    def from_job_row(cls, job: JobRow, *, is_req_closed: bool) -> DuplicateCandidate:
        """A full row as a candidate. *is_req_closed* is the caller's: a single
        row carries only the direct shape, not the duplicate-chain one."""
        return cls(
            id=job.id,
            company=job.company,
            company_normalized=job.company_normalized,
            job_title=job.job_title,
            url=job.url,
            job_queue_status=job.job_queue_status,
            skip_reason=job.skip_reason,
            skip_feedback=job.skip_feedback,
            on_sheet=job.on_sheet,
            found_at=job.found_at,
            duplicate_of_id=job.duplicate_of_id,
            dismissed_duplicate_ids=job.dismissed_duplicate_ids,
            is_req_closed=is_req_closed,
        )

