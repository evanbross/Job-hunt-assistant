# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5 | 2026-08-13
"""JD text selection, enrichment, and re-scoring."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from http.client import HTTPException
from typing import Any
from urllib.parse import urlparse

from backend.ai_provider import AIProviderError
from backend.db import (
    CaptureQueueOrigin,
    IJobRepository,
    Repositories,
)
from backend.db.job_columns import JobColumns
from backend.rows.jobs import JobRow
from backend.scanning.career_site_scanner import (
    CareerSiteJob,
    CareerSiteScanner,
    PostingClosedError,
    is_linkedin_job_url,
)
from backend.scanning.import_repair import linkedin_identity_updates
from backend.scoring.fit_scorer import FitScorer, ScoringInputs
from backend.scoring.jd_limits import RAW_JD_SNIPPET_MAX_CHARS
from backend.scoring.job_validator import (
    SCORING_FAILED_WARNING,
    TRACKING_LINK_JD_WARNING,
    has_import_warning,
    remove_import_warning,
)
from backend.scoring.workplace_type import ensure_workplace_type_preserved
from backend.utils.utils import (
    ACTIVE_JOB_STATUSES,
    USER_COMMITTED_JOB_STATUSES,
    get_repos,
)

logger = logging.getLogger(__name__)

_ENRICH_MIN_CHARS = 300
_ENRICH_ADVANTAGE_CHARS = 300


# ai: claude-sonnet-5 | 2026-08-12
def job_description_text(job: JobRow) -> str:  # ai: claude-opus-5-5 | 2026-12-13
    """Return the best available JD text for *job*.

    job_description holds the enriched/full text when a re-scan has found one;
    raw_jd_snippet holds whatever was captured on initial ingest. Prefer
    job_description when present, else fall back to the snippet.
    """
    return str(
        job.job_description or job.raw_jd_snippet or ""
    ).strip()


# ai: claude-sonnet-5 | 2026-08-12
def scoring_text_for_job(job: JobRow) -> str:  # ai: claude-opus-5-5 | 2026-12-13
    """Return the text to feed the fit scorer for *job*.

    Prefers the enriched job_description when present (it's the fullest
    text available). Otherwise falls back to the captured snippet joined
    with the capture label (a real email subject line for email-sourced
    jobs, a synthetic description otherwise), since that label alone
    carries useful title/context signal the scorer shouldn't lose.
    """
    if job.job_description:
        return job.job_description
    return "\n".join(part for part in [job.capture_label, job.raw_jd_snippet] if part)


def is_richer_description(incoming_text: str, existing_job: JobRow) -> bool:  # ai: claude-opus-5-5 | 2026-12-13
    """Return True if incoming_text is substantially richer than the stored description."""
    if len(incoming_text) < _ENRICH_MIN_CHARS:
        return False
    existing = job_description_text(existing_job)
    return len(incoming_text) > len(existing) + _ENRICH_ADVANTAGE_CHARS


# ai: claude-opus-5-5 | 2026-10-13
def unenriched_skip_reason(
    incoming_len: int, existing_job: JobRow  # ai: claude-opus-5-5 | 2026-12-13
) -> tuple[str, bool]:
    """Explain why a re-captured existing job's description wasn't updated.

    Returns (reason, description_gap). description_gap is True only when the
    stored JD is itself below the usable minimum, i.e. the job still lacks a
    real description and nothing this import found could fill it. A short
    capture alone isn't a gap: rescanning a search/list page yields only
    ~200-char cards for jobs whose full JD is already stored — the
    2026-10-13 LinkedIn listener rescan logged 22 such false alarms.
    """
    existing_len = len(job_description_text(existing_job))
    if existing_len >= _ENRICH_MIN_CHARS:
        return (
            f"Job already in database with a full description ({existing_len} "
            f"chars); captured content ({incoming_len} chars) was not richer.",
            False,
        )
    if incoming_len < _ENRICH_MIN_CHARS:
        return (
            f"Captured content too short to update description ({incoming_len} "
            f"chars captured; {_ENRICH_MIN_CHARS} required). The page may not "
            f"have fully rendered, or the link may have expired.",
            True,
        )
    return (
        f"Captured content ({incoming_len} chars) was not significantly richer "
        f"than the stored description ({existing_len} chars); need "
        f"{existing_len + _ENRICH_ADVANTAGE_CHARS + 1} chars to trigger an update.",
        True,
    )


# ai: claude-opus-5-5 | 2026-11-19
@dataclass(frozen=True)
class DescriptionRescore:
    """A richer description for a job and its fresh fit score, ready to write.

    Split from the old enrich_job_description(), which ran the AI score between
    two writes on its caller's connection -- so each of its callers (import
    task, career-site scan) held a pooled connection across the call.
    """

    job_id: int
    fields: dict[str, Any]
    new_status: str | None

    def apply(self, user_id: int, jobs_repo: IJobRepository) -> None:
        """Write it through *jobs_repo*; the caller commits. The status change is
        conditional, so an Apply/Skip landing during the score call survives."""
        jobs_repo.update(user_id, self.job_id, self.fields)
        if self.new_status is not None:
            jobs_repo.update_if_status_not_in(
                user_id, self.job_id, {"job_queue_status": self.new_status}, _RESCORE_KEEPS_STATUS
            )


# ai: claude-opus-5-5 | 2026-11-19 -- replaces enrich_job_description(); no DB access
def rescore_description(
    user_id: int, job: JobRow, description: str, inputs: ScoringInputs  # ai: claude-opus-5-5 | 2026-12-13
) -> DescriptionRescore:
    """Score *description* for *job* (an AI call; hold no connection across it).

    A scoring failure still yields the description fields, as before, so the
    richer text is kept even when the score couldn't be refreshed.
    """
    job_id = job.id
    # ai: claude-opus-5-5 | 2026-11-13 -- description/warning fields now shared
    # with refresh_job_description_from_url via description_fields.
    update_fields = description_fields(job, description)
    try:
        result = FitScorer(user_id).score(
            job_title=str(job.job_title or ""),
            company=str(job.company or ""),
            email_body=description,
            resume_text=inputs.resume_text,
            penalty_rules=inputs.penalty_rules,
            fit_feedback=inputs.fit_feedback,
        )
    except (AIProviderError, ValueError) as exc:
        logger.warning("Re-scoring failed for enriched job %d: %s", job_id, exc)
        return DescriptionRescore(job_id=job_id, fields=update_fields, new_status=None)
    score = int(result["score"])
    return DescriptionRescore(
        job_id=job_id,
        fields={
            **update_fields,
            "fit_score": score,
            "fit_reasoning": result["reasoning"],
            "salary_min": result["salary_min"],
            "salary_max": result["salary_max"],
            JobColumns.INDUSTRY_SUMMARY: result["industry_summary"],
            # ai: claude-sonnet-5 | 2026-09-21 — update_fields may already hold the
            # tracking-link-cleaned value; job's copy is stale in that case.
            "import_warnings": remove_import_warning(
                update_fields[JobColumns.IMPORT_WARNINGS], SCORING_FAILED_WARNING
            ),
        },
        # ai: claude-opus-5-5 | 2026-11-13 -- was its own {"skipped", "applied"}
        # copy, which let enrichment pull a possible_duplicate out of review.
        new_status=status_after_rescore(str(job.job_queue_status or ""), score),
    )


# ai: claude-opus-5-5 | 2026-11-13
# Statuses a re-score must leave alone: the user's own Apply/Skip decisions,
# and a pending duplicate review (a better JD doesn't settle whether the job
# is a duplicate).
_RESCORE_KEEPS_STATUS: frozenset[str] = USER_COMMITTED_JOB_STATUSES | {"possible_duplicate"}


# ai: claude-opus-5-5 | 2026-11-13
def status_after_rescore(current_status: str, score: int) -> str | None:
    """The queue/triage status a fresh fit score puts a job in, or None when
    the job's current status must be kept."""
    if current_status in _RESCORE_KEEPS_STATUS:
        return None
    return "pending_review" if score >= 70 else "triage"


