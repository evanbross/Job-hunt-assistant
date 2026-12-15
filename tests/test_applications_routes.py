# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5 | 2026-09-29
"""routes/applications.py's tracking-row routes -- add_application_sheet_row,
update_application_sheet_row, add_application_sheet_stage. Covers the
2026-09-29 Pydantic validation cleanup."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any

import pytest
from flask import Flask

from backend.rows.application_stage_statuses import StageStatusRow
from routes.applications import applications_bp
from tests.row_factories import row_of

_TEST_USER_ID = 1


class FakeConnection:
    def commit(self) -> None:
        pass


class FakeJobsRepo:
    def __init__(self) -> None:
        self.rows: dict[int, dict[str, Any]] = {
            5: {"id": 5, "company": "Acme", "job_title": "Engineer"}
        }
        self._next_id = 6
        self.inserted: dict[str, Any] | None = None
        self.updated: dict[str, Any] | None = None

    def insert(self, user_id: int, fields: dict[str, Any]) -> int:
        self.inserted = fields
        row_id = self._next_id
        self._next_id += 1
        self.rows[row_id] = {"id": row_id, **fields}
        return row_id

    def get_by_id(self, user_id: int, job_id: int) -> dict[str, Any] | None:
        row = self.rows.get(job_id)
        return dict(row) if row else None

    def update(self, user_id: int, job_id: int, fields: dict[str, Any]) -> None:
        self.updated = fields
        self.rows[job_id].update(fields)


class FakeStagesRepo:
    def __init__(self) -> None:
        self.inserted: dict[str, Any] | None = None

    def insert(self, user_id: int, fields: dict[str, Any]) -> None:
        self.inserted = fields


class FakeStageStatusesRepo:
    def get_all(self) -> list[StageStatusRow]:
        return [
            row_of(StageStatusRow, key="applied", is_terminal=False),
            row_of(StageStatusRow, key="recruiter_screen", is_terminal=False),  # ai: claude-opus-5-5 | 2026-12-10
        ]


# ai: claude-opus-5-5 | 2026-12-10 -- POST now checks its first stage against the catalog
def _add_row_repos(jobs_repo: FakeJobsRepo, stages_repo: FakeStagesRepo | None = None) -> dict[str, Any]:
    return {
        "jobs": jobs_repo,
        "stages": stages_repo or FakeStagesRepo(),
        "stage_statuses": FakeStageStatusesRepo(),
        "conn": FakeConnection(),
    }


def _make_app(monkeypatch: pytest.MonkeyPatch, repos: dict[str, Any]) -> Flask:
    app = Flask(__name__)
    app.register_blueprint(applications_bp, url_prefix="/api")

    @contextmanager
    def fake_get_repos():
        yield repos

    monkeypatch.setattr("routes.applications.current_user_id", lambda: _TEST_USER_ID)
    monkeypatch.setattr("routes.applications.get_repos", fake_get_repos)
    return app


# ─── add_application_sheet_row ─────────────────────────────────────────────


def test_add_application_row_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    jobs_repo = FakeJobsRepo()
    app = _make_app(monkeypatch, _add_row_repos(jobs_repo))
    client = app.test_client()

    response = client.post(
        "/api/applications", json={"company": "Acme", "status": "applied"}
    )

    assert response.status_code == 201
    assert jobs_repo.inserted["company"] == "Acme"
    assert jobs_repo.inserted["job_queue_status"] == "applied"


def test_add_application_row_rejects_missing_company_and_title(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = _make_app(monkeypatch, _add_row_repos(FakeJobsRepo()))
    client = app.test_client()

    response = client.post("/api/applications", json={"notes": "just notes"})

    assert response.status_code == 400
    assert response.get_json()["error"] == "company or job_title is required"


def test_add_application_row_ignores_unknown_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    """extra="ignore" -- the frontend hands the whole edited row object
    through, which may carry bookkeeping keys like row_number."""
    jobs_repo = FakeJobsRepo()
    app = _make_app(monkeypatch, _add_row_repos(jobs_repo))
    client = app.test_client()

    response = client.post(
        "/api/applications",
        json={"company": "Acme", "row_number": 3, "id": 999},
    )

    assert response.status_code == 201
    assert "row_number" not in jobs_repo.inserted
    assert "id" not in jobs_repo.inserted


# ─── update_application_sheet_row ──────────────────────────────────────────


def test_update_application_row_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    jobs_repo = FakeJobsRepo()
    app = _make_app(monkeypatch, {"jobs": jobs_repo, "conn": FakeConnection()})
    client = app.test_client()

    response = client.put("/api/applications/5", json={"company": "New Co"})

    assert response.status_code == 200
    assert jobs_repo.updated == {"company": "New Co", "source": None, "job_title": None, "url": None, "notes": None}


def test_update_application_row_rejects_empty_body(monkeypatch: pytest.MonkeyPatch) -> None:
    app = _make_app(monkeypatch, {"jobs": FakeJobsRepo(), "conn": FakeConnection()})
    client = app.test_client()

    response = client.put("/api/applications/5", json={})

    assert response.status_code == 400
    assert response.get_json()["error"] == "company or job_title is required"


# ai: claude-opus-5-5 | 2026-12-08 -- a row's date is jobs.found_at (a timestamp)


def test_add_application_row_stores_a_typed_date_as_noon_utc_without_a_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    jobs_repo = FakeJobsRepo()
    stages_repo = FakeStagesRepo()
    app = _make_app(monkeypatch, _add_row_repos(jobs_repo, stages_repo))

    response = app.test_client().post("/api/applications", json={"company": "Acme", "date": "2026-10-01"})

    assert response.status_code == 201
    assert jobs_repo.inserted["found_at"] == "2026-10-01T12:00:00+00:00"
    assert jobs_repo.inserted["found_at_has_time"] is False
    assert stages_repo.inserted["date"] == "2026-10-01"


def test_add_application_row_without_a_date_leaves_found_at_to_the_column_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    jobs_repo = FakeJobsRepo()
    app = _make_app(monkeypatch, _add_row_repos(jobs_repo))

    response = app.test_client().post("/api/applications", json={"company": "Acme"})

    assert response.status_code == 201
    assert "found_at" not in jobs_repo.inserted


def test_add_application_row_rejects_a_date_that_is_not_a_calendar_date(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    jobs_repo = FakeJobsRepo()
    app = _make_app(monkeypatch, _add_row_repos(jobs_repo))

    response = app.test_client().post("/api/applications", json={"company": "Acme", "date": "10/01/2026"})

    assert response.status_code == 400
    assert jobs_repo.inserted is None


# ai: claude-opus-5-5 | 2026-12-10 -- the edit form used to send back the row's
# Status and Date cells (the latest stage's), and the PUT wrote them into
# jobs.job_queue_status and found_at. Stages own application status; found_at changes only
# through an explicit found_date.
def test_update_application_row_ignores_the_stage_status_and_date_an_old_form_sends(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    jobs_repo = FakeJobsRepo()
    jobs_repo.rows[5]["found_at"] = "2026-12-01T15:20:10+00:00"
    app = _make_app(monkeypatch, {"jobs": jobs_repo, "conn": FakeConnection()})

    response = app.test_client().put(
        "/api/applications/5",
        json={"company": "Acme", "notes": "called back", "status": "interview_1", "date": "2026-12-08"},
    )

    assert response.status_code == 200
    assert jobs_repo.updated == {"company": "Acme", "source": None, "job_title": None, "url": None, "notes": "called back"}


def test_update_application_row_replaces_found_at_with_an_explicit_found_date(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    jobs_repo = FakeJobsRepo()
    jobs_repo.rows[5]["found_at"] = "2026-12-09T01:20:10+00:00"
    app = _make_app(monkeypatch, {"jobs": jobs_repo, "conn": FakeConnection()})

    response = app.test_client().put("/api/applications/5", json={"company": "Acme", "found_date": "2026-11-30"})

    assert response.status_code == 200
    assert jobs_repo.updated["found_at"] == "2026-11-30T12:00:00+00:00"
    assert jobs_repo.updated["found_at_has_time"] is False


def test_update_application_row_rejects_a_found_date_that_is_not_a_calendar_date(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    jobs_repo = FakeJobsRepo()
    app = _make_app(monkeypatch, {"jobs": jobs_repo, "conn": FakeConnection()})

    response = app.test_client().put("/api/applications/5", json={"company": "Acme", "found_date": "11/30/2026"})

    assert response.status_code == 400
    assert jobs_repo.updated is None


# ai: claude-opus-5-5 | 2026-12-10 -- the add form's status is the first stage;
# jobs.job_queue_status (the queue lifecycle) is always "applied" for a sheet row.
def test_add_application_row_records_the_chosen_status_as_the_first_stage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    jobs_repo = FakeJobsRepo()
    stages_repo = FakeStagesRepo()
    app = _make_app(monkeypatch, _add_row_repos(jobs_repo, stages_repo))

    response = app.test_client().post("/api/applications", json={"company": "Acme", "status": "Recruiter Screen"})

    assert response.status_code == 201
    assert jobs_repo.inserted["job_queue_status"] == "applied"
    assert stages_repo.inserted["status"] == "recruiter_screen"


def test_add_application_row_rejects_a_status_that_is_not_a_stage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    jobs_repo = FakeJobsRepo()
    stages_repo = FakeStagesRepo()
    app = _make_app(monkeypatch, _add_row_repos(jobs_repo, stages_repo))

    response = app.test_client().post("/api/applications", json={"company": "Acme", "status": "Pending Thoughts"})

    assert response.status_code == 400
    assert "Invalid status" in response.get_json()["error"]
    assert jobs_repo.inserted is None
    assert stages_repo.inserted is None


# ─── add_application_sheet_stage ───────────────────────────────────────────


def test_add_application_stage_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    stages_repo = FakeStagesRepo()
    app = _make_app(
        monkeypatch,
        {
            "jobs": FakeJobsRepo(),
            "stages": stages_repo,
            "stage_statuses": FakeStageStatusesRepo(),
            "conn": FakeConnection(),
        },
    )
    client = app.test_client()

    response = client.post(
        "/api/applications/5/stages",
        json={"status": "applied", "date": "2026-09-29"},
    )

    assert response.status_code == 201
    assert stages_repo.inserted["status"] == "applied"
    assert stages_repo.inserted["job_id"] == 5


def test_add_application_stage_rejects_missing_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = _make_app(
        monkeypatch,
        {
            "jobs": FakeJobsRepo(),
            "stages": FakeStagesRepo(),
            "stage_statuses": FakeStageStatusesRepo(),
            "conn": FakeConnection(),
        },
    )
    client = app.test_client()

    response = client.post("/api/applications/5/stages", json={"date": "2026-09-29"})

    assert response.status_code == 400
    assert response.get_json()["error"] == "status is required"


def test_add_application_stage_rejects_missing_date(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = _make_app(
        monkeypatch,
        {
            "jobs": FakeJobsRepo(),
            "stages": FakeStagesRepo(),
            "stage_statuses": FakeStageStatusesRepo(),
            "conn": FakeConnection(),
        },
    )
    client = app.test_client()

    response = client.post("/api/applications/5/stages", json={"status": "applied"})

    assert response.status_code == 400
    assert response.get_json()["error"] == "date is required"


def test_add_application_stage_rejects_invalid_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = _make_app(
        monkeypatch,
        {
            "jobs": FakeJobsRepo(),
            "stages": FakeStagesRepo(),
            "stage_statuses": FakeStageStatusesRepo(),
            "conn": FakeConnection(),
        },
    )
    client = app.test_client()

    response = client.post(
        "/api/applications/5/stages",
        json={"status": "not_a_real_status", "date": "2026-09-29"},
    )

    assert response.status_code == 400
    assert "Invalid status" in response.get_json()["error"]
