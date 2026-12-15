# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-14
"""The `outreach_templates` row its repository returns.

tests/test_outreach_template_row.py holds the class to the migrated schema.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Self

from backend.rows.serialize import row_to_json


@dataclass(frozen=True, slots=True, kw_only=True)
class OutreachTemplateRow:
    """One saved template: every column but user_id, which the caller already
    has. The repository selects exactly these fields, and the
    /outreach-templates routes send them (frontend/src/types/contacts.ts's
    OutreachTemplate). Timestamps are TEXT columns, already ISO-8601 strings."""

    id: int
    title: str
    body: str
    created_at: str
    updated_at: str

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> Self:
        """Build from a row holding exactly this class's columns. A column the
        class doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)
