# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-opus-5-5 | 2026-12-13
"""UserAccountRow and AdminAccountSummary against the real user_accounts table:
every column and only those, a non-Optional field exactly where the column is
NOT NULL, and the repository handing back the classes for real rows."""

from __future__ import annotations

import dataclasses
from datetime import datetime

from backend.db import open_repositories
from backend.rows.user_accounts import AdminAccountSummary, UserAccountRow
from tests.schema_columns import is_optional, table_columns

_FIELDS = {field.name: field for field in dataclasses.fields(UserAccountRow)}
_SUMMARY_FIELDS = {field.name: field for field in dataclasses.fields(AdminAccountSummary)}


def test_user_account_row_has_a_field_for_every_column_and_no_other(pg_dsn: str) -> None:
    assert set(_FIELDS) == set(table_columns(pg_dsn, "user_accounts"))


def test_user_account_row_fields_are_optional_exactly_where_the_column_is_nullable(
    pg_dsn: str,
) -> None:
    columns = table_columns(pg_dsn, "user_accounts")
    mismatched = {
        name: str(field.type) for name, field in _FIELDS.items() if is_optional(field) != columns[name]
    }
    assert mismatched == {}


def test_admin_summary_is_a_secret_free_subset_plus_registration_pending() -> None:
    shared = set(_SUMMARY_FIELDS) - {"registration_pending"}
    assert shared <= set(_FIELDS)
    assert not shared & {"password_hash", "verification_token_hash", "pending_email"}
    differing = {
        name: (str(_SUMMARY_FIELDS[name].type), str(_FIELDS[name].type))
        for name in shared
        if str(_SUMMARY_FIELDS[name].type) != str(_FIELDS[name].type)
    }
    assert differing == {}


def test_repository_returns_account_rows_and_summaries(pg_dsn: str) -> None:
    repos = open_repositories(pg_dsn)
    try:
        account = repos["user_accounts"].create_pending(
            "account-row@example.com", "seed-account-row@example.com", "2099-01-01"
        )
        repos["conn"].commit()
        assert isinstance(account, UserAccountRow)
        assert isinstance(account.updated_at, datetime)
        assert repos["user_accounts"].get(account.id) == account

        summaries = {s.id: s for s in repos["user_accounts"].list_for_admin()}
        summary = summaries[account.id]
        assert isinstance(summary, AdminAccountSummary)
        assert summary.registration_pending is True
        assert summary.to_json()["created_at"] == (
            account.created_at.isoformat(timespec="seconds") if account.created_at else None
        )
    finally:
        repos["conn"].close()
