# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-15
"""The `company_aliases` row its repository returns.

tests/test_company_aliases_row.py holds the class to the migrated schema.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Self

from backend.rows.serialize import row_to_json


@dataclass(frozen=True, slots=True, kw_only=True)
class CompanyAliasRow:
    """One company alias: every column but user_id, which the caller already has."""

    id: int
    alias_company: str
    alias_normalized: str
    canonical_company: str
    canonical_normalized: str
    created_at: str

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> Self:
        """Build from a row holding exactly this class's columns. A column the
        class doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)
