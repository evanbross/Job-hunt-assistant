# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-opus-5-5 | 2026-12-13
"""The one JSON rule every row class's to_json() follows."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
from typing import Any


def row_to_json(row: Any) -> dict[str, Any]:
    """*row* (a backend/rows dataclass) as the API has always sent a row: every
    field, each datetime as an ISO-8601 string to the second -- what the dict
    rows' _row_to_dict produced. Flask's own dataclass encoding would send
    RFC 822 dates instead, so responses go through this."""
    data = asdict(row)
    for name, value in data.items():
        if isinstance(value, datetime):
            data[name] = value.isoformat(timespec="seconds")
    return data


# ai: claude-opus-5-5 | 2026-12-13
def iso_or_none(value: datetime | None) -> str | None:
    """A single timestamp field for a response body, in row_to_json's format."""
    return value.isoformat(timespec="seconds") if value is not None else None
