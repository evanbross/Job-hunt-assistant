# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-15
"""OutreachBatchRow against the real table: every column, a
non-Optional field exactly where the column is NOT NULL, and every query hands
back the class."""

from __future__ import annotations

import dataclasses

from backend.db import open_repositories
from backend.db.row_level_security import set_current_user
from backend.rows.outreach_batches import OutreachBatchRow
from tests.schema_columns import is_optional, table_columns

_FIELDS = {field.name: field for field in dataclasses.fields(OutreachBatchRow)}
_TABLE = "outreach_batches"
_NOW = "2026-01-01T00:00:00+00:00"


def test_row_has_a_field_for_every_column(pg_dsn: str) -> None:
    assert set(_FIELDS) == set(table_columns(pg_dsn, _TABLE))


def test_fields_are_optional_exactly_where_the_column_is_nullable(pg_dsn: str) -> None:
    columns = table_columns(pg_dsn, _TABLE)
    mismatched = {
        name: str(field.type) for name, field in _FIELDS.items() if is_optional(field) != columns[name]
    }
    assert mismatched == {}


def test_repository_returns_batch_rows(pg_dsn: str) -> None:
    repos = open_repositories(pg_dsn)
    try:
        account = repos["user_accounts"].create_pending(
            "outreach-batches-row@example.com", "seed-outreach-batches-row@example.com", "2099-01-01"
        )
        assert account is not None
        user_id = account.id
        set_current_user(repos["conn"].cursor(), user_id)
        cur = repos["conn"].cursor()
        contact_ids = []
        for name in ("Jane Doe", "Bob Roe"):
            cur.execute(
                "INSERT INTO contacts (user_id, full_name, dedup_key, imported_at)"
                " VALUES (%s, %s, %s, %s) RETURNING id",
                (user_id, name, name.lower(), _NOW),
            )
            contact_ids.append(cur.fetchone()["id"])
        template = repos["outreach_templates"].insert(user_id, "General", "Hi", _NOW)
        batches = repos["outreach_batches"]

        started = batches.start(user_id, template.id, False, contact_ids[0], [contact_ids[1]], 2, _NOW)
        assert type(started) is OutreachBatchRow
        assert batches.get_active(user_id) == started
        claimed = batches.claim_outcome(user_id, contact_ids[0], _NOW)
        assert type(claimed) is OutreachBatchRow
        assert claimed.to_json() == {
            "id": started.id,
            "user_id": user_id,
            "template_id": template.id,
            "use_ai": False,
            "current_contact_id": None,
            "remaining_contact_ids": [contact_ids[1]],
            "obt_claimed_contact_id": contact_ids[0],
            "total_count": 2,
            "completed_count": 1,
            "started_at": _NOW,
            "updated_at": _NOW,
        }
    finally:
        repos["conn"].close()
