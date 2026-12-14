# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-14
"""The `lead_suggestions` rows its repository returns: the inbox row, the full
row, the row waiting for the AI (with its contact's title and company) and what
an upsert reports back.

tests/test_lead_suggestion_row.py holds the classes to the migrated schema.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Self

from backend.rows.serialize import row_to_json


@dataclass(frozen=True, slots=True, kw_only=True)
class LeadSuggestionRow:
    """One inbox row: every column but user_id, which the caller already has.
    The repository selects exactly these fields, and GET /lead-suggestions sends
    them (frontend/src/types/leads.ts's LeadSuggestion). Timestamps are TEXT
    columns, already ISO-8601 strings."""

    id: int
    source: str
    external_ref: str
    status: str
    detection: str | None
    reason: str | None
    counterpart_name: str
    counterpart_profile_url: str | None
    contact_id: int | None
    job_id: int | None
    conversation_title: str | None
    role_guess: str | None
    hiring_company_guess: str | None
    recruiter_company_guess: str | None
    first_message_at: str
    last_message_at: str
    message_count: int
    # linkedin_messages.ExportMessage.as_json() of each message, oldest first.
    messages: list[dict[str, Any]]
    imported_at: str
    decided_at: str | None

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> Self:
        """Build from a row holding exactly this class's columns. A column the
        class doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class LeadSuggestionFullRow(LeadSuggestionRow):
    """A whole row (`SELECT *`), as the folding of one person's rows reads it."""

    user_id: int


@dataclass(frozen=True, slots=True, kw_only=True)
class UnclassifiedSuggestion(LeadSuggestionRow):
    """list_unclassified(): a row waiting for the AI, plus what the matched
    contact says about the sender. Both are None with no matched contact."""

    contact_position: str | None
    contact_company: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class SuggestionUpsert:
    """What upsert() reports: the stored row's identity, state and links, and
    whether it was new."""

    id: int
    status: str
    contact_id: int | None
    job_id: int | None
    inserted: bool

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> SuggestionUpsert:
        return cls(**row)
