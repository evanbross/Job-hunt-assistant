# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

"""Groups imported contacts by normalized company name, so a page of Job
Queue cards gets its connections from one query instead of one per company
(see backend/job_queue_company_summary.py)."""

from __future__ import annotations

from typing import Any

from backend.rows.contacts import CompanyContact


# ai: claude-sonnet-5 | 2026-07-25
def build_company_map(contacts: list[CompanyContact]) -> dict[str, list[dict[str, Any]]]:  # ai: claude-sonnet-5-5 | 2026-12-14
    company_map: dict[str, list[dict[str, Any]]] = {}
    for contact in contacts:
        key = contact.company_normalized  # ai: claude-sonnet-5-5 | 2026-12-14
        if not key:
            continue
        company_map.setdefault(key, []).append(
            {
                "id": contact.id,  # ai: claude-sonnet-5-5 | 2026-12-14
                "full_name": contact.full_name,
                "position": contact.position,
                "profile_url": contact.profile_url,
                "connected_on": contact.connected_on,
            }
        )
    return company_map
