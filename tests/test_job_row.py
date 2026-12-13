# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-opus-5-5 | 2026-12-13
"""JobRow and DuplicateCandidate against the real jobs table.

The row classes are a second description of the jobs columns, so these tests
hold them to the schema the migrations build: every column and only those, a
non-Optional field exactly where the column is NOT NULL, and the repository
handing back the classes (and the API's JSON shape) for real rows.
"""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime

from backend.db import get_connection, open_repositories
from backend.db.job_columns import JobColumns
from backend.db.row_level_security import set_current_user
from backend.rows.jobs import DuplicateCandidate, JobRow
from backend.scoring.skip_reasons import REQ_CLOSED_ROW_FLAG

_JOB_ROW_FIELDS = {field.name: field for field in dataclasses.fields(JobRow)}
_CANDIDATE_FIELDS = {field.name: field for field in dataclasses.fields(DuplicateCandidate)}


def _jobs_columns(pg_dsn: str) -> dict[str, bool]:
    """Column name -> whether it is nullable, from the migrated schema."""
    conn = get_connection(pg_dsn)
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT column_name, is_nullable FROM information_schema.columns"
            " WHERE table_schema = 'public' AND table_name = 'jobs'"
        )
        return {row["column_name"]: row["is_nullable"] == "YES" for row in cur.fetchall()}
    finally:
        conn.close()


def _is_optional(field: dataclasses.Field[object]) -> bool:
    # Annotations are strings under `from __future__ import annotations`.
    return "None" in str(field.type).split(" | ")


def test_job_row_has_a_field_for_every_jobs_column_and_no_other(pg_dsn: str) -> None:
    assert set(_JOB_ROW_FIELDS) == set(_jobs_columns(pg_dsn))


def test_job_row_fields_are_optional_exactly_where_the_column_is_nullable(pg_dsn: str) -> None:
    columns = _jobs_columns(pg_dsn)
    mismatched = {
        name: (str(field.type), "nullable" if columns[name] else "NOT NULL")
        for name, field in _JOB_ROW_FIELDS.items()
        if _is_optional(field) != columns[name]
    }
    assert mismatched == {}


def test_job_row_covers_the_writable_column_allowlist_plus_user_id() -> None:
    assert set(_JOB_ROW_FIELDS) == JobColumns.all() | {"user_id"}


def test_duplicate_candidate_is_the_narrowed_query_plus_the_req_closed_flag() -> None:
    assert set(_CANDIDATE_FIELDS) == {*JobColumns.duplicate_candidate(), REQ_CLOSED_ROW_FLAG}
    differing = {
        name: (str(field.type), str(_JOB_ROW_FIELDS[name].type))
        for name, field in _CANDIDATE_FIELDS.items()
        if name != REQ_CLOSED_ROW_FLAG and str(field.type) != str(_JOB_ROW_FIELDS[name].type)
    }
    assert differing == {}


def test_repository_returns_row_classes_and_the_api_json_shape(pg_dsn: str) -> None:
    repos = open_repositories(pg_dsn)
    try:
        account = repos["user_accounts"].create_pending(
            "job-row@example.com", "seed-job-row@example.com", "2099-01-01"
        )
        user_id = account["id"]
        set_current_user(repos["conn"].cursor(), user_id)
        job_id = repos["jobs"].insert(
            user_id,
            {
                "dedup_key": "job-row-1",
                "company": "Acme",
                "job_title": "Engineer",
                "url": "https://example.com/jobs/job-row-1",
                "source": "manual",
                "job_queue_status": "triage",
                "found_at": "2026-12-13T09:30:15+00:00",
            },
        )
        repos["conn"].commit()

        job = repos["jobs"].get_by_id(user_id, job_id)
        assert isinstance(job, JobRow)
        assert isinstance(job.found_at, datetime)
        payload = job.to_json()
        assert set(payload) == set(_JOB_ROW_FIELDS)
        # The same ISO string (to the second, in the session's offset) the old
        # dict rows carried, naming the instant that was stored.
        assert payload["found_at"] == job.found_at.isoformat(timespec="seconds")
        assert datetime.fromisoformat(payload["found_at"]) == datetime(2026, 12, 13, 9, 30, 15, tzinfo=UTC)

        candidates = repos["jobs"].get_duplicate_candidates(user_id)
        assert [type(candidate) for candidate in candidates] == [DuplicateCandidate]
        assert candidates[0].id == job_id
        assert candidates[0].is_req_closed is False
    finally:
        repos["conn"].close()
