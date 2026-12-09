# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-opus-5-5 | 2026-12-08
"""Give old jobs their real found_at time where evidence of it survives.

jobs.found_at replaced the date-only date_found on 2026-12-08; every older job was
converted to noon UTC of its date with found_at_has_time FALSE (backend/db/schema.py's
_migrate_jobs_found_at). Two records still hold the real moment some of them were found:

* tmp/import_captures/*.json -- every browser-extension import's payload, stamped
  captured_at, matched to a job by URL;
* scanned_emails.scanned_at, for the rows that kept a full timestamp, matched to a job
  by its dedup_key (an email-sourced job's key starts with the Gmail message id).

A job's found_at is replaced only when it is still date-only and the evidence falls on
that same UTC date -- so a date someone chose (an Applications-sheet row, a recruiter
lead) is never overwritten, and evidence from a later re-capture of the same posting
is ignored. The earliest matching evidence wins.

Usage:
    python scripts/backfill_found_at_times.py           # dry run: counts and a sample, writes nothing
    python scripts/backfill_found_at_times.py --apply
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from backend.db.job_columns import JobColumns  # noqa: E402
from backend.logging_setup import configure_logging  # noqa: E402
from backend.utils.utils import get_repos  # noqa: E402

configure_logging()
logger = logging.getLogger(__name__)

_USER_ID = 1  # sole account in this single-tenant deployment
_CAPTURE_DIR = REPO_ROOT / "tmp" / "import_captures"


def _parse_timestamp(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError:
        return None
    return parsed if parsed.tzinfo else None


def capture_times(job_id_by_url: dict[str, int]) -> dict[int, datetime]:
    """Earliest extension-capture time per job id, from the saved import payloads."""
    earliest: dict[int, datetime] = {}
    for path in sorted(_CAPTURE_DIR.glob("*.json")):
        try:
            outer = json.loads(path.read_text(encoding="utf-8"))
            captured_at = _parse_timestamp(str(outer["captured_at"]))
            content = json.loads(outer["content"])
        except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
            logger.debug("skipping %s: %s", path.name, exc)
            continue
        jobs = content.get("jobs") if isinstance(content, dict) else None
        if captured_at is None or not isinstance(jobs, list):
            continue
        for captured in jobs:
            job_id = job_id_by_url.get(str((captured or {}).get("url") or ""))
            if job_id is not None and (job_id not in earliest or captured_at < earliest[job_id]):
                earliest[job_id] = captured_at
    return earliest


def email_scan_times(cur: Any, user_id: int) -> dict[int, datetime]:
    """Scan time per email-sourced job, where scanned_emails kept a full timestamp."""
    cur.execute(
        "SELECT j.id, s.scanned_at FROM jobs j"
        " JOIN scanned_emails s ON s.user_id = j.user_id"
        "  AND s.email_id = split_part(j.dedup_key, ':', 1)"
        " WHERE j.user_id = %s AND NOT j.found_at_has_time AND length(s.scanned_at) > 10",
        (user_id,),
    )
    times: dict[int, datetime] = {}
    for row in cur.fetchall():
        parsed = _parse_timestamp(str(row["scanned_at"]))
        if parsed is not None:
            times[int(row["id"])] = parsed
    return times


def plan_backfill(
    date_only: dict[int, datetime], *evidence: dict[int, datetime]
) -> dict[int, datetime]:
    """New found_at per job: the earliest evidence on the job's own UTC date."""
    plan: dict[int, datetime] = {}
    for job_id, current in date_only.items():
        found_on = current.astimezone(UTC).date()
        candidates = [
            source[job_id]
            for source in evidence
            if job_id in source and source[job_id].astimezone(UTC).date() == found_on
        ]
        if candidates:
            plan[job_id] = min(candidates)
    return plan


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="write the new found_at values")
    args = parser.parse_args()

    with get_repos(_USER_ID) as repos:
        cur = repos["conn"].cursor()
        cur.execute(
            "SELECT id, url, found_at FROM jobs WHERE user_id = %s AND NOT found_at_has_time",
            (_USER_ID,),
        )
        rows = cur.fetchall()
        date_only = {int(r["id"]): r["found_at"] for r in rows}
        job_id_by_url = {str(r["url"]): int(r["id"]) for r in rows if r["url"]}
        from_emails = email_scan_times(cur, _USER_ID)
        repos["conn"].rollback()

    from_captures = capture_times(job_id_by_url)
    plan = plan_backfill(date_only, from_captures, from_emails)
    logger.info(
        "date-only jobs: %d; capture evidence: %d; email-scan evidence: %d; to update: %d",
        len(date_only),
        len(from_captures),
        len(from_emails),
        len(plan),
    )
    for job_id, found_at in list(plan.items())[:10]:
        logger.info("  job %d: %s -> %s", job_id, date_only[job_id].isoformat(), found_at.isoformat())
    if not args.apply:
        logger.info("dry run -- pass --apply to write")
        return 0

    with get_repos(_USER_ID) as repos:
        for job_id, found_at in plan.items():
            repos["jobs"].update(
                _USER_ID,
                job_id,
                {JobColumns.FOUND_AT: found_at.isoformat(), JobColumns.FOUND_AT_HAS_TIME: True},
            )
        repos["conn"].commit()
    logger.info("updated %d jobs", len(plan))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
