# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-14
"""OutreachTemplateRow against the real table: every column but user_id, a
non-Optional field exactly where the column is NOT NULL, and every query hands
back the class."""

from __future__ import annotations

import dataclasses

from backend.db import open_repositories
from backend.db.row_level_security import set_current_user
from backend.rows.outreach_templates import OutreachTemplateRow
from tests.schema_columns import is_optional, table_columns

_FIELDS = {field.name: field for field in dataclasses.fields(OutreachTemplateRow)}
_NOW = "2026-01-01T00:00:00+00:00"


def test_template_row_has_a_field_for_every_column_but_user_id(pg_dsn: str) -> None:
    assert set(_FIELDS) == set(table_columns(pg_dsn, "outreach_templates")) - {"user_id"}


def test_template_fields_are_optional_exactly_where_the_column_is_nullable(pg_dsn: str) -> None:
    columns = table_columns(pg_dsn, "outreach_templates")
    mismatched = {
        name: str(field.type) for name, field in _FIELDS.items() if is_optional(field) != columns[name]
    }
    assert mismatched == {}


def test_repository_returns_template_rows(pg_dsn: str) -> None:
    repos = open_repositories(pg_dsn)
    try:
        account = repos["user_accounts"].create_pending(
            "template-row@example.com", "seed-template-row@example.com", "2099-01-01"
        )
        assert account is not None
        user_id = account.id
        set_current_user(repos["conn"].cursor(), user_id)
        templates = repos["outreach_templates"]

        created = templates.insert(user_id, "General", "Hi {first_name}", _NOW)
        assert type(created) is OutreachTemplateRow
        assert templates.get_by_id(user_id, created.id) == created
        assert templates.list_for_user(user_id) == [created]

        updated = templates.update(user_id, created.id, "Recruiters", "Hello", _NOW)
        assert type(updated) is OutreachTemplateRow
        # What the /outreach-templates routes send.
        assert updated.to_json() == {
            "id": created.id,
            "title": "Recruiters",
            "body": "Hello",
            "created_at": _NOW,
            "updated_at": _NOW,
        }
    finally:
        repos["conn"].close()
