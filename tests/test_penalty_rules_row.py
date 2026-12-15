# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-15
"""PenaltyRuleRow against the real table: every column but user_id, a
non-Optional field exactly where the column is NOT NULL, and every query hands
back the class."""

from __future__ import annotations

import dataclasses

from backend.db import open_repositories
from backend.db.row_level_security import set_current_user
from backend.rows.penalty_rules import PenaltyRuleRow
from tests.schema_columns import is_optional, table_columns

_FIELDS = {field.name: field for field in dataclasses.fields(PenaltyRuleRow)}
_TABLE = "penalty_rules"


def test_row_has_a_field_for_every_column_but_user_id(pg_dsn: str) -> None:
    assert set(_FIELDS) == set(table_columns(pg_dsn, _TABLE)) - {"user_id"}


def test_fields_are_optional_exactly_where_the_column_is_nullable(pg_dsn: str) -> None:
    columns = table_columns(pg_dsn, _TABLE)
    mismatched = {
        name: str(field.type) for name, field in _FIELDS.items() if is_optional(field) != columns[name]
    }
    assert mismatched == {}


def test_repository_returns_rows(pg_dsn: str) -> None:
    repos = open_repositories(pg_dsn)
    try:
        account = repos["user_accounts"].create_pending(
            "penalty-rules-row@example.com", "seed-penalty-rules-row@example.com", "2099-01-01"
        )
        assert account is not None
        user_id = account.id
        set_current_user(repos["conn"].cursor(), user_id)
        penalties = repos["penalties"]
        rule_id = penalties.insert(
            user_id, {"rule_text": "on-site", "penalty_points": 5, "enabled": 1, "scope": "any"}
        )
        fetched = penalties.get_by_id(user_id, rule_id)
        assert type(fetched) is PenaltyRuleRow
        assert penalties.get_all(user_id) == [fetched]
        assert penalties.get_enabled(user_id) == [fetched]
        assert fetched.to_json() == {
            "id": rule_id, "rule_text": "on-site", "penalty_points": 5, "enabled": 1, "scope": "any",
        }
    finally:
        repos["conn"].close()
