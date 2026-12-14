# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================
# ai: claude-opus-5-5 | 2026-10-14
"""browser_capture_queue origin tracking, against a real Postgres schema.

Covers the producer (the repository's enqueue methods writing origin /
origin_detail) and the consumer (routes/import_.py's _describe_capture_origin,
which the import dialog's Origin block is built from) across the real
boundary, so a column/alias mismatch between them fails here rather than as a
silently-empty Origin block.
"""

from __future__ import annotations

import pytest

import config
from backend.db import CaptureQueueOrigin, get_connection
from backend.db.repositories.user_accounts import PostgresUserAccountRepository
from backend.db.row_level_security import set_current_user
from backend.rows.browser_capture_queue import CaptureQueueRef
from backend.utils.utils import get_repos
from routes.import_ import _describe_capture_origin
from tests.db_roles import runtime_database_url
from web.extension_listener import (
    _add_career_site_for_listener,
    _add_email_source_for_listener,
    _report_capture_failed,
)

_EMAIL_LINK = "https://app.welcometothejungle.com/jobs/abc?token=xyz"


@pytest.fixture(autouse=True)
def _test_db(pg_dsn: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "DATABASE_URL", runtime_database_url(pg_dsn))


def _new_user(pg_dsn: str, email: str) -> int:
    conn = get_connection(pg_dsn)
    try:
        account = PostgresUserAccountRepository(conn).create_pending(
            email, f"seed-{email}", "2099-01-01"
        )
        conn.commit()
        return account.id
    finally:
        conn.close()


def _enqueue_email_link(user_id: int) -> None:
    with get_repos(user_id) as repos:
        set_current_user(repos["conn"].cursor(), user_id)
        repos["browser_capture_queue"].enqueue(
            user_id,
            _EMAIL_LINK,
            "Welcome to the Jungle",
            origin=CaptureQueueOrigin.EMAIL_SCAN,
            origin_detail='WTTJ <alerts@wttj.example> — "5 new jobs"',
        )
        repos["conn"].commit()


def test_enqueue_records_origin_and_find_latest_reads_it_back(pg_dsn: str) -> None:
    user_id = _new_user(pg_dsn, "origin-email@example.com")
    _enqueue_email_link(user_id)

    with get_repos(user_id) as repos:
        set_current_user(repos["conn"].cursor(), user_id)
        exact = repos["browser_capture_queue"].find_latest_for_url(user_id, _EMAIL_LINK)
        # The extension can report the URL with the token stripped.
        stripped = repos["browser_capture_queue"].find_latest_for_url(
            user_id, "https://app.welcometothejungle.com/jobs/abc"
        )

    assert exact is not None
    assert exact.origin == "email_scan"
    assert exact.origin_detail == 'WTTJ <alerts@wttj.example> — "5 new jobs"'
    assert exact.site_name == "Welcome to the Jungle"
    assert exact.created_at
    assert stripped is not None and stripped.id == exact.id


def test_specialized_enqueues_record_fixed_origins(pg_dsn: str) -> None:
    user_id = _new_user(pg_dsn, "origin-fixed@example.com")
    source_url = "https://careers.example.com/jobs"
    check_url = "https://careers.example.com/jobs/7"
    with get_repos(user_id) as repos:
        set_current_user(repos["conn"].cursor(), user_id)
        queue_repo = repos["browser_capture_queue"]
        queue_repo.enqueue_for_source(user_id, source_url, "Example Careers", 11)
        queue_repo.enqueue_once_for_purpose(user_id, check_url, "Example", "closed_req", 7)
        repos["conn"].commit()
        source_row = queue_repo.find_latest_for_url(user_id, source_url)
        check_row = queue_repo.find_latest_for_url(user_id, check_url)

    assert source_row is not None and check_row is not None
    assert source_row.origin == "career_site"
    assert source_row.origin_detail == "Example Careers"
    assert check_row.origin == "status_check"
    assert check_row.origin_detail == "Job #7 (closed_req)"


