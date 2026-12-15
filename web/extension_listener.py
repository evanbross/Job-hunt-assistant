# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

"""Wiring for the browser extension's two servers: the HTTP import listener and the
capture-queue WebSocket.

These are separate servers on their own ports, not Flask routes, so they are not part
of `create_app()`. Every callback below receives the user id the listener already
authenticated from the extension's bearer token; none resolves a default account. They
run on listener/WebSocket threads with no Flask session, so each opens its own
short-lived DB connection. Moved out of app.py on 2026-11-05.

Two ways to run them:
- the desktop launcher (app.py) calls start_extension_servers() inside its own process;
- a hosted deployment runs them as their own process, `python -m web.extension_listener`
  (main() below), behind the reverse proxy (docs/cloud-deployment-readiness-plan.md 1.3).
"""

from __future__ import annotations

import logging
import signal
import sys
import threading
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any

import config
from backend.ai_provider import AIProviderError
from backend.application_answer_suggestions import suggest_application_answers
from backend.contacts.outreach_batches import (
    AdvanceOutcome,
    OutreachOutcome,
    outreach_batch_outcome,
    stage_next_in_batch,
)
from backend.contacts.outreach_drafts import OutreachDraftWriter, claim_draft_for_page
from backend.db import (
    BROWSER_QUEUE_CLAIM_BATCH_SIZE,
    DuplicateCareerSiteUrlError,
    DuplicateEmailSourceError,
)
from backend.error_tracking import init_error_tracking
from backend.extension_auth.token_service import ExtensionTokenService
from backend.extension_auth.ws_tickets import WebSocketTicketStore
from backend.leads.lead_suggestions import capture_conversation
from backend.leads.linkedin_messages import CapturedConversation
from backend.logging_setup import configure_logging
from backend.queue_websocket import QueueWebSocketServer, start_queue_websocket_server
from backend.resume.resume_file_service import ResumeFileService
from backend.scanning.import_listener import (
    JobImportListener,
    get_job_import_listener_config,
    start_job_import_listener,
)
from backend.scanning.platform_detection import platform_for_site_url
from backend.security.client_ip import Network, parse_trusted_proxies
from backend.user_events import UserEventTopic, get_user_events
from backend.utils.utils import get_repos
from routes.applications import submit_closed_req_capture
from routes.import_ import queue_import_capture
from web.serving import check_startup_secrets, verify_database_ready

logger = logging.getLogger(__name__)


# ai: claude-sonnet-5 | 2026-09-26
def authenticate_extension_token(token: str) -> int | None:
    """Called from the import listener thread on every request: resolve a
    presented extension token to the user who owns it, or None."""
    with get_repos() as repos:
        identity = ExtensionTokenService(repos["extension_tokens"]).authenticate(token)
        repos["conn"].commit()
    return identity.user_id if identity else None


def _claim_browser_capture_queue(user_id: int) -> list[dict]:
    with get_repos(user_id) as repos:
        items = repos["browser_capture_queue"].claim_pending(
            user_id, limit=BROWSER_QUEUE_CLAIM_BATCH_SIZE
        )
        repos["conn"].commit()
    return [item.to_json() for item in items]  # ai: claude-sonnet-5-5 | 2026-12-13


# ai: claude-sonnet-5 | 2026-07-22
def _browser_capture_queue_has_pending(user_id: int) -> bool:
    """Called from the queue WebSocket server's watcher thread."""
    with get_repos(user_id) as repos:
        return repos["browser_capture_queue"].has_pending(user_id)


# ai: claude-sonnet-4-6 | 2026-07-02
def _handle_listener_capture(user_id: int, body: dict) -> tuple[dict, int]:
    """Routes captures from the browser extension by purpose.

    Closed-req checks (see routes.applications.run_req_closed_scan_task) post the
    raw captured HTML for classification rather than going through the job-import
    pipeline, which expects structured job listings.
    """
    if body.get("purpose") == "closed_req":
        return submit_closed_req_capture(user_id, body)
    return queue_import_capture(body, trigger="listener", user_id=user_id)


# ai: claude-sonnet-5 | 2026-08-13
def _get_application_profile_for_listener(user_id: int) -> dict | None:
    with get_repos(user_id) as repos:
        profile = repos["application_profile"].get(user_id)
        return profile.to_json() if profile else None


