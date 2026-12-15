# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-15
"""The rows backend/db/repositories/scanned_emails.py returns: one scanned
email, and the Emails tab's list of them with the jobs each produced.

tests/test_scanned_emails_row.py holds the classes to the migrated schema.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Self

from backend.rows.serialize import row_to_json


@dataclass(frozen=True, slots=True, kw_only=True)
class ScannedEmailRow:
    """One scanned email: every column but user_id. The timestamps are TEXT
    columns, already ISO-8601 strings; hidden is 0/1 (NULL on old rows)."""

    email_id: str
    sender_email: str | None
    email_subject: str | None
    scanned_at: str | None
    disposition: str | None
    email_date: str | None
    raw_body: str | None
    parser_error_msg: str | None
    hidden: int | None

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> Self:
        """Build from a row holding exactly this class's columns. A column the
        class doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class EmailJobRow:
    """A job the email produced, as the Emails tab lists it (a subset of the
    jobs columns, so the field names are jobs' own; job_queue_status is jobs.job_queue_status)."""

    id: int
    dedup_key: str | None
    company: str | None
    job_title: str | None
    url: str | None
    job_queue_status: str
    fit_score: int | None
    skip_reason: str | None
    certainty_level: str | None
    certainty_score: int | None
    duplicate_hint: str | None
    found_at: datetime

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class ScannedEmailWithJobsRow:
    """A scanned email plus the jobs it produced. job_id/company/job_title/
    job_status/fit_score/skip_reason repeat the first job's values (None when
    the email produced none); job_count is len(jobs)."""

    email_id: str
    sender_email: str | None
    email_subject: str | None
    scanned_at: str | None
    email_date: str | None
    disposition: str | None
    raw_body: str | None
    parser_error_msg: str | None
    hidden: int | None
    job_id: int | None
    company: str | None
    job_title: str | None
    job_status: str | None
    fit_score: int | None
    skip_reason: str | None
    job_count: int
    jobs: list[EmailJobRow]

    def to_json(self) -> dict[str, Any]:
        data = row_to_json(self)
        data["jobs"] = [job.to_json() for job in self.jobs]
        return data
