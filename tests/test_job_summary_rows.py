# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-13
"""The narrower jobs-query row classes against the columns their queries select.

JobRow is held to the schema by tests/test_job_row.py. These classes are held to
JobRow (and to the JobColumns groups their queries build from): every field a
query selects and no other, each with the same type as the jobs column it reads.
The last test runs every query against a real row and checks what comes back."""

from __future__ import annotations

import dataclasses

from backend.db import open_repositories
from backend.db.job_columns import JobColumns
from backend.db.job_queue_query import JobQueueQuery, JobQueueView, RefreshCandidateKind
from backend.db.row_level_security import set_current_user
from backend.rows.jobs import (
    CompanyGroupRow,
    CompanyHistoryRow,
    FitFeedbackRow,
    HistoryJobRow,
    JobDisplayRow,
    JobRow,
    JobStats,
    QueueJobRow,
    RefreshCandidate,
    SheetCompanyEntry,
    SheetEntryRow,
)


def _names(row_class: type) -> set[str]:
    return {field.name for field in dataclasses.fields(row_class)}


def _types_differing_from_job_row(row_class: type, computed: set[str]) -> dict[str, tuple[str, str]]:
    """Each field the class takes from a jobs column, whose type isn't that column's."""
    job_fields = {field.name: str(field.type) for field in dataclasses.fields(JobRow)}
    return {
        field.name: (str(field.type), job_fields[field.name])
        for field in dataclasses.fields(row_class)
        if field.name not in computed and str(field.type) != job_fields[field.name]
    }


def test_job_row_is_the_display_columns_plus_the_lazy_text_columns() -> None:
    assert _names(JobDisplayRow) == set(JobColumns.display_summary())
    assert _names(JobRow) - _names(JobDisplayRow) == {"user_id", *JobColumns.lazy_detail_columns()}


def test_queue_row_is_the_display_columns_plus_the_card_flags() -> None:
    flags = {"has_description", "has_fit_reasoning", "description_unavailable"}
    assert _names(QueueJobRow) == set(JobColumns.display_summary()) | flags
    assert _types_differing_from_job_row(QueueJobRow, flags) == {}


def test_history_row_is_the_history_columns_plus_has_description() -> None:
    assert _names(HistoryJobRow) == {*JobColumns.history_summary(), "has_description"}
    assert _types_differing_from_job_row(HistoryJobRow, {"has_description"}) == {}


def test_sheet_row_is_the_sheet_columns_and_company_history_is_that_minus_origin() -> None:
    assert _names(SheetEntryRow) == set(JobColumns.sheet_summary())
    assert _names(CompanyHistoryRow) == set(JobColumns.sheet_summary()) - {"origin"}
    assert _types_differing_from_job_row(SheetEntryRow, set()) == {}


def test_small_query_rows_take_their_jobs_columns_types_from_job_row() -> None:
    assert _types_differing_from_job_row(SheetCompanyEntry, set()) == {}
    assert _types_differing_from_job_row(RefreshCandidate, set()) == {}
    assert _types_differing_from_job_row(FitFeedbackRow, set()) == {}


def test_repository_queries_return_the_row_classes(pg_dsn: str) -> None:
    repos = open_repositories(pg_dsn)
    try:
        account = repos["user_accounts"].create_pending(
            "summary-rows@example.com", "seed-summary-rows@example.com", "2099-01-01"
        )
        assert account is not None
        user_id = account.id
        set_current_user(repos["conn"].cursor(), user_id)
        jobs = repos["jobs"]
        job_id = jobs.insert(
            user_id,
            {
                "dedup_key": "summary-rows-1",
                "company": "Acme",
                "job_title": "Engineer",
                "url": "https://example.com/jobs/summary-rows-1",
                "source": "manual",
                "job_queue_status": "triage",
                "found_at": "2026-12-13T09:30:15+00:00",
            },
        )
        sheet_id = jobs.insert(
            user_id,
            {
                "dedup_key": "summary-rows-2",
                "company": "Acme",
                "job_title": "Staff Engineer",
                "job_queue_status": "applied",
                "on_sheet": 1,
                "skip_reason": "not_a_fit",
                "skip_feedback": "too junior",
            },
        )
        repos["conn"].commit()

        queue = jobs.list_queue_page(user_id, JobQueueQuery(view=JobQueueView.BOTH), 10)
        assert [type(row) for row in queue.rows] == [QueueJobRow]
        assert queue.rows[0].id == job_id
        assert queue.rows[0].has_description is False
        assert set(queue.rows[0].to_json()) == _names(QueueJobRow)

        groups = jobs.list_queue_companies(user_id, JobQueueQuery(view=JobQueueView.COMPANY), 10)
        assert [type(row) for row in groups.rows] == [CompanyGroupRow]
        assert groups.rows[0].total == 1

        candidates = jobs.list_refresh_candidates(user_id, RefreshCandidateKind.TRIAGE)
        assert [(type(row), row.id) for row in candidates] == [(RefreshCandidate, job_id)]

        history = jobs.get_page_by_statuses(user_id, ["applied"], 10)
        assert [(type(row), row.id) for row in history.rows] == [(HistoryJobRow, sheet_id)]

        feedback = jobs.get_not_a_fit_with_feedback(user_id)
        assert [(type(row), row.skip_feedback) for row in feedback] == [(FitFeedbackRow, "too junior")]

        sheet = jobs.get_sheet_entries(user_id)
        assert [(type(row), row.id) for row in sheet] == [(SheetEntryRow, sheet_id)]
        entries = jobs.get_sheet_entries_for_companies(user_id, [sheet[0].company_normalized])
        assert [(type(row), row.id) for row in entries] == [(SheetCompanyEntry, sheet_id)]

        by_company = jobs.get_by_company(user_id, "Acme")
        assert {type(row) for row in by_company} == {CompanyHistoryRow}
        assert {row.id for row in by_company} == {job_id, sheet_id}

        stats = jobs.get_stats(user_id)
        assert isinstance(stats, JobStats)
        assert (stats.total, stats.applied, stats.in_triage) == (2, 1, 1)
        assert set(stats.to_json()) == _names(JobStats)
    finally:
        repos["conn"].close()
