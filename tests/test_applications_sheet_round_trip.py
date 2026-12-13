# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-opus-5-5 | 2026-12-10
"""The Applications Sheet's read -> edit -> write round trip against real
Postgres (2026-12-09 review finding 3). The sheet's Status and Date cells show
the latest *stage*; the edit form used to send them back, and the PUT wrote them
into jobs.job_queue_status (the queue lifecycle) and found_at. These tests drive GET
/api/applications, build the PUT body exactly as ApplicationSheetPanel.tsx's
edit form does, and check what Postgres holds afterwards."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pytest
from flask import Flask

import config
from backend.db import (
    PostgresApplicationStageRepository,
    PostgresJobRepository,
    PostgresUserAccountRepository,
    get_connection,
)
from backend.db.row_level_security import set_current_user
from backend.rows.jobs import JobRow
from routes.applications import applications_bp
from tests.db_roles import runtime_database_url
from tests.login_session import sign_in

_FOUND_AT = "2026-12-01T15:20:10+00:00"


@pytest.fixture
def client_and_user(pg_dsn: str, monkeypatch: pytest.MonkeyPatch) -> tuple[Any, int]:
    monkeypatch.setattr(config, "DATABASE_URL", runtime_database_url(pg_dsn))
    conn = get_connection(pg_dsn)
    try:
        account = PostgresUserAccountRepository(conn).create_pending(
            "sheet@example.com", "seed-sheet", "2099-01-01"
        )
        conn.commit()
    finally:
        conn.close()
    app = Flask(__name__)
    app.secret_key = "test"
    app.register_blueprint(applications_bp, url_prefix="/api")
    client = app.test_client()
    with client.session_transaction() as sess:
        sign_in(sess, account["id"])
    return client, int(account["id"])


def _with_repo(pg_dsn: str, user_id: int, action: Any) -> Any:
    conn = get_connection(pg_dsn)
    try:
        set_current_user(conn.cursor(), user_id)
        result = action(conn)
        conn.commit()
        return result
    finally:
        conn.close()


def _tracked_job_with_a_later_stage(pg_dsn: str, user_id: int) -> int:
    """Found Dec 1 at a real time, applied Dec 1, first interview Dec 8."""

    def seed(conn: Any) -> int:
        job_id = PostgresJobRepository(conn).insert(
            user_id,
            {
                "company": "Acme",
                "job_title": "Engineer",
                "job_queue_status": "applied",
                "on_sheet": 1,
                "found_at": _FOUND_AT,
                "found_at_has_time": True,
            },
        )
        stages = PostgresApplicationStageRepository(conn)
        stages.insert(user_id, {"job_id": job_id, "status": "applied", "date": "2026-12-01"})
        stages.insert(user_id, {"job_id": job_id, "status": "interview_1", "date": "2026-12-08"})
        return job_id

    return _with_repo(pg_dsn, user_id, seed)


def _job(pg_dsn: str, user_id: int, job_id: int) -> JobRow | None:  # ai: claude-opus-5-5 | 2026-12-13
    return _with_repo(pg_dsn, user_id, lambda conn: PostgresJobRepository(conn).get_by_id(user_id, job_id))


def _sheet_row(client: Any, job_id: int) -> tuple[dict[str, Any], dict[str, int]]:
    response = client.get("/api/applications")
    assert response.status_code == 200
    sheet = response.get_json()
    columns = {column["label"]: column["index"] for column in sheet["columns"]}
    [row] = [row for row in sheet["rows"] if row["row_number"] == job_id]
    return row, columns


def _instant(value: str | datetime) -> datetime:  # ai: claude-opus-5-5 | 2026-12-13
    """found_at as an instant: Postgres renders timestamptz in the session's time
    zone, so the same moment can come back as 10:20-05:00 or 15:20+00:00."""
    return value if isinstance(value, datetime) else datetime.fromisoformat(value)


def _cell(row: dict[str, Any], columns: dict[str, int], label: str) -> str:
    return row["cells"][columns[label]]["value"]


def test_saving_only_notes_keeps_found_at_and_the_queue_status(
    pg_dsn: str, client_and_user: tuple[Any, int]
) -> None:
    client, user_id = client_and_user
    job_id = _tracked_job_with_a_later_stage(pg_dsn, user_id)
    row, columns = _sheet_row(client, job_id)
    # The cells the old form read back: the latest stage's, not the job's.
    assert _cell(row, columns, "Status") == "interview_1"
    assert _cell(row, columns, "Date") == "2026-12-08"
    assert _instant(row["found_at"]) == _instant(_FOUND_AT)

    # editFormForRow + updateBodyFor with only Notes changed: no found_date.
    response = client.put(
        f"/api/applications/{job_id}",
        json={
            "company": _cell(row, columns, "Company"),
            "job_title": _cell(row, columns, "Job Title"),
            "source": _cell(row, columns, "Source"),
            "url": _cell(row, columns, "URL"),
            "notes": "Recruiter called back",
        },
    )

    assert response.status_code == 200
    job = _job(pg_dsn, user_id, job_id)
    assert job.notes == "Recruiter called back"
    assert _instant(job.found_at) == _instant(_FOUND_AT)
    assert job.found_at_has_time is True
    assert job.job_queue_status == "applied"


def test_a_stale_tab_sending_the_old_form_shape_changes_neither(
    pg_dsn: str, client_and_user: tuple[Any, int]
) -> None:
    """A browser tab still running the old bundle sends the Status and Date
    cells back as status/date; the PUT must drop them, not write them."""
    client, user_id = client_and_user
    job_id = _tracked_job_with_a_later_stage(pg_dsn, user_id)
    row, columns = _sheet_row(client, job_id)

    response = client.put(
        f"/api/applications/{job_id}",
        json={
            "company": "Acme",
            "job_title": "Engineer",
            "status": _cell(row, columns, "Status"),
            "date": _cell(row, columns, "Date"),
            "notes": "edited",
        },
    )

    assert response.status_code == 200
    job = _job(pg_dsn, user_id, job_id)
    assert _instant(job.found_at) == _instant(_FOUND_AT)
    assert job.job_queue_status == "applied"


def test_an_explicit_found_date_replaces_found_at_with_a_date_only_value(
    pg_dsn: str, client_and_user: tuple[Any, int]
) -> None:
    client, user_id = client_and_user
    job_id = _tracked_job_with_a_later_stage(pg_dsn, user_id)

    response = client.put(
        f"/api/applications/{job_id}",
        json={"company": "Acme", "job_title": "Engineer", "found_date": "2026-11-28"},
    )

    assert response.status_code == 200
    job = _job(pg_dsn, user_id, job_id)
    assert _instant(job.found_at) == _instant("2026-11-28T12:00:00+00:00")
    assert job.found_at_has_time is False
    row, columns = _sheet_row(client, job_id)
    assert _cell(row, columns, "Date") == "2026-12-08"  # still the latest stage's


def test_adding_a_row_with_a_status_label_records_it_as_the_first_stage(
    pg_dsn: str, client_and_user: tuple[Any, int]
) -> None:
    """The add form sends a stage *label*; it must land as the stage key in
    application_stages, with jobs.job_queue_status left at the queue's "applied"."""
    client, user_id = client_and_user

    response = client.post(
        "/api/applications",
        json={"company": "Globex", "job_title": "Engineer", "status": "Recruiter Screen", "date": "2026-12-05"},
    )

    assert response.status_code == 201
    response = client.get("/api/applications")
    [row] = [row for row in response.get_json()["rows"] if row["stages"]]
    assert [stage["status"] for stage in row["stages"]] == ["recruiter_screen"]
    job = _job(pg_dsn, user_id, row["row_number"])
    assert job.job_queue_status == "applied"
    assert _instant(job.found_at) == _instant("2026-12-05T12:00:00+00:00")


def test_emptying_notes_clears_them(pg_dsn: str, client_and_user: tuple[Any, int]) -> None:
    """Blank fields used to be dropped from the update, so a cleared Notes box
    came back with the old notes after saving."""
    client, user_id = client_and_user
    job_id = _tracked_job_with_a_later_stage(pg_dsn, user_id)
    client.put(f"/api/applications/{job_id}", json={"company": "Acme", "job_title": "Engineer", "notes": "temp"})

    response = client.put(f"/api/applications/{job_id}", json={"company": "Acme", "job_title": "Engineer", "notes": ""})

    assert response.status_code == 200
    assert _job(pg_dsn, user_id, job_id).notes is None
