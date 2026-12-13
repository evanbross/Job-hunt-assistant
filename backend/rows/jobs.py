# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-opus-5-5 | 2026-12-13
"""Rows of the `jobs` table, as the jobs repository returns them: JobRow is a full
row, and each narrower query (a list view, a count, a few columns) has its own class.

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
from typing import Any, Self

from backend.rows.serialize import row_to_json


# ai: claude-sonnet-5-5 | 2026-12-13
@dataclass(frozen=True, slots=True, kw_only=True)
class JobDisplayRow:
    """The columns of JobColumns.display_summary(): every jobs column but user_id and the five
    large TEXT ones the list views leave out (JobColumns.lazy_detail_columns()).
    JobRow adds those five and user_id, so a full row is also a display row; the queue and
    history listings return the narrower classes built on this one."""

    id: int
    dedup_key: str | None
    company: str | None
    company_normalized: str
    job_title: str | None
    url: str | None
    source: str | None
    origin: str
    industry_summary: str | None
    linkedin_ai_insight: str | None
    fit_score: int | None
    job_queue_status: str
    certainty_level: str | None
    certainty_score: int | None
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
    def from_db(cls, row: Mapping[str, Any]) -> Self:
        """Build from a row holding exactly this class's columns. A column the
        class doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        """The row as the API has always sent it: every field, found_at as an
        ISO-8601 string to the second."""
        return row_to_json(self)  # ai: claude-opus-5-5 | 2026-12-13 -- the shared rule


@dataclass(frozen=True, slots=True, kw_only=True)
class JobRow(JobDisplayRow):
    """One full row of the `jobs` table (`SELECT *` / `RETURNING *`): the display
    columns plus user_id and the five large TEXT ones."""

    user_id: int
    raw_jd_snippet: str | None
    job_description: str | None
    summary_html: str | None
    fit_reasoning: str | None
    certainty_reason: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class QueueJobRow(JobDisplayRow):
    """One row of the Job Queue / Triage listing (list_queue_page): the display
    columns plus the three flags the cards render in place of the TEXT columns."""

    has_description: bool
    has_fit_reasoning: bool
    description_unavailable: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class HistoryJobRow:
    """One row of the application-history listing (get_page_by_statuses): the
    columns in JobColumns.history_summary() plus has_description."""

    id: int
    company: str | None
    job_title: str | None
    url: str | None
    source: str | None
    fit_score: int | None
    job_queue_status: str
    found_at: datetime
    found_at_has_time: bool
    has_description: bool

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> HistoryJobRow:
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class CompanyHistoryRow:
    """One row of the Company History dialog's query (get_by_company): the
    columns of the repository's _COMPANY_HISTORY_COLUMNS."""

    id: int
    company: str | None
    job_title: str | None
    job_queue_status: str
    source: str | None
    url: str | None
    notes: str | None
    found_at: datetime
    found_at_has_time: bool
    duplicate_of_id: int | None
    skip_reason: str | None
    company_normalized: str

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> Self:
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class SheetEntryRow(CompanyHistoryRow):
    """One row of the Applications sheet query (get_sheet_entries): the columns
    in JobColumns.sheet_summary() -- the company-history columns plus origin."""

    origin: str


@dataclass(frozen=True, slots=True, kw_only=True)
class SheetCompanyEntry:
    """What a card's "N tracked" badge needs of an application-sheet job
    (get_sheet_entries_for_companies)."""

    id: int
    job_queue_status: str
    company_normalized: str

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> SheetCompanyEntry:
        return cls(**row)


@dataclass(frozen=True, slots=True, kw_only=True)
class RefreshCandidate:
    """A job a batch re-fetch runs over (list_refresh_candidates)."""

    id: int
    company: str | None
    job_title: str | None
    fit_score: int | None
    job_queue_status: str
    url: str | None

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> RefreshCandidate:
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class FitFeedbackRow:
    """A "not a fit" skip with the user's reasons (get_not_a_fit_with_feedback),
    which the fit scorer's prompt shows as past feedback."""

    job_title: str | None
    company: str | None
    fit_score: int | None
    skip_feedback: str | None
    skip_mismatch_reasons: str | None

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> FitFeedbackRow:
        return cls(**row)


@dataclass(frozen=True, slots=True, kw_only=True)
class CompanyGroupRow:
    """One Company-view group of the Job Queue (list_queue_companies)."""

    company_key: str
    label: str
    total: int
    queue_count: int
    triage_count: int

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> CompanyGroupRow:
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class JobStats:
    """The counts GET /jobs/stats sends (get_stats)."""

    total: int
    unique_jobs: int
    duplicates: int
    applied: int
    in_queue: int
    in_triage: int
    rejected: int
    ghosted: int

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> JobStats:
        """A COUNT is never NULL, but the two subqueries could be; both read 0."""
        return cls(**{name: int(value or 0) for name, value in row.items()})

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)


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

