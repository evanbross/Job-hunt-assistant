# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-opus-5-5 | 2026-12-08
"""jobs.found_at conversions, for the code that needs a calendar date or stores one.

found_at is a TIMESTAMPTZ (backend/db/schema.py's _migrate_jobs_found_at). A row
whose date is all that's known -- one converted from the old date-only date_found,
or one given a chosen date (an Applications-sheet row, a recruiter lead) -- holds
noon UTC of that date with found_at_has_time FALSE: noon UTC is the same calendar
date everywhere from UTC-11 to UTC+11, so it reads as the right local date.

A leaf module: no project imports, so any layer can use it.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time
from typing import Any

_NOON = time(12, 0)


def found_at_for_date(day: str) -> dict[str, Any]:
    """The found_at fields for a job dated *day* (YYYY-MM-DD) with no time of day.
    Raises ValueError for anything that isn't a valid date."""
    noon = datetime.combine(date.fromisoformat(day.strip()), _NOON, tzinfo=UTC)
    return {"found_at": noon.isoformat(), "found_at_has_time": False}


# ai: claude-opus-5-5 | 2026-12-13 -- takes the value: callers hold a JobRow, a
# narrowed query's dict, or a migration's raw row
def found_date(value: datetime | str | None) -> str:
    """The UTC calendar date (YYYY-MM-DD) of a found_at value, or "" for none. It
    arrives as a datetime (JobRow, raw cursor rows) or a narrowed query's ISO string."""
    if not value:
        return ""
    found = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    return found.astimezone(UTC).date().isoformat()
