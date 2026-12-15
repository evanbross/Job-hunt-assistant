# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-15
"""The rows the Contacts tab's two reports are built from: one per company
(backend/db/repositories/companies.py) and one per normalized title
(backend/db/repositories/title_rules.py). Both are grouped from contacts in
Python, not read from one table, so the classes are written by hand.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True, slots=True, kw_only=True)
class CompanyReportRow:
    """A company with at least one recruiter-flagged contact. company_raw is the
    first non-blank spelling seen (the normalized name if none); workforce is
    'unknown' when the user hasn't set it."""

    company_normalized: str
    company_raw: str
    contact_count: int
    recruiter_count: int
    is_agency: bool
    workforce: str
    notes: str | None

    def to_json(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class TitleReportRow:
    """A normalized contact title with how many contacts carry it, how many are
    already decided (flagged) and the user's rule for it, if any. title is the
    first non-blank spelling seen ("(no title)" if none)."""

    normalized_title: str
    title: str
    contact_count: int
    flagged_count: int
    unflagged_count: int
    rule_exists: bool
    rule_recruiter_type: str | None

    def to_json(self) -> dict[str, Any]:
        return asdict(self)
