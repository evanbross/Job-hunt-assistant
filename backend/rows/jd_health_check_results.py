# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-15
"""The `jd_health_check_results` row its repository returns.

tests/test_jd_health_check_results_row.py holds the class to the migrated schema.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Self

from backend.rows.serialize import row_to_json


@dataclass(frozen=True, slots=True, kw_only=True)
class JdHealthCheckResultRow:
    """One JD health-check result: every column but user_id, which the caller already has."""

    id: int
    run_at: str
    target_id: int | None
    platform: str
    url: str
    label: str
    success: int
    error_message: str | None
    extracted_title: str | None
    extracted_company: str | None
    text_length: int | None
    confidence_level: str | None
    triggered_by: str

    @classmethod
    def from_db(cls, row: Mapping[str, Any]) -> Self:
        """Build from a row holding exactly this class's columns. A column the
        class doesn't declare raises TypeError rather than being dropped."""
        return cls(**row)

    def to_json(self) -> dict[str, Any]:
        return row_to_json(self)