# ai: claude-sonnet-5 | 2026-08-13
# ai: claude-sonnet-5 | 2026-09-26 -- the PDF now lives, encrypted, in the
# authenticated user's own resume row (backend/resume/resume_file_service.py),
# not in a shared file, so this can only ever return that user's resume.
def get_resume_file_bytes(user_id: int) -> tuple[bytes, str] | None:
    with get_repos(user_id) as repos:
        return ResumeFileService(repos["resume"]).load_file(user_id)


# ai: claude-sonnet-5 | 2026-08-13
def _get_application_answers_for_listener(user_id: int) -> list[dict]:
    with get_repos(user_id) as repos:
        return [answer.to_json() for answer in repos["application_answers"].get_all(user_id)]


# ai: claude-opus-5-5 | 2026-11-17
def learn_application_answers(
    user_id: int, answers: list[tuple[str, str]], platform: str | None
) -> list[dict]:
    """Save the (question, answer) pairs the user ticked in the extension's
    autofill review panel. One transaction, so a failure part-way saves none
    of them rather than leaving the batch half-applied."""
    with get_repos(user_id) as repos:
        saved = [
            repos["application_answers"].upsert(
                user_id,
                question_text=question_text,
                answer_text=answer_text,
                platform=platform,
            )
            for question_text, answer_text in answers
        ]
        repos["conn"].commit()
    return [answer.to_json() for answer in saved]


# ai: claude-opus-5-5 | 2026-11-17
def record_application_answer_use(user_id: int, answer_ids: list[int]) -> int:
    """Count a use of each saved answer the extension's autofill just filled."""
    with get_repos(user_id) as repos:
        recorded = repos["application_answers"].record_use(user_id, answer_ids)
        repos["conn"].commit()
    return recorded


# ai: claude-opus-5-5 | 2026-10-14
def _claim_linkedin_outreach_draft(user_id: int, page_url: str) -> dict | None:
    """Called when the extension finishes loading a LinkedIn profile page."""
    with get_repos(user_id) as repos:
        claimed = claim_draft_for_page(user_id, page_url, repos, datetime.now(UTC))
        repos["conn"].commit()
    if claimed is None:
        return None
    return {
        "contact_id": claimed.contact_id,
        "full_name": claimed.full_name,
        "message": claimed.message,
        "batch": claimed.batch,
    }


# ai: claude-sonnet-5 | 2026-12-01
# ai: claude-opus-5-5 | 2026-12-10 -- phase 2 can hand back None (next contact
# deleted mid-step); loop so phase 1 resumes the claimed step past it.
def advance_linkedin_outreach_batch(user_id: int, contact_id: int, outcome: OutreachOutcome) -> dict[str, Any]:  # ai: claude-opus-5-5 | 2026-12-12
    """Called when the extension reports that the user sent or cancelled the
    current batch contact's message. Two DB connections, same as
    build_outreach_draft's route: the AI personalization call (if the batch
    uses it) for the next contact happens with neither held open (see
    backend/contacts/outreach_batches.py). Each pass of the loop either ends
    the request or skips a contact deleted mid-step, so it ends."""
    now = datetime.now(UTC)
    while True:
        with get_repos(user_id) as repos:
            step = outreach_batch_outcome(user_id, contact_id, outcome, repos, now)
            repos["conn"].commit()
        if not step.accepted or step.done or step.next_contact is None:
            get_user_events().publish(user_id, UserEventTopic.CONTACTS_OUTREACH)
            return asdict(AdvanceOutcome(accepted=step.accepted, done=step.done))

        draft = step.template_draft or ""
        if step.use_ai:
            try:
                draft = OutreachDraftWriter(user_id).write(step.next_contact, draft, step.candidate_profile)
            except AIProviderError as exc:
                logger.warning("AI personalization failed for a batch contact; using the template as-is: %s", exc)

        with get_repos(user_id) as repos:
            result = stage_next_in_batch(user_id, contact_id, step, draft, repos, now)
            repos["conn"].commit()
        if result is not None:
            get_user_events().publish(user_id, UserEventTopic.CONTACTS_OUTREACH)
            return asdict(result)


