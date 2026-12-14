# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-14
"""The contacts row classes against the real table: the full row has every column
and only those, a non-Optional field exactly where the column is NOT NULL, and
each query hands back its class."""

from __future__ import annotations

import dataclasses

from backend.db import open_repositories
from backend.db.row_level_security import set_current_user
from backend.rows.contacts import (
    CompanyContact,
    ContactRow,
    OutreachContact,
    StagedDraftContact,
)
from tests.schema_columns import is_optional, table_columns

_FIELDS = {field.name: field for field in dataclasses.fields(ContactRow)}
# Built from other tables, not columns of contacts.
_COMPUTED = {"emails", "outreach", "last_outbound_at"}


def test_contact_row_has_a_field_for_every_column_and_no_other(pg_dsn: str) -> None:
    assert set(_FIELDS) == set(table_columns(pg_dsn, "contacts"))


def test_contact_fields_are_optional_exactly_where_the_column_is_nullable(pg_dsn: str) -> None:
    columns = table_columns(pg_dsn, "contacts")
    mismatched = {
        f"{row_class.__name__}.{field.name}": str(field.type)
        for row_class in (ContactRow, CompanyContact, StagedDraftContact, OutreachContact)
        for field in dataclasses.fields(row_class)
        if field.name not in _COMPUTED and is_optional(field) != columns[field.name]
    }
    assert mismatched == {}


def test_repository_returns_contact_rows(pg_dsn: str) -> None:
    repos = open_repositories(pg_dsn)
    try:
        account = repos["user_accounts"].create_pending(
            "contact-row@example.com", "seed-contact-row@example.com", "2099-01-01"
        )
        assert account is not None
        user_id = account.id
        set_current_user(repos["conn"].cursor(), user_id)
        contacts = repos["contacts"]
        contact_id, _ = contacts.create_manual(
            user_id,
            {
                "dedup_key": "jane doe|acme",
                "full_name": "Jane Doe",
                "company_raw": "Acme",
                "company_normalized": "acme",
                "position": "CTO",
                "normalized_title": "cto",
                "profile_url": "https://www.linkedin.com/in/jane-doe",
            },
            {},
            "2026-01-01T00:00:00+00:00",
        )

        contact = contacts.get_by_id(user_id, contact_id)
        assert type(contact) is ContactRow
        assert (contact.keep_informed, contact.source) == (False, "manual")
        assert contacts.get_all(user_id) == [contact]

        (badge,) = contacts.get_by_company_keys(user_id, ["acme"])
        assert type(badge) is CompanyContact
        assert (badge.id, badge.position) == (contact_id, "CTO")

        (entry,) = contacts.list_with_outreach(user_id)
        assert type(entry) is OutreachContact
        assert (entry.emails, entry.outreach, entry.last_outbound_at) == ([], [], None)
        # What GET /contacts sends, before its outreach_score.
        assert set(entry.to_json()) == {field.name for field in dataclasses.fields(OutreachContact)}

        assert contacts.stage_outreach_draft(user_id, contact_id, "Hi Jane", "2026-01-02T00:00:00+00:00")
        staged = contacts.get_staged_outreach_draft(user_id, "2026-01-01T00:00:00+00:00")
        assert type(staged) is StagedDraftContact
        assert (staged.id, staged.outreach_draft) == (contact_id, "Hi Jane")
    finally:
        repos["conn"].close()
