# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-14
"""The lead_suggestions row classes against the real table: the full row has every
column and only those, a non-Optional field exactly where the column is NOT NULL,
and each query hands back its class."""

from __future__ import annotations

import dataclasses
from typing import Any

from backend.db import open_repositories
from backend.db.row_level_security import set_current_user
from backend.rows.lead_suggestions import (
    LeadSuggestionFullRow,
    LeadSuggestionRow,
    SuggestionUpsert,
    UnclassifiedSuggestion,
)
from tests.schema_columns import is_optional, table_columns

_FIELDS = {field.name: field for field in dataclasses.fields(LeadSuggestionFullRow)}


def _suggestion(ref: str, message_ref: str, sent_at: str) -> dict[str, Any]:
    message = {
        "external_ref": message_ref,
        "sent_at": sent_at,
        "sender_name": "Rita Recruiter",
        "from_owner": False,
        "subject": "",
        "text": "Are you open to a role?",
    }
    return {
        "source": "linkedin_messages",
        "external_ref": ref,
        "status": "unclassified",
        "counterpart_name": "Rita Recruiter",
        "first_message_at": sent_at,
        "last_message_at": sent_at,
        "message_count": 1,
        "messages": [message],
    }


def test_lead_suggestion_row_has_a_field_for_every_column_and_no_other(pg_dsn: str) -> None:
    assert set(_FIELDS) == set(table_columns(pg_dsn, "lead_suggestions"))


def test_lead_suggestion_fields_are_optional_exactly_where_the_column_is_nullable(pg_dsn: str) -> None:
    columns = table_columns(pg_dsn, "lead_suggestions")
    mismatched = {
        name: str(field.type) for name, field in _FIELDS.items() if is_optional(field) != columns[name]
    }
    assert mismatched == {}


def test_repository_returns_lead_suggestion_rows(pg_dsn: str) -> None:
    repos = open_repositories(pg_dsn)
    try:
        account = repos["user_accounts"].create_pending(
            "lead-suggestion-row@example.com", "seed-lead-suggestion-row@example.com", "2099-01-01"
        )
        assert account is not None
        user_id = account.id
        set_current_user(repos["conn"].cursor(), user_id)
        suggestions = repos["lead_suggestions"]

        older = suggestions.upsert(
            user_id, _suggestion("ref-a", "conv-a/1", "2026-01-01T00:00:00+00:00"), "2026-01-03T00:00:00+00:00"
        )
        assert isinstance(older, SuggestionUpsert)
        assert (older.status, older.contact_id, older.job_id, older.inserted) == ("unclassified", None, None, True)
        newer = suggestions.upsert(
            user_id, _suggestion("ref-b", "conv-b/1", "2026-01-02T00:00:00+00:00"), "2026-01-03T00:00:00+00:00"
        )

        (waiting, _) = suggestions.list_unclassified(user_id, 5)
        assert isinstance(waiting, UnclassifiedSuggestion)
        assert (waiting.contact_position, waiting.contact_company) == (None, None)

        listed = suggestions.get(user_id, older.id)
        assert type(listed) is LeadSuggestionRow
        # What GET /lead-suggestions sends: every column but user_id.
        assert set(listed.to_json()) == set(_FIELDS) - {"user_id"}
        assert [type(row) for row in suggestions.list_by_status(user_id, "unclassified")] == [LeadSuggestionRow] * 2

        holders = suggestions.holding_conversations(user_id, ["conv-a", "conv-b"])
        assert [type(row) for row in holders] == [LeadSuggestionFullRow] * 2
        assert suggestions.with_ref(user_id, "linkedin_messages", "ref-a") == holders[0]
        assert suggestions.with_counterpart_name(user_id, "rita recruiter") == holders

        # Equal status, so the more recently active row is kept, holding both messages.
        assert suggestions.fold(user_id, holders, "ref-a") == newer.id
        folded = suggestions.with_ref(user_id, "linkedin_messages", "ref-a")
        assert folded is not None
        assert (folded.id, folded.message_count, folded.first_message_at) == (newer.id, 2, "2026-01-01T00:00:00+00:00")
        assert [m["external_ref"] for m in folded.messages] == ["conv-a/1", "conv-b/1"]
    finally:
        repos["conn"].close()
