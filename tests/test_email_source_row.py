# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-13
"""EmailSourceRow against the real email_sources table: every column and only
those, a non-Optional field exactly where the column is NOT NULL, and the
repository handing back the class for real rows."""

from __future__ import annotations

import dataclasses

from backend.db import open_repositories
from backend.db.row_level_security import set_current_user
from backend.rows.email_sources import EmailSourceRow
from tests.schema_columns import is_optional, table_columns

_FIELDS = {field.name: field for field in dataclasses.fields(EmailSourceRow)}


def test_email_source_row_has_a_field_for_every_column_and_no_other(pg_dsn: str) -> None:
    assert set(_FIELDS) == set(table_columns(pg_dsn, "email_sources"))


def test_email_source_row_fields_are_optional_exactly_where_the_column_is_nullable(pg_dsn: str) -> None:
    columns = table_columns(pg_dsn, "email_sources")
    mismatched = {
        name: str(field.type) for name, field in _FIELDS.items() if is_optional(field) != columns[name]
    }
    assert mismatched == {}


def test_repository_returns_email_source_rows(pg_dsn: str) -> None:
    repos = open_repositories(pg_dsn)
    try:
        account = repos["user_accounts"].create_pending(
            "email-source-row@example.com", "seed-email-source-row@example.com", "2099-01-01"
        )
        assert account is not None
        user_id = account.id
        set_current_user(repos["conn"].cursor(), user_id)
        source_id = repos["sources"].insert(
            user_id,
            {"name": "Greenhouse", "match_type": "sender_email", "match_value": "jobs@greenhouse.io", "enabled": 1},
        )
        repos["conn"].commit()

        source = repos["sources"].get_by_id(user_id, source_id)
        assert isinstance(source, EmailSourceRow)
        assert source.subject_filter_match_mode == "text"  # the column's default
        assert set(source.to_json()) == set(_FIELDS)
        assert EmailSourceRow.from_db(source.to_json()) == source
        assert [type(row) for row in repos["sources"].get_enabled(user_id)] == [EmailSourceRow]
        assert repos["sources"].get_by_match(user_id, "sender_email", "JOBS@greenhouse.io") == source
    finally:
        repos["conn"].close()
