# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-15
"""The rows backend/db/repositories/job_contacts.py returns: a job-to-contact
link, the people on a job and the jobs a contact is attached to.

tests/test_job_contacts_row.py holds the link class to the migrated schema and
checks every query hands back its class.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Self

from backend.rows.serialize import row_to_json


@dataclass(frozen=True, slots=True, kw_only=True)
class JobContactLinkRow:
    """One job_contacts row: every column but user_id, which the caller already
    has. created_at is a TEXT column, already an ISO-8601 string."""

    id: int
    job_id: int
    contact_id: int
    role: str
    is_primary: bool
    created_at: str

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> Self:
        """Build from a row holding exactly this class's columns. A column the
        class doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class JobPersonRow:
    """A person on a job, with what the lead drawer shows. emails is the
    contact's addresses as the JSON list emails_json_sql builds."""

    id: int
    full_name: str
    company_raw: str
    position: str
    phone: str | None
    emails: list[dict[str, Any]]
    profile_url: str | None
    recruiter_type: str | None
    keep_informed: bool
    role: str
    is_primary: bool

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> Self:
        """Build from a row holding exactly this class's columns. A column the
        class doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class ContactJobRow:
    """A job a contact is attached to, with its latest stage (None when it has
    none yet) and jobs.job_queue_status as job_status -- callers combine the two
    with effective_application_status()."""

    job_id: int
    company: str | None
    job_title: str | None
    origin: str
    role: str
    is_primary: bool
    latest_stage_status: str | None
    job_status: str

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> Self:
        """Build from a row holding exactly this class's columns. A column the
        class doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)
