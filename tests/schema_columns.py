# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-opus-5-5 | 2026-12-13
"""The migrated schema's columns, for the row-class contract tests
(tests/test_*_row.py): each holds a backend/rows/ class to its table."""

from __future__ import annotations

import dataclasses

from backend.db import get_connection


def table_columns(pg_dsn: str, table: str) -> dict[str, bool]:
    """Column name -> whether it is nullable, for *table* in the test database."""
    conn = get_connection(pg_dsn)
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT column_name, is_nullable FROM information_schema.columns"
            " WHERE table_schema = 'public' AND table_name = %s",
            (table,),
        )
        return {row["column_name"]: row["is_nullable"] == "YES" for row in cur.fetchall()}
    finally:
        conn.close()


def is_optional(field: dataclasses.Field[object]) -> bool:
    """Whether a row-class field admits None. Annotations are strings under
    `from __future__ import annotations`."""
    return "None" in str(field.type).split(" | ")
