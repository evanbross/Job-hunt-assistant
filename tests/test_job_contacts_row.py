# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-15
"""JobContactLinkRow against the real table: every column but user_id, non-Optional exactly where the column is NOT NULL. The queries' own classes are held to their SELECTs by tests/test_leads_repository.py, which runs them against Postgres (from_db rejects a column the class lacks)."""

from __future__ import annotations

import dataclasses

from backend.rows.job_contacts import JobContactLinkRow
from tests.schema_columns import is_optional, table_columns

_FIELDS = {field.name: field for field in dataclasses.fields(JobContactLinkRow)}
_TABLE = "job_contacts"


def test_row_has_a_field_for_every_column_but_user_id(pg_dsn: str) -> None:
    assert set(_FIELDS) == set(table_columns(pg_dsn, _TABLE)) - {"user_id"}


def test_fields_are_optional_exactly_where_the_column_is_nullable(pg_dsn: str) -> None:
    columns = table_columns(pg_dsn, _TABLE)
    mismatched = {
        name: str(field.type) for name, field in _FIELDS.items() if is_optional(field) != columns[name]
    }
    assert mismatched == {}
