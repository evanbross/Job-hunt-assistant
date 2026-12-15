# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-15
"""ExtensionTokenRow against the real table: every column but token_hash (the secret), a
non-Optional field exactly where the column is NOT NULL, and every query hands
back the class."""

from __future__ import annotations

import dataclasses

from backend.db import open_repositories
from backend.db.row_level_security import set_current_user
from backend.rows.extension_tokens import ExtensionTokenRow
from tests.schema_columns import is_optional, table_columns

_FIELDS = {field.name: field for field in dataclasses.fields(ExtensionTokenRow)}
_TABLE = "extension_tokens"


def test_row_has_a_field_for_every_column_but_token_hash(pg_dsn: str) -> None:
    assert set(_FIELDS) == set(table_columns(pg_dsn, _TABLE)) - {"token_hash"}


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
            "extension-tokens-row@example.com", "seed-extension-tokens-row@example.com", "2099-01-01"
        )
        assert account is not None
        user_id = account.id
        set_current_user(repos["conn"].cursor(), user_id)
        tokens = repos["extension_tokens"]
        created = tokens.create(
            user_id, "hash-of-secret", "jha_abcd", "Laptop", "2026-01-01T00:00:00+00:00", None
        )
        assert type(created) is ExtensionTokenRow
        assert tokens.list_for_user(user_id) == [created]
        assert tokens.get_active_by_hash("hash-of-secret", "2026-06-01T00:00:00+00:00") == created
        # The secret hash never reaches the row: nothing in it holds the hash.
        assert "hash-of-secret" not in created.to_json().values()
        assert created.to_json() == {
            "id": created.id, "user_id": user_id, "token_prefix": "jha_abcd", "label": "Laptop",
            "created_at": "2026-01-01T00:00:00+00:00", "last_used_at": None,
            "expires_at": None, "revoked_at": None,
        }
    finally:
        repos["conn"].close()