# ai: claude-opus-5-5 | 2026-11-13
def description_fields(job: JobRow, description: str) -> dict[str, Any]:  # ai: claude-opus-5-5 | 2026-12-13
    """Columns to write when *description* becomes the job's JD. A real
    description resolves the tracking-link warning; other warnings stay."""
    return {
        JobColumns.JOB_DESCRIPTION: description,
        JobColumns.RAW_JD_SNIPPET: description[:RAW_JD_SNIPPET_MAX_CHARS],
        JobColumns.IMPORT_WARNINGS: remove_import_warning(
            job.import_warnings, TRACKING_LINK_JD_WARNING
        ),
    }


# ai: claude-opus-5-5 | 2026-11-17 -- shared by the import repair, the
# broken-import rescan and the per-email rescan; only the first used to queue.
def queue_tracking_link_jd_capture(
    repos: Repositories,
    user_id: int,
    job: JobRow,  # ai: claude-opus-5-5 | 2026-12-13
    *,
    origin: CaptureQueueOrigin,
    origin_detail: str,
) -> bool:
    """Queue *job*'s URL for the browser extension when its JD is only a tracking link.

    The posting renders its JD with JavaScript or behind a sign-in, so a plain
    fetch can't get it; the capture pipeline matches the capture back to the job
    by URL and patches job_description in place. Writes through *repos*; the
    caller commits. Returns whether a capture was queued: False when the job has
    no tracking-link warning, no http(s) URL to capture, or is skipped (nobody
    reads a skipped job's JD, and each capture opens a browser tab).
    """
    if str(job.job_queue_status or "") == "skipped":
        return False
    if not has_import_warning(job.import_warnings, TRACKING_LINK_JD_WARNING):
        return False
    capture_url = str(job.url or "").strip()
    if not capture_url.lower().startswith(("http://", "https://")):
        return False
    site_name = str(job.source or "").strip() or urlparse(capture_url).netloc
    repos["browser_capture_queue"].enqueue(
        user_id, capture_url, site_name, origin=origin, origin_detail=origin_detail
    )
    return True


