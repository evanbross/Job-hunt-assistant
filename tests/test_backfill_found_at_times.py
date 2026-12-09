# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-opus-5-5 | 2026-12-08
"""scripts/backfill_found_at_times.py's plan: which date-only jobs get a real time."""

from __future__ import annotations

import importlib.util
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType


def _load_script() -> ModuleType:  # same file-path load as test_certainty_rejudge.py's script tests
    path = Path(__file__).resolve().parents[1] / "scripts" / "backfill_found_at_times.py"
    spec = importlib.util.spec_from_file_location("backfill_found_at_times", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


plan_backfill = _load_script().plan_backfill

_NOON_NOV_14 = datetime(2026, 11, 14, 12, tzinfo=UTC)


def test_the_earliest_evidence_on_the_jobs_own_date_wins() -> None:
    capture = {1: datetime(2026, 11, 14, 18, 5, tzinfo=UTC)}
    email = {1: datetime(2026, 11, 14, 13, 9, tzinfo=UTC)}

    assert plan_backfill({1: _NOON_NOV_14}, capture, email) == {1: datetime(2026, 11, 14, 13, 9, tzinfo=UTC)}


def test_evidence_on_another_date_is_ignored() -> None:
    """A re-capture days later, or a date someone chose by hand, must not move the date."""
    later_recapture = {1: datetime(2026, 12, 8, 21, 0, tzinfo=UTC)}

    assert plan_backfill({1: _NOON_NOV_14}, later_recapture) == {}


def test_a_job_with_no_evidence_is_left_alone() -> None:
    assert plan_backfill({1: _NOON_NOV_14}, {}, {2: _NOON_NOV_14}) == {}
