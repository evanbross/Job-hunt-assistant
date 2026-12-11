# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5 | 2026-08-13
"""ATS/platform identification from a job or career-site URL."""

from __future__ import annotations

from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

# ai: claude-sonnet-5 | 2026-10-15
# LinkedIn's /jobs/search-results/ page honors `start` for pagination (start=0
# is page 1, start=25 is page 2, ...) -- this is the page size that paging
# advances by.
LINKEDIN_SEARCH_PAGE_SIZE = 25


def linkedin_search_url_with_offset(url: str, offset: int) -> str:
    """Return `url` with its `start` query param set to `offset`.

    Only meaningful for a linkedin.com search-results URL; callers should
    check platform_for_site_url(url) == "linkedin" first. Used so a scheduled
    automatic_browser LinkedIn career-site scan pages through a search's full
    result set across successive runs instead of re-capturing the same first
    page every time (see next_scan_offset handling in routes/career_sites.py
    and backend/tasks.py's advance_linkedin_scan_offset).
    """
    parsed = urlparse(url)
    params = [
        (key, value)
        for key, value in parse_qsl(parsed.query, keep_blank_values=True)
        if key != "start"
    ]
    if offset:
        params.append(("start", str(offset)))
    return urlunparse(parsed._replace(query=urlencode(params)))


# ai: claude-opus-5-5 | 2026-12-10
def linkedin_search_offset(url: str) -> int:
    """The page offset a LinkedIn search-results URL asks for: its `start` query
    param, or 0 when it has none (the first page). The inverse of
    linkedin_search_url_with_offset, so a capture can say which page it was."""
    for key, value in parse_qsl(urlparse(url).query, keep_blank_values=True):
        if key == "start":
            try:
                return max(int(value), 0)
            except ValueError:
                return 0
    return 0


def platform_for_site_url(site_url: str) -> str:
    host = site_url.lower()
    if "greenhouse.io" in host:
        return "greenhouse"
    if "lever.co" in host:
        return "lever"
    if "ashbyhq.com" in host:
        return "ashby"
    if "wellfound.com" in host:
        return "wellfound"
    if "linkedin.com" in host:
        return "linkedin"
    if "myworkdayjobs.com" in host:
        return "workday"
    if "discord.com/careers" in host or "discord.com/jobs" in host:
        return "greenhouse"
    # ai: claude-sonnet-4-6 | 2026-06-25
    if "welcometothejungle.com" in host:
        return "welcometothejungle"
    return "generic"


def platform_label(platform: str) -> str:
    labels = {
        "greenhouse": "Greenhouse",
        "lever": "Lever",
        "workday": "Workday",
        "ashby": "Ashby",
        "wellfound": "Wellfound",
        "linkedin": "LinkedIn",
        "welcometothejungle": "Welcome to the Jungle",
    }
    return labels.get(platform.lower(), platform.title() or "Career Site")