# ai: claude-opus-5-5 | 2026-11-13
# Below this the fetch hit a login wall, an error page, or a client-rendered
# shell; the caller decides the fallback (the route queues a browser capture).
# ai: claude-sonnet-5 | 2026-11-25 -- made public: the email scan/rescan routes
# use it too now, to decide whether an existing job's JD is worth re-fetching.
MIN_REFRESHED_TEXT_CHARS = 150


class JobNotFoundError(LookupError):
    """No job with that id for this user."""


class JobHasNoUrlError(ValueError):
    """The job has no stored URL to re-fetch from."""


# ai: claude-sonnet-5-5 | 2026-12-18
class JobPostingClosedError(ValueError):
    """The job's own URL now shows a closed posting (filled, or off its board)."""

    def __init__(self, job: JobRow, reason: str) -> None:
        super().__init__(reason)
        self.job = job


# ai: claude-sonnet-5 | 2026-11-25 -- extracted from refresh_job_description_from_url
# so the email scan/rescan routes (which only had the email digest body to score
# against) can get the same real-JD fetch this button already does, instead of
# a second copy of the fetch-and-threshold logic.
def fetch_job_from_url(source: str, url: str, existing_text: str = "") -> CareerSiteJob | None:
    """Fetch *url* via CareerSiteScanner. Returns None on fetch failure, or when the
    fetched text is too short to use (MIN_REFRESHED_TEXT_CHARS) -- a login wall, an
    error page, or a client-rendered shell the caller should fall back from rather
    than trust. Otherwise the fetched job, with its text already carrying any
    workplace-type badge preserved from *existing_text*.

    *existing_text* is whatever JD text is already stored for this job (email
    digest snippet, a prior capture); passing it preserves a workplace-type
    badge (Hybrid/Remote/On-site) that LinkedIn's fetched JD never carries.

    Raises PostingClosedError when the page says the posting is gone, so the caller
    can tell "closed" from "couldn't read it" (fetch_jd_from_url folds it back to "").
    """
    try:
        fetched = CareerSiteScanner().scan_single_job_url(source, url)
    except PostingClosedError:
        raise
    # URLError, timeouts and SSL errors are OSErrors; UnsafeUrlError is a ValueError.
    except (ValueError, OSError, HTTPException) as exc:
        logger.debug("fetch_job_from_url: fetch failed for %s: %s", url, exc)
        return None
    # ai: claude-sonnet-5 | 2026-08-21 (moved from routes/jobs.py)
    new_text = ensure_workplace_type_preserved(fetched["job_text"], existing_text)
    if len(new_text) < MIN_REFRESHED_TEXT_CHARS:
        return None
    return CareerSiteJob(**{**fetched, "job_text": new_text})


