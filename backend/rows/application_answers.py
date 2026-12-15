# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-15
"""The `application_answers` row its repository returns.

tests/test_application_answers_row.py holds the class to the migrated schema.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Self

from backend.rows.serialize import row_to_json


# ai: claude-sonnet-5-5 | 2026-12-15
@dataclass(frozen=True, slots=True, kw_only=True)
class AnswerAlias:
    """Another wording of the question that resolves to the same saved answer."""

    id: int
    question_text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ApplicationAnswerRow:
    """One saved answer to an application question, with the other wordings (aliases) that resolve to it. Every column but user_id."""

    id: int
    question_text: str
    question_normalized: str
    answer_text: str
    platform: str | None
    updated_at: datetime
    use_count: int
    last_used_at: datetime | None
    aliases: list[AnswerAlias]

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> Self:
        """Build from a row holding exactly this class's columns. A column the
        class doesn't declare raises TypeError rather than being dropped."""
        fields = dict(row)
        fields["aliases"] = [AnswerAlias(**alias) for alias in fields["aliases"]]
        return cls(**fields)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)