# ai: claude-opus-5-5 | 2026-11-18
def _capture_linkedin_conversation(user_id: int, capture: CapturedConversation) -> dict[str, Any]:
    """Called when the user captures a LinkedIn thread from the extension."""
    with get_repos(user_id) as repos:
        outcome = capture_conversation(user_id, repos, capture, datetime.now(UTC).isoformat(timespec="seconds"))
        repos["conn"].commit()
    get_user_events().publish(user_id, UserEventTopic.LEAD_SUGGESTIONS)
    return asdict(outcome)


# ai: claude-sonnet-5 | 2026-11-29 -- used to check get_by_url() then insert
# if nothing was found, racy against a concurrent "Add this job board" click
# or routes/scan.py's Getro auto-registration (both can see no match and both
# insert). Now just inserts and lets CAREER_SITE_SOURCES_URL_UNIQUE_INDEX
# decide: the loser of that race gets DuplicateCareerSiteUrlError instead of
# a second row.
def _add_career_site_for_listener(user_id: int, name: str, url: str) -> dict[str, Any]:
    """Called from the extension's "Add this job board" button on a search-results
    page: the same insert Settings > Job Boards makes, but idempotent on url so a
    repeat click (e.g. re-applying filters, a double click) doesn't create a
    duplicate source."""
    with get_repos(user_id) as repos:
        try:
            source_id = repos["career_sites"].insert(
                user_id,
                {
                    "name": name,
                    "url": url,
                    "enabled": 1,
                    "collection_mode": "automatic",
                    "detected_platform": platform_for_site_url(url),
                    "recapture_interval_days": 7,
                    "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
                },
            )
        except DuplicateCareerSiteUrlError:
            existing = repos["career_sites"].get_by_url(user_id, url)
            if existing is None:
                raise
            return {"source": existing.to_json(), "already_added": True}  # ai: claude-opus-5-5 | 2026-12-13
        row = repos["career_sites"].get_by_id(user_id, source_id)
        repos["conn"].commit()
    return {"source": row.to_json() if row else None, "already_added": False}  # ai: claude-opus-5-5 | 2026-12-13


# ai: claude-sonnet-5 | 2026-11-29 -- same race as _add_career_site_for_listener
# above, fixed the same way. The fallback uses get_by_identity(), not
# get_by_match(): this button always adds with no subject filter, and
# get_by_match() alone can't tell this apart from a sibling source for the
# same sender that does have a filter (those must stay distinct sources).
def _add_email_source_for_listener(user_id: int, name: str, email: str) -> dict[str, Any]:
    """Called from the extension's "Add this sender" button on an open Gmail
    message: the same insert Settings > Email Sources makes, but idempotent on
    the sender address so a repeat click doesn't create a duplicate source."""
    with get_repos(user_id) as repos:
        try:
            source_id = repos["sources"].insert(
                user_id,
                {
                    "name": name,
                    "match_type": "sender_email",
                    "match_value": email,
                    "enabled": 1,
                },
            )
        except DuplicateEmailSourceError:
            existing = repos["sources"].get_by_identity(
                user_id, "sender_email", email, None, None, None
            )
            if existing is None:
                raise
            return {"source": existing.to_json(), "already_added": True}  # ai: claude-sonnet-5-5 | 2026-12-13
        source = repos["sources"].get_by_id(user_id, source_id)
        repos["conn"].commit()
    return {"source": source.to_json() if source else None, "already_added": False}  # ai: claude-sonnet-5-5 | 2026-12-13


# ai: claude-sonnet-5 | 2026-11-29 -- took queue_url, looked the row up by
# URL (which could resolve to a different row sharing the same path), and
# marked it failed unconditionally -- a late report could overwrite a
# capture that had already succeeded, or flag the wrong source. Now takes
# the exact queue_id + attempt the extension was given at claim time, and
# the transition itself is conditional on that attempt still being current
# (see mark_failed_if_current()).
def _report_capture_failed(
    user_id: int, queue_id: int, attempt: int, reason: str, needs_login: bool
) -> None:
    """Called when the extension gives up on a queued capture. Marks that
    exact attempt failed (instead of leaving it to claim_pending's slower
    staleness sweep) and, when it looks like a login wall, flags the
    career-site source so the scheduler stops re-queuing a capture that
    cannot succeed until the user signs back in -- but only when the
    transition actually happened: a stale report for an attempt that
    already succeeded, or that a newer attempt has since superseded, must
    not retroactively flag a working source."""
    with get_repos(user_id) as repos:
        updated = repos["browser_capture_queue"].mark_failed_if_current(
            user_id, queue_id, attempt, reason
        )
        source_id = updated.source_id if updated is not None else None  # ai: claude-sonnet-5-5 | 2026-12-13
        if needs_login and source_id is not None:
            repos["career_sites"].flag_attention(user_id, source_id, reason)
        repos["conn"].commit()


