# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-18
"""Record that a job's posting is closed. Moved out of routes/applications.py so the
closed-req scan and the Re-fetch from URL route share one implementation."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from backend.email.classification import maybe_mark_source_email_read
from backend.rows.jobs import JobRow
from backend.scoring.skip_reasons import REQ_CLOSED_SKIP_REASON
from backend.utils.utils import get_repos


def record_closed_req(user_id: int, job: JobRow, platform_label: str, today: str) -> None:  # ai: claude-opus-5-5 | 2026-12-13
    """Record a detected closed req in whichever place the UI actually reads from.

    Jobs already on the Applications Sheet (on_sheet flag set) are
    tracked via application_stages, so add a 'req_closed' stage there — the
    Applications Sheet renders status from the latest stage.

    Jobs still sitting in the pre-triage Job Queue have no stage history yet;
    the Job Queue instead filters strictly on jobs.job_queue_status == 'pending_review'
    (see GET /jobs), which application_stages rows never touch. For these,
    skip the job the same way the manual triage skip button does, so it
    actually leaves the queue.
    """
    with get_repos(user_id) as repos:
        if job.on_sheet:  # ai: claude-opus-5-5 | 2026-12-13
            repos["stages"].insert(
                user_id,
                {
                    "job_id": job.id,
                    "status": REQ_CLOSED_SKIP_REASON,
                    "date": today,
                    "notes": f"Req closed on {platform_label} (auto-detected).",
                },
            )
        else:
            from_status = job.job_queue_status
            repos["jobs"].update(
                user_id,
                job.id,
                {"job_queue_status": "skipped", "skip_reason": REQ_CLOSED_SKIP_REASON},
            )
            maybe_mark_source_email_read(user_id, job, repos["jobs"])
            repos["job_status_history"].insert(
                user_id,
                {
                    "job_id": job.id,
                    "from_status": from_status,
                    "to_status": "skipped",
                    "changed_at": datetime.now(UTC).isoformat(timespec="seconds"),
                    "trigger": "req_closed_scan",
                    "extra_data": json.dumps(
                        {
                            "prev_skip_reason": job.skip_reason,
                            "prev_skip_feedback": job.skip_feedback,
                            "prev_skip_mismatch_reasons": job.skip_mismatch_reasons,
                        }
                    ),
                },
            )
        repos["conn"].commit()


# ai: claude-sonnet-5-5 | 2026-12-18
def record_closed_req_if_active(user_id: int, job: JobRow, platform_label: str) -> bool:
    """record_closed_req for a job found closed outside the scan (Re-fetch from URL),
    unless it is already resolved. Returns whether anything was recorded.

    Mirrors the scan's candidate rules (routes/applications.py's _closed_req_candidates):
    a sheet-tracked job whose latest stage is terminal (rejected, offer, already
    req_closed...) keeps that outcome, and a queue job already skipped keeps its own
    skip_reason instead of having it overwritten with req_closed."""
    with get_repos(user_id) as repos:
        stages = repos["stages"].get_by_job_id(user_id, job.id)
        terminal_keys = {s.key for s in repos["stage_statuses"].get_all() if s.is_terminal}
    if job.on_sheet:
        if stages and stages[-1].status in terminal_keys:
            return False
    elif job.job_queue_status == "skipped":
        return False
    record_closed_req(user_id, job, platform_label, datetime.now(UTC).date().isoformat())
    return True
