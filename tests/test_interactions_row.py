# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-15
"""InteractionRow against the real table: every column but user_id, non-Optional exactly where the column is NOT NULL. The two listing classes extend it with a joined column pair; tests/test_leads_repository.py runs their queries against Postgres."""

from __future__ import annotations

import dataclasses

from backend.rows.interactions import InteractionRow
from tests.schema_columns import is_optional, table_columns

_FIELDS = {field.name: field for field in dataclasses.fields(InteractionRow)}
_TABLE = "interactions"


def test_row_has_a_field_for_every_column_but_user_id(pg_dsn: str) -> None:
    assert set(_FIELDS) == set(table_columns(pg_dsn, _TABLE)) - {"user_id"}


def test_fields_are_optional_exactly_where_the_column_is_nullable(pg_dsn: str) -> None:
    columns = table_columns(pg_dsn, _TABLE)
    mismatched = {
        name: str(field.type) for name, field in _FIELDS.items() if is_optional(field) != columns[name]
    }
    assert mismatched == {}