# ai: claude-sonnet-5 | 2026-10-15
def test_mark_done_by_urls_still_matches_after_a_stale_processing_reset(
    pg_dsn: str,
) -> None:
    """A capture that takes close to (or past) claim_pending's 10-minute
    stale-processing cutoff can have its queue row reset back to 'pending'
    -- by that same mechanism, on a later /queue poll -- in the window
    between the capture starting and it finally posting its result. If
    mark_done_by_urls only matched 'processing', that race permanently lost
    the row: it was never marked done even though the capture genuinely
    succeeded, so the extension kept retrying (and re-opening a browser tab
    for) a job that was already correctly captured. Confirmed live
    2026-10-15 with a slow Workable page reached via a Matcha.fm redirect."""
    user_id = _new_user(pg_dsn, "origin-stale-race@example.com")
    url = "https://matcha.fm/job/race-condition-test"
    with get_repos(user_id) as repos:
        set_current_user(repos["conn"].cursor(), user_id)
        queue_repo = repos["browser_capture_queue"]
        queue_repo.enqueue(
            user_id,
            url,
            "Test Co",
            origin=CaptureQueueOrigin.REFRESH_FROM_URL,
            origin_detail="Job #1",
        )
        repos["conn"].commit()
        queue_repo.claim_pending(user_id, limit=10)  # pending -> processing
        repos["conn"].commit()

        # Simulate claim_pending's own stale-processing reset firing on a
        # later poll while this capture is still in flight (status back to
        # 'pending', the same transition that function performs).
        repos["conn"].cursor().execute(
            "UPDATE browser_capture_queue SET status = 'pending'"
            " WHERE user_id = %s AND url = %s",
            (user_id, url),
        )
        repos["conn"].commit()

        queue_repo.mark_done_by_urls(user_id, [url])
        repos["conn"].commit()

        rows = [r for r in queue_repo.get_all(user_id) if r.url == url]

    assert rows[0].status == "done"


def test_find_latest_for_url_never_returns_another_users_row(pg_dsn: str) -> None:
    owner = _new_user(pg_dsn, "origin-owner@example.com")
    other = _new_user(pg_dsn, "origin-other@example.com")
    _enqueue_email_link(owner)

    with get_repos(other) as repos:
        set_current_user(repos["conn"].cursor(), other)
        found = repos["browser_capture_queue"].find_latest_for_url(other, _EMAIL_LINK)

    assert found is None


def test_describe_capture_origin_for_a_queued_email_link(pg_dsn: str) -> None:
    user_id = _new_user(pg_dsn, "origin-describe@example.com")
    _enqueue_email_link(user_id)

    origin = _describe_capture_origin(
        user_id,
        {"url": "https://www.welcometothejungle.com/en/jobs/abc", "queue_url": _EMAIL_LINK},
        "listener",
    )

    assert origin["channel"] == "Browser extension — capture queue"
    assert origin["page_url"] == "https://www.welcometothejungle.com/en/jobs/abc"
    assert origin["queue_reason"] == "Email scan"
    assert origin["queue_detail"] == 'WTTJ <alerts@wttj.example> — "5 new jobs"'
    assert origin["queued_at"]


def test_describe_capture_origin_for_a_manual_capture(pg_dsn: str) -> None:
    user_id = _new_user(pg_dsn, "origin-manual@example.com")

    origin = _describe_capture_origin(
        user_id, {"url": "https://jobs.example.com/search"}, "listener"
    )

    assert origin == {
        "channel": "Browser extension — manual capture",
        "page_url": "https://jobs.example.com/search",
        "queue_reason": "",
        "queue_detail": "",
        "queued_at": "",
    }


# ai: claude-sonnet-5 | 2026-11-29
# web/extension_listener.py's /capture-failed handler used to identify the
# queue row by URL (find_latest_for_url, any status, most recent) and mark
# it failed unconditionally -- a late report could resolve to a different
# row sharing the same path, or overwrite a capture that had since
# succeeded. mark_failed_if_current() is the fix: it only transitions the
# exact attempt claim_pending() handed out, identified by (id, retry_count).
def test_mark_failed_if_current_fails_the_claimed_attempt(pg_dsn: str) -> None:
    user_id = _new_user(pg_dsn, "mark-failed-current@example.com")
    with get_repos(user_id) as repos:
        set_current_user(repos["conn"].cursor(), user_id)
        queue_repo = repos["browser_capture_queue"]
        source_id = repos["career_sites"].insert(
            user_id,
            {
                "name": "Example Careers",
                "url": "https://careers.example.com",
                "enabled": 1,
                "collection_mode": "automatic_browser",
            },
        )
        repos["conn"].commit()
        queue_repo.enqueue_for_source(
            user_id, "https://careers.example.com/jobs", "Example Careers", source_id
        )
        repos["conn"].commit()
        (claimed,) = queue_repo.claim_pending(user_id, limit=10)
        repos["conn"].commit()

        updated = queue_repo.mark_failed_if_current(
            user_id, claimed.id, claimed.retry_count, "Looks like a login wall"
        )
        repos["conn"].commit()
        row = queue_repo.get_all(user_id)[0]

    assert updated == CaptureQueueRef(id=claimed.id, source_id=source_id)
    assert row.status == "failed"
    assert row.error_msg == "Looks like a login wall"


