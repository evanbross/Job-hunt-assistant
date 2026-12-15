# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-15
"""The rows backend/db/repositories/leads.py returns: the Leads board's list, one
lead's drawer and the role-less open conversations.

tests/test_leads_row.py holds the classes to the migrated schema and checks
every query hands back its class.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Self

from backend.rows.serialize import row_to_json


@dataclass(frozen=True, slots=True, kw_only=True)
class LeadListRow:
    """One lead on the board: a tracked job plus its latest stage, primary
    contact (and the address shown for them), when anything was last logged and
    how many people are attached. job_status is jobs.job_queue_status; the
    latest_stage_* fields are None for a job with no stage yet."""

    id: int
    company: str | None
    job_title: str | None
    url: str | None
    origin: str
    next_follow_up: str | None
    found_at: datetime
    job_status: str
    latest_stage_status: str | None
    latest_stage_date: str | None
    primary_contact_id: int | None
    primary_contact_name: str | None
    primary_contact_company: str | None
    primary_contact_email: str | None
    primary_contact_email_type: str | None
    primary_contact_email_label: str | None
    last_interaction_at: str | None
    contact_count: int

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> Self:
        """Build from a row holding exactly this class's columns. A column the
        class doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class LeadDetailRow:
    """One tracked job with the fields the lead drawer edits and shows."""

    id: int
    company: str | None
    job_title: str | None
    url: str | None
    source: str | None
    origin: str
    job_status: str
    found_at: datetime
    found_at_has_time: bool
    next_follow_up: str | None
    summary_html: str | None
    job_description: str | None
    notes: str | None

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> Self:
        """Build from a row holding exactly this class's columns. A column the
        class doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenConversationRow:
    """A contact whose latest interaction isn't tied to a job, with the address
    shown for them (email* are None when they have none)."""

    contact_id: int
    full_name: str
    company_raw: str
    position: str
    recruiter_type: str | None
    keep_informed: bool
    email: str | None
    email_type: str | None
    email_label: str | None
    last_interaction_at: str
    last_channel: str
    last_summary: str | None

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> Self:
        """Build from a row holding exactly this class's columns. A column the
        class doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)
