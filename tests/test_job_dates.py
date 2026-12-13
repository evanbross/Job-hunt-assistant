# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-opus-5-5 | 2026-12-08
"""backend/utils/job_dates.py: jobs.found_at <-> calendar-date conversions."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest

from backend.utils.job_dates import found_at_for_date, found_date


def test_a_chosen_date_is_stored_as_noon_utc_without_a_time() -> None:
    assert found_at_for_date("2026-10-01") == {
        "found_at": "2026-10-01T12:00:00+00:00",
        "found_at_has_time": False,
    }


def test_a_chosen_date_that_is_not_a_calendar_date_is_rejected() -> None:
    with pytest.raises(ValueError):
        found_at_for_date("10/01/2026")


def test_found_date_is_the_utc_calendar_date_of_an_iso_string_or_datetime() -> None:
    assert found_date("2026-12-09T01:20:10+00:00") == "2026-12-09"
    eastern_evening = datetime(2026, 12, 8, 20, 20, tzinfo=timezone(timedelta(hours=-5)))
    assert found_date(eastern_evening) == "2026-12-09"
    assert found_date(datetime(2026, 11, 14, 12, tzinfo=UTC)) == "2026-11-14"


def test_found_date_is_empty_without_a_found_at() -> None:  # ai: claude-opus-5-5 | 2026-12-13 -- takes the value now
    assert found_date("") == ""
    assert found_date(None) == ""