# ai: claude-opus-5-5 | 2026-11-05
def start_extension_servers(
    trusted_proxies: tuple[Network, ...],
) -> tuple[JobImportListener | None, QueueWebSocketServer | None]:
    """Start the import listener and the queue WebSocket server, sharing one ticket
    store: the listener issues WebSocket tickets and the WebSocket server redeems them,
    so both must live in the same process. Either may be None if it is disabled or
    could not start (see each start_* function)."""
    ws_tickets = WebSocketTicketStore()
    import_listener = start_job_import_listener(
        authenticate_extension_token,
        _handle_listener_capture,
        claim_queue=_claim_browser_capture_queue,
        get_profile=_get_application_profile_for_listener,
        get_resume_file=get_resume_file_bytes,
        get_answers=_get_application_answers_for_listener,
        learn_answers=learn_application_answers,
        suggest_answers=suggest_application_answers,
        record_answer_use=record_application_answer_use,
        claim_outreach_draft=_claim_linkedin_outreach_draft,
        advance_outreach_batch=advance_linkedin_outreach_batch,
        capture_conversation=_capture_linkedin_conversation,
        add_career_site=_add_career_site_for_listener,
        report_capture_failed=_report_capture_failed,
        add_email_source=_add_email_source_for_listener,
        ws_tickets=ws_tickets,
        trusted_proxies=trusted_proxies,
    )
    queue_ws_server = start_queue_websocket_server(
        ws_tickets.redeem, _browser_capture_queue_has_pending
    )
    return import_listener, queue_ws_server


# ai: claude-opus-5-5 | 2026-11-06
def bound_port_problem(
    import_listener: JobImportListener | None,
    queue_ws_server: QueueWebSocketServer | None,
    listener_config: dict[str, Any],
) -> str | None:
    """Why a standalone listener process must not keep running, or None if it's fine.

    On the desktop each server falls back to an OS-assigned port when its configured one
    is taken, and app.py registers whatever it got with the dev Caddy. A hosted reverse
    proxy has fixed upstreams (deploy/Caddyfile), so a fallback there would look like a
    healthy process while every extension request failed: refuse it instead
    (COMMON_CODING_STANDARDS.md, auto-selected runtime values)."""
    if import_listener is None or queue_ws_server is None:
        return (
            "The extension listener or its WebSocket server did not start: it is disabled"
            " (Settings > System > Import Listener) or its host could not be used."
        )
    expected = (int(listener_config["port"]), int(listener_config["ws_port"]))
    actual = (import_listener.port, queue_ws_server.port)
    if actual != expected:
        return (
            f"The extension servers bound ports {actual} instead of the configured {expected},"
            " which the reverse proxy forwards to. Free the configured ports (or change the"
            " proxy and the setting together) and restart."
        )
    return None


# ai: claude-opus-5-5 | 2026-11-06
def main() -> int:
    """Run the extension servers as their own process until SIGTERM/SIGINT."""
    configure_logging()
    init_error_tracking("listener")  # ai: claude-opus-5-5 | 2026-11-08
    check_startup_secrets()  # resume files and tokens are decrypted here
    verify_database_ready()
    import_listener, queue_ws_server = start_extension_servers(
        parse_trusted_proxies(config.TRUSTED_PROXIES)
    )
    try:
        problem = bound_port_problem(
            import_listener, queue_ws_server, get_job_import_listener_config()
        )
        if problem:
            logger.critical("%s", problem)
            return 1
        stop = threading.Event()
        signal.signal(signal.SIGTERM, lambda *_: stop.set())
        signal.signal(signal.SIGINT, lambda *_: stop.set())
        logger.info(
            "Extension listener serving on :%s, WebSocket on :%s.",
            import_listener.port if import_listener else None,
            queue_ws_server.port if queue_ws_server else None,
        )
        while not stop.wait(1.0):  # a timed wait, so signals are handled promptly on Windows too
            pass
        return 0
    finally:
        for server in (import_listener, queue_ws_server):
            if server is not None:
                server.stop()


if __name__ == "__main__":
    sys.exit(main())