def test_mark_failed_if_current_never_overwrites_a_completed_capture(pg_dsn: str) -> None:
    """A capture-failure report that arrives after the capture already
    succeeded must not revert the row to 'failed'."""
    user_id = _new_user(pg_dsn, "mark-failed-late@example.com")
    url = "https://careers.example.com/jobs/late-success"
    with get_repos(user_id) as repos:
        set_current_user(repos["conn"].cursor(), user_id)
        queue_repo = repos["browser_capture_queue"]
        queue_repo.enqueue(user_id, url, "Example", origin=CaptureQueueOrigin.MANUAL)
        repos["conn"].commit()
        (claimed,) = queue_repo.claim_pending(user_id, limit=10)
        repos["conn"].commit()

        # The capture actually succeeds before the (delayed) failure report arrives.
        queue_repo.mark_done_by_urls(user_id, [url])
        repos["conn"].commit()

        updated = queue_repo.mark_failed_if_current(
            user_id, claimed.id, claimed.retry_count, "Timed out waiting for a response"
        )
        repos["conn"].commit()
        row = queue_repo.get_all(user_id)[0]

    assert updated is None
    assert row.status == "done"


def test_mark_failed_if_current_never_touches_a_superseded_attempt(pg_dsn: str) -> None:
    """A late failure report naming a stale retry_count -- the row having
    since been reclaimed as a newer attempt by claim_pending's own
    stale-processing sweep -- must not fail that newer attempt."""
    user_id = _new_user(pg_dsn, "mark-failed-superseded@example.com")
    url = "https://careers.example.com/jobs/superseded"
    with get_repos(user_id) as repos:
        set_current_user(repos["conn"].cursor(), user_id)
        queue_repo = repos["browser_capture_queue"]
        queue_repo.enqueue(user_id, url, "Example", origin=CaptureQueueOrigin.MANUAL)
        repos["conn"].commit()
        (first_attempt,) = queue_repo.claim_pending(user_id, limit=10)
        repos["conn"].commit()

        # Simulate claim_pending's own stale-processing sweep reclaiming this
        # row as a new attempt, exactly as a stuck first attempt would look.
        with repos["conn"].cursor() as cur:
            cur.execute(
                "UPDATE browser_capture_queue SET updated_at = NOW() - INTERVAL '11 minutes'"
                " WHERE id = %s",
                (first_attempt.id,),
            )
        repos["conn"].commit()
        (second_attempt,) = queue_repo.claim_pending(user_id, limit=10)
        repos["conn"].commit()
        assert second_attempt.id == first_attempt.id
        assert second_attempt.retry_count == first_attempt.retry_count + 1

        # The first attempt's own (now-late) failure report names its
        # original, now-superseded retry_count.
        updated = queue_repo.mark_failed_if_current(
            user_id, first_attempt.id, first_attempt.retry_count, "The extension gave up"
        )
        repos["conn"].commit()
        row = queue_repo.get_all(user_id)[0]

    assert updated is None
    assert row.status == "processing"
    assert row.retry_count == first_attempt.retry_count + 1


def test_report_capture_failed_marks_the_claimed_attempt_and_flags_the_source(pg_dsn: str) -> None:
    user_id = _new_user(pg_dsn, "report-failed-flag@example.com")
    with get_repos(user_id) as repos:
        set_current_user(repos["conn"].cursor(), user_id)
        source_id = repos["career_sites"].insert(
            user_id,
            {
                "name": "LinkedIn Search",
                "url": "https://www.linkedin.com/jobs/search-results/",
                "enabled": 1,
                "collection_mode": "automatic_browser",
            },
        )
        repos["conn"].commit()
        repos["browser_capture_queue"].enqueue_for_source(
            user_id, "https://www.linkedin.com/jobs/search-results/", "LinkedIn Search", source_id
        )
        repos["conn"].commit()
        (claimed,) = repos["browser_capture_queue"].claim_pending(user_id, limit=10)
        repos["conn"].commit()

    _report_capture_failed(user_id, claimed.id, claimed.retry_count, "Looks like a login wall", True)

    with get_repos(user_id) as repos:
        set_current_user(repos["conn"].cursor(), user_id)
        row = repos["browser_capture_queue"].get_all(user_id)[0]
        source = repos["career_sites"].get_by_id(user_id, source_id)

    assert row.status == "failed"
    assert source.needs_attention == 1
    assert source.attention_reason == "Looks like a login wall"