# ai: claude-sonnet-5-5 | 2026-12-17 -- the text-only view of fetch_job_from_url, kept
# for callers (the email rescan route) that have no use for the fetched title/company.
def fetch_jd_from_url(source: str, url: str, existing_text: str = "") -> str:
    """fetch_job_from_url's JD text, or "" when nothing usable was fetched."""
    try:
        fetched = fetch_job_from_url(source, url, existing_text)
    except PostingClosedError:
        return ""
    return fetched["job_text"] if fetched else ""


# ai: claude-opus-5-5 | 2026-11-13 -- extracted from routes/jobs.py's
# refresh_job_from_url route so scripts can reuse it. The route only wrote
# raw_jd_snippet, so a stale job_description (which every reader prefers) kept
# winning over the fresh fetch; this writes both via description_fields.
def refresh_job_description_from_url(user_id: int, job_id: int) -> JobRow | None:  # ai: claude-opus-5-5 | 2026-12-13
    """Re-fetch a job's JD from its stored URL, re-score it, and save both.

    Returns the updated job, or None when the fetch yielded too little text to
    use (nothing is written then). Raises JobNotFoundError / JobHasNoUrlError /
    JobPostingClosedError (the page says the posting is gone; nothing is written);
    a scoring failure propagates unchanged. No DB connection is held across the
    fetch or the AI call. The status write is conditional, so an Apply/Skip
    that lands mid-refresh is never overwritten.
    """
    with get_repos(user_id) as repos:
        job = repos["jobs"].get_by_id(user_id, job_id)
        if not job:
            raise JobNotFoundError(f"Job {job_id} not found")
        url = str(job.url or "").strip()
        if not url:
            raise JobHasNoUrlError(f"Job {job_id} has no URL")
        inputs = ScoringInputs.load(repos, user_id)  # ai: claude-opus-5-5 | 2026-11-19

    t0 = time.monotonic()
    # ai: claude-sonnet-5-5 | 2026-12-18
    try:
        fetched = fetch_job_from_url(str(job.source or ""), url, job_description_text(job))
    except PostingClosedError as exc:
        raise JobPostingClosedError(job, str(exc)) from exc
    new_text = fetched["job_text"] if fetched else ""
    logger.info(
        "refresh_job_description_from_url: job %d fetched %d chars in %.1fs",
        job_id,
        len(new_text),
        time.monotonic() - t0,
    )
    if fetched is None:
        return None

    # ai: claude-sonnet-5-5 | 2026-12-17
    # LinkedIn's guest listing is a structured source, so a Re-fetch lets it correct a
    # wrong company and title (job 10168 stored a whole search card as the title). Worked
    # out before scoring so the score sees the corrected title, not the garbled one.
    # Other sites' fetched title/company come from page chrome of varying quality, so
    # they are still left alone.
    identity_updates = (
        linkedin_identity_updates(job, fetched, correct_any_title=True)
        if is_linkedin_job_url(url)
        else {}
    )

    score_result = FitScorer(user_id).score(
        job_title=str(identity_updates.get("job_title") or job.job_title or ""),
        company=str(identity_updates.get("company") or job.company or ""),
        email_body=new_text,
        resume_text=inputs.resume_text,
        penalty_rules=inputs.penalty_rules,
        fit_feedback=inputs.fit_feedback,
    )
    fit_score = int(score_result["score"])

    new_fields = description_fields(job, new_text)
    with get_repos(user_id) as repos:
        # ai: claude-sonnet-4-6 | 2026-06-26 (moved from routes/jobs.py)
        # Certainty describes ingestion-time parsing and is stale once the JD
        # has been fetched directly; keeping it showed "Certainty score: 45% /
        # company name missing" on a fully refreshed job.
        repos["jobs"].update(
            user_id,
            job_id,
            {
                **new_fields,
                **identity_updates,  # ai: claude-sonnet-5-5 | 2026-12-17
                "fit_score": fit_score,
                "fit_reasoning": score_result["reasoning"],
                "salary_min": score_result["salary_min"],
                "salary_max": score_result["salary_max"],
                JobColumns.INDUSTRY_SUMMARY: score_result["industry_summary"],
                JobColumns.IMPORT_WARNINGS: remove_import_warning(
                    new_fields[JobColumns.IMPORT_WARNINGS], SCORING_FAILED_WARNING
                ),
                JobColumns.CERTAINTY_LEVEL: None,
                JobColumns.CERTAINTY_SCORE: None,
                JobColumns.CERTAINTY_REASON: None,
            },
        )
        new_status = status_after_rescore(str(job.job_queue_status or ""), fit_score)
        if new_status is not None:
            repos["jobs"].update_if_status_not_in(
                user_id, job_id, {"job_queue_status": new_status}, _RESCORE_KEEPS_STATUS
            )
        updated_job = repos["jobs"].get_by_id(user_id, job_id)
        repos["conn"].commit()
    return updated_job


