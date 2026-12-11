# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

"""Single source of truth for the `jobs` table's column names.

Deliberately a leaf module (no project imports) so it can be imported from
anywhere — the schema/migration layer, repositories, routes, and business
logic — without creating an import cycle.
"""

from __future__ import annotations


class JobColumns:
    """Column names for the `jobs` table, matching backend/db/schema.py."""

    ID = "id"
    # ai: claude-sonnet-5 | 2026-08-12 — renamed from email_id: holds a real
    # Gmail message ID only for email-sourced jobs; for every other source
    # (browser extension, manual paste, career-site scan, board search) it
    # holds a synthetic "source:date:token"-shaped dedup key instead.
    DEDUP_KEY = "dedup_key"
    COMPANY = "company"
    # ai: claude-sonnet-5 | 2026-10-01 — kept in sync by PostgresJobRepository's
    # insert()/update() whenever COMPANY is written (normalize_company_name()),
    # mirroring contacts.company_normalized's pattern. Lets get_by_company()/
    # get_company_counts() filter in SQL instead of fetching every job for the
    # user and comparing in Python, which no longer scales past a few thousand rows.
    COMPANY_NORMALIZED = "company_normalized"
    JOB_TITLE = "job_title"
    URL = "url"
    SOURCE = "source"
    # ai: claude-sonnet-5 | 2026-08-12 — renamed from raw_email_snippet: this
    # column holds the originally captured JD text regardless of ingestion
    # source (email, browser extension, manual paste, career-site scan), not
    # just email-sourced text.
    RAW_JD_SNIPPET = "raw_jd_snippet"
    FIT_SCORE = "fit_score"
    FIT_REASONING = "fit_reasoning"
    JOB_QUEUE_STATUS = "job_queue_status"
    CERTAINTY_LEVEL = "certainty_level"
    CERTAINTY_REASON = "certainty_reason"
    # ai: claude-sonnet-5 | 2026-11-28 — the posting's own date, not when we
    # found it (FOUND_AT). NULL where the source doesn't expose one.
    DATE_POSTED = "date_posted"
    # ai: claude-opus-5-5 | 2026-12-08 -- when the job was found (TIMESTAMPTZ,
    # stamped by the column default; replaced the date-only date_found). Where
    # only the date is known, noon UTC that day with FOUND_AT_HAS_TIME false --
    # see backend/utils/job_dates.py and schema.py's _migrate_jobs_found_at.
    FOUND_AT = "found_at"
    FOUND_AT_HAS_TIME = "found_at_has_time"
    ON_SHEET = "on_sheet"
    DUPLICATE_HINT = "duplicate_hint"
    DUPLICATE_OF_ID = "duplicate_of_id"
    SENDER_EMAIL = "sender_email"
    # ai: claude-sonnet-5 | 2026-08-12 — renamed from email_subject: for
    # non-email sources this holds a synthetic capture description (e.g.
    # "Browser Extension streamed job listing"), not a real email subject.
    CAPTURE_LABEL = "capture_label"
    CERTAINTY_SCORE = "certainty_score"
    SKIP_REASON = "skip_reason"
    SKIP_FEEDBACK = "skip_feedback"
    SKIP_MISMATCH_REASONS = "skip_mismatch_reasons"
    NOTES = "notes"
    # The enriched/full JD, when a re-scan has found one richer than
    # RAW_JD_SNIPPET. See backend/scoring/jd_enrichment.py's job_description_text().
    JOB_DESCRIPTION = "job_description"
    IMPORT_WARNINGS = "import_warnings"
    SNOOZED_UNTIL = "snoozed_until"
    DISMISSED_DUPLICATE_IDS = "dismissed_duplicate_ids"
    SALARY_MIN = "salary_min"
    SALARY_MAX = "salary_max"
    # ai: claude-sonnet-5 | 2026-11-26 -- a short "what the company actually
    # does" phrase extracted by the fit scorer, for the job card's one-liner.
    INDUSTRY_SUMMARY = "industry_summary"
    UNREACHABLE_SINCE = "unreachable_since"
    # ai: claude-sonnet-5 | 2026-10-14 — LinkedIn's own "You'd be a top
    # applicant"-style AI match assessment, captured verbatim from the search
    # card badge or the detail-pane "AI-powered job assessment" module. Only
    # ever populated for LinkedIn captures; NULL for every other source.
    LINKEDIN_AI_INSIGHT = "linkedin_ai_insight"
    # ai: claude-opus-5-5 | 2026-11-11 — recruiter lead tracking (see
    # backend/db/schema.py's matching migrate_schema() block).
    ORIGIN = "origin"
    NEXT_FOLLOW_UP = "next_follow_up"
    SUMMARY_HTML = "summary_html"
    # ai: claude-opus-5-5 | 2026-11-19 -- bumped by the jobs_detail_revision
    # trigger (backend/db/schema.py) whenever any lazy_detail_columns() value
    # changes, and never writable otherwise. The list views ship this instead of
    # the large TEXT columns, so a card that already lazy-loaded its reasoning or
    # description can tell that copy is stale after a re-score and refetch it.
    DETAIL_REVISION = "detail_revision"

    @classmethod
    def all(cls) -> frozenset[str]:
        """Every column name declared above, for allowlist/validation use."""
        return frozenset(
            value
            for name, value in vars(cls).items()
            if name.isupper() and isinstance(value, str)
        )

    # ai: claude-sonnet-5 | 2026-10-16 — the application-history list view
    # (routes/jobs.py's get_history_jobs) only ever displays these columns;
    # JOB_DESCRIPTION/RAW_JD_SNIPPET are large TEXT blobs that used to be
    # pulled (and shipped to the client) for every row on every page even
    # though the UI only shows them once a row is expanded, which is why that
    # endpoint was slow. Named here rather than inlined in the repository
    # query so the summary/full-row contract stays visible in one place.
    @classmethod
    def history_summary(cls) -> tuple[str, ...]:
        """Column names for the lightweight application-history list query."""
        return (
            cls.ID,
            cls.COMPANY,
            cls.JOB_TITLE,
            cls.URL,
            cls.SOURCE,
            cls.FIT_SCORE,
            cls.JOB_QUEUE_STATUS,
            cls.FOUND_AT,  # ai: claude-opus-5-5 | 2026-12-08 -- was DATE_FOUND
            cls.FOUND_AT_HAS_TIME,
        )

    # ai: claude-sonnet-5 | 2026-10-17 — the Job Queue and Triage list views
    # (routes/jobs.py's get_jobs, routes/fit.py's get_triage_jobs) each render
    # their full job_description/raw_jd_snippet/fit_reasoning/certainty_reason
    # text only behind a per-card "Job Description"/"Show reasoning" toggle
    # that defaults closed (JobCard.tsx, TriagePanel.tsx) -- but the queries
    # backing those lists were still SELECT *, eagerly shipping every one of
    # those TEXT blobs for every row. Measured on a real account: /jobs/triage
    # (triage + possible_duplicate, 2129 rows) was an 18.5MB response and a
    # 1.5-2s query. Unlike history_summary() above (a short explicit
    # allowlist), this is deliberately "every column except the ones proven
    # lazy-only" -- these list views show nearly every other column
    # unconditionally, so excluding is the safer direction: a column added to
    # JobColumns later defaults to included here, not silently dropped.
    _DISPLAY_LAZY_ONLY: frozenset[str] = frozenset(
        # ai: claude-opus-5-5 | 2026-11-11 — summary_html added: a lead's rich-text
        # summary is only ever shown in its lead drawer.
        {"job_description", "raw_jd_snippet", "fit_reasoning", "certainty_reason", "summary_html"}
    )

    # ai: claude-opus-5-5 | 2026-11-19
    @classmethod
    def lazy_detail_columns(cls) -> frozenset[str]:
        """The columns the list views leave out and cards fetch on demand; a change
        to any of them bumps DETAIL_REVISION."""
        return cls._DISPLAY_LAZY_ONLY

    @classmethod
    def display_summary(cls) -> tuple[str, ...]:
        """Column names for the Job Queue / Triage list queries -- every column
        except the large TEXT fields those views only show after an explicit,
        per-card expand click (see has_description in the repository methods
        that use this for the two columns that get one)."""
        return tuple(sorted(cls.all() - cls._DISPLAY_LAZY_ONLY))

    # ai: claude-sonnet-5 | 2026-10-17 — routes/applications.py's
    # get_application_sheet() builds each row's "cells" from exactly these
    # fields (plus id/duplicate_of_id/skip_reason) and nothing else -- it
    # never surfaces job_description/fit_reasoning/etc. at all, toggle or no
    # toggle. Its backing query (get_sheet_entries) was still SELECT *
    # though: on a real account (832 on_sheet rows) that meant pulling and
    # discarding several MB of TEXT columns the response was never going to
    # use, on every open of the Applications sheet, the Job Queue/Triage
    # "N tracked" badge, and (until 2026-10-16) the Company History dialog.
    # ai: claude-opus-5-5 | 2026-12-08
    # Duplicate detection reads every one of a user's jobs, once per batch and
    # again for every job an import saves. SELECT * made that ~60 MB and ~4 s
    # on a 7,800-job account, nearly all of it JD/reasoning text the checks
    # never read; these columns take ~0.2 s. A caller that needs a matched
    # row's full text loads it by id.
    @classmethod
    def duplicate_candidate(cls) -> tuple[str, ...]:
        """Columns the duplicate checks read from each candidate row
        (DuplicateChecker, is_same_posting, duplicate_matching)."""
        return (
            cls.ID,
            cls.COMPANY,
            cls.COMPANY_NORMALIZED,
            cls.JOB_TITLE,
            cls.URL,
            cls.JOB_QUEUE_STATUS,
            cls.SKIP_REASON,
            cls.SKIP_FEEDBACK,
            cls.ON_SHEET,
            cls.FOUND_AT,  # ai: claude-opus-5-5 | 2026-12-08 -- was DATE_FOUND
            cls.DUPLICATE_OF_ID,
            cls.DISMISSED_DUPLICATE_IDS,
        )

    @classmethod
    def sheet_summary(cls) -> tuple[str, ...]:
        """Column names for the Applications-sheet list query."""
        return (
            cls.ID,
            cls.COMPANY,
            cls.JOB_QUEUE_STATUS,
            cls.SOURCE,
            cls.FOUND_AT,  # ai: claude-opus-5-5 | 2026-12-08 -- was DATE_FOUND
            cls.FOUND_AT_HAS_TIME,
            cls.JOB_TITLE,
            cls.URL,
            cls.NOTES,
            cls.DUPLICATE_OF_ID,
            cls.SKIP_REASON,
            # ai: claude-sonnet-5 | 2026-10-19 — the alias-resolved identity
            # frontend company-matching needs (TriagePanel.tsx's allSheetRows
            # filter) so it can compare rows by this column's equality instead
            # of re-normalizing company text and re-resolving aliases
            # client-side.
            cls.COMPANY_NORMALIZED,
            cls.ORIGIN,  # ai: claude-opus-5-5 | 2026-11-11 — the sheet's origin badge/filter
        )
