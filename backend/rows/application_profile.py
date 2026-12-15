# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-15
"""The `application_profile` row its repository returns.

tests/test_application_profile_row.py holds the class to the migrated schema.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Self

from backend.rows.serialize import row_to_json


@dataclass(frozen=True, slots=True, kw_only=True)
class ApplicationProfileRow:
    """The user's application profile: every column but user_id, which the caller already has."""

    id: int
    legal_name: str | None
    email: str | None
    phone: str | None
    street_address: str | None
    city: str | None
    state: str | None
    postal_code: str | None
    work_authorized: bool | None
    requires_visa_sponsorship: bool | None
    linkedin_url: str | None
    portfolio_url: str | None
    code_repository_url: str | None
    pronouns: str | None
    gender: str | None
    race: str | None
    is_veteran: bool | None
    has_disability: bool | None
    current_company: str | None
    updated_at: datetime
    country: str | None
    is_18_or_older: bool | None
    previous_employers: str | None
    us_citizenship_status: str | None

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> Self:
        """Build from a row holding exactly this class's columns. A column the
        class doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)
