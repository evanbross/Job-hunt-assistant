# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

"""What a Job Queue card shows about its company: how many jobs are on
record there (the Company History button), the effective statuses of the
applications tracked there (the "N tracked" badge), and the contacts who
work there (the connections badge).

The page used to fetch all three for the whole account (/applications,
/jobs/company-counts, /contacts/company-map -- ~760KB on a real account) and
look each card up client-side; attaching them to the page of jobs instead
keeps the transfer to what's on screen."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from backend.contacts.contacts_service import build_company_map
from backend.db import Repositories
from backend.rows.jobs import QueueJobRow
from backend.scoring.company_matching import normalize_company_name
from backend.utils.stage_status_normalization import effective_application_status


# ai: claude-sonnet-5-5 | 2026-12-13
@dataclass(frozen=True)
class CompanySummary:
    """What one card shows about its company; to_json() is the three keys the
    Job Queue response adds to the card's job."""

    job_count: int
    application_statuses: dict[str, int]
    contacts: list[dict[str, Any]]

    def to_json(self) -> dict[str, Any]:
        return {
            "company_job_count": self.job_count,
            "company_application_statuses": self.application_statuses,
            "company_contacts": self.contacts,
        }


# ai: claude-sonnet-5-5 | 2026-12-13 -- returns the summaries instead of mutating the
# jobs, which are typed rows now
def company_summaries(
    repos: Repositories, user_id: int, jobs: Sequence[QueueJobRow]
) -> dict[int, CompanySummary]:
    """Each job's CompanySummary, keyed by job id, in four queries for the whole page.

    History and applications match on jobs.company_normalized (normalized and
    alias-resolved, as get_by_company does); contacts match on the plain
    normalize_company_name() of the job's company, the key
    contacts.company_normalized is stored under (as HAS_CONTACT_SQL does)."""
    history_keys = sorted({job.company_normalized for job in jobs if job.company_normalized})
    contact_keys_by_id = {job.id: normalize_company_name(job.company) for job in jobs}
    contact_keys = sorted({key for key in contact_keys_by_id.values() if key})

    job_counts = repos["jobs"].count_by_company(user_id, history_keys)
    sheet_entries = repos["jobs"].get_sheet_entries_for_companies(user_id, history_keys)
    stages_by_job_id = repos["stages"].get_by_job_ids(user_id, [entry.id for entry in sheet_entries])
    contacts_by_key = build_company_map(repos["contacts"].get_by_company_keys(user_id, contact_keys))

    statuses_by_key: dict[str, Counter[str]] = {}
    for entry in sheet_entries:
        status = effective_application_status(entry.job_queue_status, stages_by_job_id[entry.id])
        statuses_by_key.setdefault(entry.company_normalized, Counter())[status] += 1

    return {
        job.id: CompanySummary(
            job_count=job_counts.get(job.company_normalized, 0),
            application_statuses=dict(statuses_by_key.get(job.company_normalized, {})),
            contacts=contacts_by_key.get(contact_keys_by_id[job.id], []),
        )
        for job in jobs
    }
