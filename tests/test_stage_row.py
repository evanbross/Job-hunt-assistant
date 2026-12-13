# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-opus-5-5 | 2026-12-13
"""StageRow against the real application_stages table: every column and only
those, a non-Optional field exactly where the column is NOT NULL, and the
repository handing back StageRow (and the API's JSON shape) for real rows."""

from __future__ import annotations

import dataclasses
from datetime import datetime

from backend.db import open_repositories
from backend.db.row_level_security import set_current_user
from backend.rows.stages import StageRow
from tests.schema_columns import is_optional, table_columns

_FIELDS = {field.name: field for field in dataclasses.fields(StageRow)}


def test_stage_row_has_a_field_for_every_column_and_no_other(pg_dsn: str) -> None:
    assert set(_FIELDS) == set(table_columns(pg_dsn, "application_stages"))


def test_stage_row_fields_are_optional_exactly_where_the_column_is_nullable(pg_dsn: str) -> None:
    columns = table_columns(pg_dsn, "application_stages")
    mismatched = {
        name: str(field.type) for name, field in _FIELDS.items() if is_optional(field) != columns[name]
    }
    assert mismatched == {}


def test_repository_returns_stage_rows_and_the_api_json_shape(pg_dsn: str) -> None:
    repos = open_repositories(pg_dsn)
    try:
        account = repos["user_accounts"].create_pending(
            "stage-row@example.com", "seed-stage-row@example.com", "2099-01-01"
        )
        user_id = account["id"]
        set_current_user(repos["conn"].cursor(), user_id)
        job_id = repos["jobs"].insert(
            user_id, {"company": "Acme", "job_title": "Engineer", "job_queue_status": "applied"}
        )
        stage_id = repos["stages"].insert(
            user_id, {"job_id": job_id, "status": "applied", "date": "2026-12-13", "notes": None}
        )
        repos["conn"].commit()

        stage = repos["stages"].get_by_id(user_id, stage_id)
        assert isinstance(stage, StageRow)
        assert isinstance(stage.created_at, datetime)
        assert repos["stages"].get_by_job_ids(user_id, [job_id]) == {job_id: [stage]}
        payload = stage.to_json()
        assert set(payload) == set(_FIELDS)
        assert payload["created_at"] == stage.created_at.isoformat(timespec="seconds")
    finally:
        repos["conn"].close()
