# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-opus-5-5 | 2026-12-13
"""CareerSiteSourceRow and RecaptureDueSource against the real
career_site_sources table: every column and only those, a non-Optional field
exactly where the column is NOT NULL, and the repository handing back the
classes for real rows."""

from __future__ import annotations

import dataclasses

from backend.db import open_repositories
from backend.db.row_level_security import set_current_user
from backend.rows.career_sites import CareerSiteSourceRow, RecaptureDueSource
from tests.schema_columns import is_optional, table_columns

_FIELDS = {field.name: field for field in dataclasses.fields(CareerSiteSourceRow)}


def test_source_row_has_a_field_for_every_column_and_no_other(pg_dsn: str) -> None:
    assert set(_FIELDS) == set(table_columns(pg_dsn, "career_site_sources"))


def test_source_row_fields_are_optional_exactly_where_the_column_is_nullable(pg_dsn: str) -> None:
    columns = table_columns(pg_dsn, "career_site_sources")
    mismatched = {
        name: str(field.type) for name, field in _FIELDS.items() if is_optional(field) != columns[name]
    }
    assert mismatched == {}


def test_recapture_due_source_is_the_row_plus_its_due_time() -> None:
    due_fields = {field.name for field in dataclasses.fields(RecaptureDueSource)}
    assert due_fields == {*_FIELDS, "next_capture_due_at"}


def test_repository_returns_source_rows(pg_dsn: str) -> None:
    repos = open_repositories(pg_dsn)
    try:
        account = repos["user_accounts"].create_pending(
            "source-row@example.com", "seed-source-row@example.com", "2099-01-01"
        )
        user_id = account.id if account else 0
        set_current_user(repos["conn"].cursor(), user_id)
        source_id = repos["career_sites"].insert(
            user_id,
            {
                "name": "Acme careers",
                "url": "https://acme.example/careers",
                "last_captured_at": "2026-01-01T00:00:00+00:00",
                "recapture_interval_days": 1,
            },
        )
        repos["conn"].commit()

        source = repos["career_sites"].get_by_id(user_id, source_id)
        assert isinstance(source, CareerSiteSourceRow)
        assert source.to_json()["url"] == "https://acme.example/careers"
        assert CareerSiteSourceRow.from_db(source.to_json()) == source  # the import task's round trip
        due = repos["career_sites"].get_due_recapture(user_id)
        assert [type(row) for row in due] == [RecaptureDueSource]
        assert due[0].id == source_id
    finally:
        repos["conn"].close()
