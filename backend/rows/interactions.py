# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-15
"""The rows backend/db/repositories/interactions.py returns: one logged
interaction, alone or with the contact or job it is listed under.

tests/test_interactions_row.py holds the class to the migrated schema and
checks every query hands back its class.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Self

from backend.rows.serialize import row_to_json


@dataclass(frozen=True, slots=True, kw_only=True)
class InteractionRow:
    """One interaction: every column but user_id, which the caller already has.
    Timestamps are TEXT columns, already ISO-8601 strings."""

    id: int
    contact_id: int | None
    job_id: int | None
    occurred_at: str
    channel: str
    direction: str
    kind: str
    summary: str | None
    body_html: str | None
    source: str
    external_ref: str | None
    response_received_at: str | None
    created_at: str

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> Self:
        """Build from a row holding exactly this class's columns. A column the
        class doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class JobInteractionRow(InteractionRow):
    """An interaction in a job's timeline, with the contact's name (None when
    it isn't tied to a contact)."""

    contact_name: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class ContactInteractionRow(InteractionRow):
    """An interaction in a contact's timeline, with its job's company and title
    (None for a conversation not tied to a role)."""

    job_company: str | None
    job_title: str | None
