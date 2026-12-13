# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-opus-5-5 | 2026-12-13
"""Rows of the `user_accounts` table, as its repository returns them.

UserAccountRow is a full row; AdminAccountSummary is list_for_admin's
narrowed one, which leaves out every secret. tests/test_user_account_row.py
holds both to the migrated schema.

A full row holds password_hash and verification_token_hash, so it is never a
response body: routes build their own payload from the fields they mean to
show. AdminAccountSummary has a to_json() because the admin list sends it whole.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from backend.rows.serialize import row_to_json


@dataclass(frozen=True, slots=True, kw_only=True)
class UserAccountRow:
    id: int
    email: str
    password_hash: str | None
    updated_at: datetime
    name: str | None
    pending_email: str | None
    verification_token_hash: str | None
    verification_purpose: str | None
    verification_expires_at: datetime | None
    must_complete_setup: bool
    bootstrap_password_pending: bool
    deletion_requested_at: datetime | None
    role: str
    disabled_at: datetime | None
    created_at: datetime | None
    last_login_at: datetime | None
    terms_accepted_version: str | None
    terms_accepted_at: datetime | None
    session_version: int

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> UserAccountRow:
        """Build from a `SELECT *` (or `RETURNING *`) row of user_accounts. A
        column the class doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)


@dataclass(frozen=True, slots=True, kw_only=True)
class AdminAccountSummary:
    """One account in the admin's account list: identity and state only."""

    id: int
    email: str
    name: str | None
    role: str
    created_at: datetime | None
    last_login_at: datetime | None
    disabled_at: datetime | None
    deletion_requested_at: datetime | None
    registration_pending: bool

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> AdminAccountSummary:
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)
