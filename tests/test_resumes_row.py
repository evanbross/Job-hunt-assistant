# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-15
"""ResumeRow and ResumeFileRow against the real table: together they cover every
column but user_id (plus the computed has_file), and each field is Optional
exactly where its column is nullable."""

from __future__ import annotations

import dataclasses

from backend.rows.resumes import ResumeFileRow, ResumeRow
from tests.schema_columns import is_optional, table_columns

_TABLE = "resume"
_SUMMARY = {field.name: field for field in dataclasses.fields(ResumeRow)}
_FILE = {field.name: field for field in dataclasses.fields(ResumeFileRow)}


def test_summary_is_every_column_but_user_id_and_the_pdf_plus_has_file(pg_dsn: str) -> None:
    columns = set(table_columns(pg_dsn, _TABLE))
    assert set(_SUMMARY) == (columns - {"user_id", "file_encrypted"}) | {"has_file"}


def test_file_row_is_the_filename_and_the_encrypted_pdf(pg_dsn: str) -> None:
    assert set(_FILE) <= set(table_columns(pg_dsn, _TABLE))
    assert set(_FILE) == {"filename", "file_encrypted"}


def test_fields_are_optional_exactly_where_the_column_is_nullable(pg_dsn: str) -> None:
    columns = table_columns(pg_dsn, _TABLE)
    mismatched = {
        name: str(field.type)
        for name, field in {**_SUMMARY, **_FILE}.items()
        if name != "has_file" and is_optional(field) != columns[name]
    }
    assert mismatched == {}
