# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-15
"""ContactEmploymentHistoryRow against the real table: every column but
user_id, a non-Optional field exactly where the column is NOT NULL, and every
query hands back the class."""

from __future__ import annotations

import dataclasses

from backend.db import open_repositories
from backend.db.row_level_security import set_current_user
from backend.rows.contact_employment_history import ContactEmploymentHistoryRow
from tests.schema_columns import is_optional, table_columns

_FIELDS = {field.name: field for field in dataclasses.fields(ContactEmploymentHistoryRow)}
_NOW = "2026-01-01T00:00:00+00:00"
_TABLE = "contact_employment_history"


def test_history_row_has_a_field_for_every_column_but_user_id(pg_dsn: str) -> None:
    assert set(_FIELDS) == set(table_columns(pg_dsn, _TABLE)) - {"user_id"}


def test_history_fields_are_optional_exactly_where_the_column_is_nullable(pg_dsn: str) -> None:
    columns = table_columns(pg_dsn, _TABLE)
    mismatched = {
        name: str(field.type) for name, field in _FIELDS.items() if is_optional(field) != columns[name]
    }
    assert mismatched == {}


def test_repository_returns_history_rows(pg_dsn: str) -> None:
    repos = open_repositories(pg_dsn)
    try:
        account = repos["user_accounts"].create_pending(
            "history-row@example.com", "seed-history-row@example.com", "2099-01-01"
        )
        assert account is not None
        user_id = account.id
        set_current_user(repos["conn"].cursor(), user_id)
        cur = repos["conn"].cursor()
        cur.execute(
            "INSERT INTO contacts (user_id, full_name, dedup_key, imported_at)"
            " VALUES (%s, 'Jane Doe', 'jane doe', %s) RETURNING id",
            (user_id, _NOW),
        )
        contact_id = cur.fetchone()["id"]
        history = repos["contact_employment_history"]

        created = history.add(
            user_id, contact_id, company="Watchfire", title="Engineer", start_date="2015",
            end_date=None, source="manual", captured_at=_NOW,
        )
        assert type(created) is ContactEmploymentHistoryRow
        assert history.list_for_contact(user_id, contact_id) == [created]

        updated = history.update(user_id, created.id, {"end_date": "2018"})
        assert type(updated) is ContactEmploymentHistoryRow
        assert history.update(user_id, created.id, {}) == updated
        assert updated.to_json() == {
            "id": created.id,
            "contact_id": contact_id,
            "company": "Watchfire",
            "title": "Engineer",
            "start_date": "2015",
            "end_date": "2018",
            "source": "manual",
            "captured_at": _NOW,
        }
    finally:
        repos["conn"].close()
