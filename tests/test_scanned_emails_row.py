# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-15
"""The scanned-email rows against the real tables: ScannedEmailRow is every
column but user_id, ScannedEmailWithJobsRow starts from the same columns, and
EmailJobRow's fields are jobs columns with the right nullability."""

from __future__ import annotations

import dataclasses

from backend.rows.scanned_emails import (
    EmailJobRow,
    ScannedEmailRow,
    ScannedEmailWithJobsRow,
)
from tests.schema_columns import is_optional, table_columns


def _fields(row_class: type) -> dict[str, dataclasses.Field]:
    return {field.name: field for field in dataclasses.fields(row_class)}


def test_scanned_email_row_is_every_column_but_user_id(pg_dsn: str) -> None:
    assert set(_fields(ScannedEmailRow)) == set(table_columns(pg_dsn, "scanned_emails")) - {"user_id"}


def test_the_list_row_starts_from_the_scanned_email_columns(pg_dsn: str) -> None:
    assert set(_fields(ScannedEmailRow)) <= set(_fields(ScannedEmailWithJobsRow))


def test_scanned_email_fields_are_optional_exactly_where_the_column_is_nullable(pg_dsn: str) -> None:
    columns = table_columns(pg_dsn, "scanned_emails")
    assert {
        name: str(field.type)
        for name, field in _fields(ScannedEmailRow).items()
        if is_optional(field) != columns[name]
    } == {}


def test_email_job_fields_are_jobs_columns_with_matching_nullability(pg_dsn: str) -> None:
    columns = table_columns(pg_dsn, "jobs")
    fields = _fields(EmailJobRow)
    assert set(fields) <= set(columns)
    assert {name: str(field.type) for name, field in fields.items() if is_optional(field) != columns[name]} == {}
