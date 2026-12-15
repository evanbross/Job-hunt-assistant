# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-15
"""RelevanceFeedbackRow against the real table: every column but user_id, a
non-Optional field exactly where the column is NOT NULL, and every query hands
back the class."""

from __future__ import annotations

import dataclasses

from backend.db import open_repositories
from backend.db.row_level_security import set_current_user
from backend.rows.relevance_feedback import RelevanceFeedbackRow
from tests.schema_columns import is_optional, table_columns

_FIELDS = {field.name: field for field in dataclasses.fields(RelevanceFeedbackRow)}
_TABLE = "relevance_feedback"


def test_row_has_a_field_for_every_column_but_user_id(pg_dsn: str) -> None:
    assert set(_FIELDS) == set(table_columns(pg_dsn, _TABLE)) - {"user_id"}


def test_fields_are_optional_exactly_where_the_column_is_nullable(pg_dsn: str) -> None:
    columns = table_columns(pg_dsn, _TABLE)
    mismatched = {
        name: str(field.type) for name, field in _FIELDS.items() if is_optional(field) != columns[name]
    }
    assert mismatched == {}


def test_repository_returns_rows(pg_dsn: str) -> None:
    repos = open_repositories(pg_dsn)
    try:
        account = repos["user_accounts"].create_pending(
            "relevance-feedback-row@example.com", "seed-relevance-feedback-row@example.com", "2099-01-01"
        )
        assert account is not None
        user_id = account.id
        set_current_user(repos["conn"].cursor(), user_id)
        feedback = repos["feedback"]
        feedback.insert(
            user_id,
            {"sender_email": "jobs@example.com", "subject_pattern": "Staff engineer",
             "is_relevant": 1, "source_name": "Example", "created_at": "2026-01-01T00:00:00+00:00"},
        )
        rows = feedback.get_all(user_id)
        assert [type(row) for row in rows] == [RelevanceFeedbackRow]
        match = feedback.find_match(user_id, "jobs@example.com", "Staff engineer opening")
        assert match is not None
        assert match == rows[0]
        domain_match = feedback.find_match(user_id, "other@example.com", "Staff engineer opening")
        assert domain_match == rows[0]
        assert match.to_json() == {
            "id": match.id, "sender_email": "jobs@example.com", "subject_pattern": "Staff engineer",
            "is_relevant": 1, "source_name": "Example", "created_at": "2026-01-01T00:00:00+00:00",
        }
    finally:
        repos["conn"].close()