def test_report_capture_failed_is_a_no_op_once_the_capture_already_succeeded(pg_dsn: str) -> None:
    """The exact bug the review flagged: a delayed failure report for an
    attempt that already succeeded must neither revert the row to failed
    nor flag the source as needing attention."""
    user_id = _new_user(pg_dsn, "report-failed-late@example.com")
    url = "https://www.linkedin.com/jobs/search-results/"
    with get_repos(user_id) as repos:
        set_current_user(repos["conn"].cursor(), user_id)
        source_id = repos["career_sites"].insert(
            user_id,
            {"name": "LinkedIn Search", "url": url, "enabled": 1, "collection_mode": "automatic_browser"},
        )
        repos["conn"].commit()
        repos["browser_capture_queue"].enqueue_for_source(user_id, url, "LinkedIn Search", source_id)
        repos["conn"].commit()
        (claimed,) = repos["browser_capture_queue"].claim_pending(user_id, limit=10)
        repos["conn"].commit()
        repos["browser_capture_queue"].mark_done_by_urls(user_id, [url])
        repos["conn"].commit()

    _report_capture_failed(
        user_id, claimed.id, claimed.retry_count, "Timed out waiting for a response", True
    )

    with get_repos(user_id) as repos:
        set_current_user(repos["conn"].cursor(), user_id)
        row = repos["browser_capture_queue"].get_all(user_id)[0]
        source = repos["career_sites"].get_by_id(user_id, source_id)

    assert row.status == "done"
    assert source.needs_attention == 0


# ai: claude-sonnet-5 | 2026-11-29
def test_add_career_site_for_listener_a_repeat_click_does_not_duplicate(pg_dsn: str) -> None:
    """The extension's "Add this job board" button calls this on every click --
    a repeat click (re-applying filters, a double click) must return the
    existing source instead of inserting a second row. Previously a racy
    SELECT-then-INSERT check; now backed by CAREER_SITE_SOURCES_URL_UNIQUE_INDEX."""
    user_id = _new_user(pg_dsn, "add-career-site@example.com")

    first = _add_career_site_for_listener(user_id, "Acme Careers", "https://acme.example/careers")
    second = _add_career_site_for_listener(user_id, "Acme Careers", "https://acme.example/careers")

    assert first["already_added"] is False
    assert second["already_added"] is True
    assert second["source"]["id"] == first["source"]["id"]

    with get_repos(user_id) as repos:
        set_current_user(repos["conn"].cursor(), user_id)
        assert len(repos["career_sites"].get_all(user_id)) == 1


# ai: claude-sonnet-5 | 2026-11-29
def test_add_email_source_for_listener_a_repeat_click_does_not_duplicate(pg_dsn: str) -> None:
    """Same idempotency contract as the career-site button above, for the
    extension's "Add this sender" button."""
    user_id = _new_user(pg_dsn, "add-email-source@example.com")

    first = _add_email_source_for_listener(user_id, "Greenhouse", "notifications@greenhouse.io")
    second = _add_email_source_for_listener(user_id, "Greenhouse", "notifications@greenhouse.io")

    assert first["already_added"] is False
    assert second["already_added"] is True
    assert second["source"]["id"] == first["source"]["id"]

    with get_repos(user_id) as repos:
        set_current_user(repos["conn"].cursor(), user_id)
        assert len(repos["sources"].get_all(user_id)) == 1


# ai: claude-sonnet-5 | 2026-11-29
def test_add_email_source_for_listener_does_not_collide_with_a_filtered_sibling(
    pg_dsn: str,
) -> None:
    """A repeat "Add this sender" click must only recognise an unfiltered
    source for that sender as "already added" -- a sibling source for the
    same sender with a subject filter is a distinct, intentional source and
    must not block (or be mistaken for) the unfiltered one."""
    user_id = _new_user(pg_dsn, "add-email-source-filtered@example.com")
    with get_repos(user_id) as repos:
        set_current_user(repos["conn"].cursor(), user_id)
        repos["sources"].insert(
            user_id,
            {
                "name": "Welcome to the Jungle (new match only)",
                "match_type": "sender_email",
                "match_value": "alerts@welcometothejungle.com",
                "subject_filter_mode": "starts_with",
                "subject_filter_value": "new match",
                "enabled": 1,
            },
        )
        repos["conn"].commit()

    result = _add_email_source_for_listener(
        user_id, "Welcome to the Jungle", "alerts@welcometothejungle.com"
    )

    assert result["already_added"] is False
    with get_repos(user_id) as repos:
        set_current_user(repos["conn"].cursor(), user_id)
        assert len(repos["sources"].get_all(user_id)) == 2
