# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5 | 2026-08-13
"""Duplicate/tracking match detection against known jobs already in the DB.

Named duplicate_matching.py (not matching.py) to avoid confusion with the
unrelated backend/scoring/company_matching.py (LinkedIn-contact company-name
normalization)."""

from __future__ import annotations

import json
from collections.abc import Collection, Sequence

from backend.rows.jobs import DuplicateCandidate, JobRow
from backend.scoring.duplicate_checker import DuplicateChecker, DuplicateTarget
from backend.scoring.posting_identity import is_same_posting
from backend.scoring.skip_reasons import is_req_closed_job_row

# Thresholds for treating a duplicate match as near-certain enough to auto-skip
# instead of routing to the triage queue for manual review. Stricter than
# DuplicateChecker's own bars (company rules, title 70), which only flag a "possible duplicate".
AUTO_REJECT_DUPLICATE_TITLE_THRESHOLD: int = 95
AUTO_REJECT_DUPLICATE_COMPANY_THRESHOLD: int = 95

# ai: claude-opus-5-5 | 2026-11-13
# The skip_feedback an auto-skip writes. It's the only thing that tells a job
# the app skipped as a near-certain duplicate from one the user skipped with
# reason "duplicate" -- a later re-check may undo the former, never the latter.
_AUTO_DUPLICATE_SKIP_FEEDBACK_PREFIX = "Auto-rejected: near-certain duplicate"


# ai: claude-opus-5-5 | 2026-11-13
def auto_duplicate_skip_feedback(duplicate_of_id: int | None, duplicate_hint: str | None) -> str:
    return f"{_AUTO_DUPLICATE_SKIP_FEEDBACK_PREFIX} of job #{duplicate_of_id} ({duplicate_hint})."


# ai: claude-opus-5-5 | 2026-11-13
# ai: claude-opus-5-5 | 2026-12-13 -- keyword fields: callers hold a JobRow or a migration's raw row
def is_auto_duplicate_skip(
    *, job_queue_status: str | None, skip_reason: str | None, skip_feedback: str | None
) -> bool:
    """True when the app, not the user, skipped this job as a duplicate."""
    return (
        job_queue_status == "skipped"
        and skip_reason == "duplicate"
        and (skip_feedback or "").startswith(_AUTO_DUPLICATE_SKIP_FEEDBACK_PREFIX)
    )


# ai: claude-opus-5-5 | 2026-12-13
def candidate_from_job_row(job: JobRow) -> DuplicateCandidate:
    """A full row as a duplicate-check candidate, closed when the row itself is
    (a single row can't see its duplicate_of_id chain; get_duplicate_candidates can)."""
    return DuplicateCandidate.from_job_row(job, is_req_closed=is_req_closed_job_row(job))


# ai: claude-opus-5 | 2026-09-23
def dismissed_duplicate_ids(job: JobRow | DuplicateCandidate) -> set[int]:  # ai: claude-opus-5-5 | 2026-12-13
    """Job ids the user has explicitly dismissed as non-duplicates of *job*.

    Stored on the row as a JSON array by the dismiss-duplicate route. Returns an
    empty set for the unset/corrupt cases so callers can filter unconditionally.
    """
    try:
        raw = json.loads(job.dismissed_duplicate_ids or "[]")  # ai: claude-opus-5-5 | 2026-12-13
    except (TypeError, ValueError):
        return set()
    if not isinstance(raw, list):
        return set()
    ids: set[int] = set()
    for item in raw:
        try:
            ids.add(int(item))
        except (TypeError, ValueError):
            continue
    return ids


