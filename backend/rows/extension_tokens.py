# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-15
"""The `extension_tokens` row its repository returns.

tests/test_extension_tokens_row.py holds the class to the migrated schema.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Self

from backend.rows.serialize import row_to_json


@dataclass(frozen=True, slots=True, kw_only=True)
class ExtensionTokenRow:
    """One extension token as the app shows it: every column but token_hash, which only the auth lookup ever compares and which must never leave the repository. Timestamps are TEXT columns, already ISO-8601 strings."""

    id: int
    token_prefix: str
    label: str
    created_at: str
    last_used_at: str | None
    expires_at: str | None
    revoked_at: str | None
    user_id: int

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> Self:
        """Build from a row holding exactly this class's columns. A column the
        class doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)
