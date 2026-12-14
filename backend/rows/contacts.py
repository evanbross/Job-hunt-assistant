# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-14
"""The `contacts` rows its repository returns: the full row, the Contacts tab's
entry (with its addresses and outreach log), and the narrower columns of the
connections badge and the staged outreach draft. Timestamps and dates are TEXT
columns, already ISO-8601 strings.

tests/test_contact_row.py holds the classes to the migrated schema.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Self

from backend.rows.serialize import row_to_json


@dataclass(frozen=True, slots=True, kw_only=True)
class ContactRef:
    """Who a contact is -- what every one of the queries selects."""

    id: int
    full_name: str
    profile_url: str | None

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> Self:
        """Build from a row holding exactly this class's columns. A column the
        class doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class StagedDraftContact(ContactRef):
    """get_staged_outreach_draft(): the draft waiting for the browser extension."""

    outreach_draft: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class CompanyContact(ContactRef):
    """get_by_company_keys(): what a job card's connections badge shows."""

    position: str
    connected_on: str | None
    company_normalized: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ContactFields(CompanyContact):
    """The columns the full row and the Contacts tab's entry share."""

    company_raw: str
    normalized_title: str
    interested: bool | None
    recruiter_type: str | None
    decided_by: str | None
    notes: str | None
    outreach_draft: str | None
    phone: str | None
    keep_informed: bool
    source: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ContactRow(ContactFields):
    """A whole row (`SELECT *`)."""

    user_id: int
    dedup_key: str
    imported_at: str
    outreach_draft_staged_at: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class OutreachContact(ContactFields):
    """list_with_outreach(): one Contacts tab entry, which GET /contacts sends
    with its outreach_score added (frontend/src/types/contacts.ts's Contact)."""

    # id, address, email_type and custom_label, most preferred first.
    emails: list[dict[str, Any]]
    # id, sent_at, response_received_at and channel of each outbound message.
    outreach: list[dict[str, Any]]
    last_outbound_at: str | None