# ai: claude-opus-5-5 | 2026-10-28 -- opens its own short-lived connections
# instead of borrowing the caller's: every score() is an AI call, and holding
# one pooled connection across all of them could exhaust the pool.
def rescore_active_queue_jobs(user_id: int) -> dict[str, int]:
    """Re-score active queue jobs after candidate profile changes. The caller
    must commit the profile change first -- the scorer reads the profile
    through its own connection."""
    with get_repos(user_id) as repos:
        queue_jobs = repos["jobs"].get_by_statuses(user_id, list(ACTIVE_JOB_STATUSES))
        inputs = ScoringInputs.load(repos, user_id)  # ai: claude-opus-5-5 | 2026-11-19
    scorer = FitScorer(user_id)

    rescored = 0
    failed = 0

    for job in queue_jobs:
        try:
            # ai: claude-sonnet-5 | 2026-08-12 — was raw_jd_snippet-only, silently
            # ignoring any enriched job_description; now matches re_evaluate_job_fit.
            scoring_text = scoring_text_for_job(job)
            result = scorer.score(
                job_title=job.job_title or "",  # ai: claude-opus-5-5 | 2026-12-13
                company=job.company or "",
                email_body=scoring_text,
                resume_text=inputs.resume_text,
                penalty_rules=inputs.penalty_rules,
                fit_feedback=inputs.fit_feedback,
            )
            # ai: claude-opus-5-5 | 2026-10-28 -- a failed write is discarded when
            # get_repos closes the uncommitted connection, so no explicit rollback.
            with get_repos(user_id) as repos:
                repos["jobs"].update(
                    user_id,
                    job.id,
                    {
                        "fit_score": result["score"],
                        "fit_reasoning": result["reasoning"],
                        "salary_min": result["salary_min"],
                        "salary_max": result["salary_max"],
                        JobColumns.INDUSTRY_SUMMARY: result["industry_summary"],
                        # ai: claude-sonnet-5 | 2026-09-21
                        "import_warnings": remove_import_warning(
                            job.import_warnings, SCORING_FAILED_WARNING
                        ),
                    },
                )
                repos["conn"].commit()
            rescored += 1
        except Exception as exc:
            logger.warning(
                "Queue re-score failed for job %s: %s",
                job.id,
                exc,
                exc_info=True,
            )
            failed += 1

    return {"rescored": rescored, "failed": failed}