# ai: claude-sonnet-4-6 | 2026-06-10
def db_match_for_job(
    *,
    job_title: str,
    company: str,
    job_url: str,
    known_jobs: Sequence[DuplicateTarget],  # ai: claude-opus-5-5 | 2026-12-13
    dedup_checker: DuplicateChecker,
    exclude_id: int | None = None,
    dismissed_ids: Collection[int] | None = None,
) -> tuple[str | None, str | None, str | None, int | None, dict[str, float] | None]:  # ai: claude-opus-5-5 | 2026-12-12 -- rapidfuzz scores are floats
    """Check known_jobs for an exact URL match or fuzzy title/company duplicate.

    Returns (tracked_status, source_key, duplicate_hint, matched_job_id, match_scores),
    all None when no match. matched_job_id is the DB id of the job that this is a
    duplicate of, when available. match_scores holds the rapidfuzz "title_score" and
    "company_score" for db_fuzzy matches (None for db_url matches and non-matches).

    dismissed_ids are jobs the user has already said this one is *not* a duplicate
    of (see dismissed_duplicate_ids); they are dropped from both candidate lists so
    no later re-score can resurrect a match the user has settled.

    An exact URL/job-id match (see posting_identity.is_same_posting) is otherwise flagged regardless of the matched job's
    status — it is literally the same posting, and jobs.url carries a per-user unique
    index (jobs_url_unique_idx), so failing to recognise it would turn a re-import
    into a DuplicateJobUrlError rather than a clean "already tracked" result. Fuzzy
    matches are different: see the req-closed exclusion below.
    """
    skip_ids: set[int] = {int(i) for i in (dismissed_ids or ())}
    if exclude_id is not None:
        skip_ids.add(int(exclude_id))
    candidates = [row for row in known_jobs if row.id not in skip_ids]  # ai: claude-opus-5-5 | 2026-12-13

    current_job_url = job_url.strip()

    # ai: claude-opus-5-5 | 2026-10-29 -- is_same_posting covers the exact URL and
    # every site job ID posting_identity knows (Ashby, LinkedIn, Phenom req IDs).
    exact_match = next(
        (row for row in candidates if is_same_posting(row.url or "", current_job_url)),  # ai: claude-opus-5-5 | 2026-12-13
        None,
    )
    if exact_match is not None:
        # ai: claude-opus-5-5 | 2026-12-13
        tracked_status = exact_match.job_queue_status.strip() or "Tracked"
        duplicate_hint = (
            f"Already tracked as \"{exact_match.job_title or job_title}\" "
            f"at {exact_match.company or company} with status \"{tracked_status}\"."
        )
        return tracked_status, "db_url", duplicate_hint, exact_match.id, None

    if not company.strip() or not job_title.strip() or not candidates:  # ai: claude-opus-5-5 | 2026-12-13
        return None, None, None, None, None

    # ai: claude-opus-5 | 2026-09-23
    # A closed req is a dead listing, so a *similar* new posting at the same
    # company is a fresh opening, not a duplicate of it — flagging it as one
    # buries a live job behind a triage card pointing at an expired req. (Seen
    # with "Sr. Full Stack Engineer" at Tapcart being matched to that company's
    # req-closed "Sr. React Native Engineer" on a 75% title score.) Only the
    # fuzzy path is filtered; an exact URL match is the same posting and must
    # still be recognised — see the docstring. DuplicateChecker.check skips
    # these rows too.
    fuzzy_candidates = [row for row in candidates if not row.is_req_closed]  # ai: claude-opus-5-5 | 2026-12-13
    dup = dedup_checker.check(
        job_title=job_title,
        company=company,
        job_url=current_job_url,
        sheet_jobs=fuzzy_candidates,
    )
    if dup is None:
        return None, None, None, None, None

    matched = dup["row"]  # ai: claude-opus-5-5 | 2026-10-29
    tracked_status = (matched.job_queue_status or "Tracked").strip()  # ai: claude-opus-5-5 | 2026-12-13
    duplicate_hint = (
        f"Possible duplicate of \"{dup['sheet_title']}\" "
        f"at {dup['sheet_company']} already tracked "
        f"(title match: {dup['title_score']}%, company match: {dup['company_score']}%)"
    )
    match_scores: dict[str, float] = {  # ai: claude-opus-5-5 | 2026-12-12
        "title_score": dup["title_score"],
        "company_score": dup["company_score"],
    }
    return (
        tracked_status,
        "db_fuzzy",
        duplicate_hint,
        matched.id,  # ai: claude-opus-5-5 | 2026-12-13
        match_scores,
    )


def is_near_certain_duplicate(
    tracking_source: str | None, match_scores: dict[str, float] | None  # ai: claude-opus-5-5 | 2026-12-12
) -> bool:
    """True when a duplicate match is confident enough to auto-skip without review.

    An exact URL/Ashby/LinkedIn job-id match (tracking_source == "db_url") is always
    near-certain. A fuzzy match (tracking_source == "db_fuzzy") is near-certain only
    when both the title and company similarity scores clear the auto-reject thresholds.
    """
    if tracking_source == "db_url":
        return True
    if tracking_source == "db_fuzzy" and match_scores:
        return (
            match_scores.get("title_score", 0) >= AUTO_REJECT_DUPLICATE_TITLE_THRESHOLD
            and match_scores.get("company_score", 0)
            >= AUTO_REJECT_DUPLICATE_COMPANY_THRESHOLD
        )
    return False
