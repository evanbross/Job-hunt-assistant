# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

"""Automated LinkedIn outreach batches: walk a pre-ordered list of contacts one
at a time, staging each one's draft the same way a one-off "Open in LinkedIn"
click does, so the existing extension pipeline (claim -> paste) needs no
batch-specific logic of its own. The browser extension still never clicks
LinkedIn's own Send button -- see linkedin-outreach.js -- it only reports
whether the user sent the message or cancelled it, via
/linkedin-outreach/batch/advance (web/extension_listener.py).

advance_batch is split into two DB phases around the (optional) AI call, the
same way routes/contacts.py's build_outreach_draft is: outreach_batch_outcome()
reads/writes under one connection and hands back plain values, the caller
personalizes with OutreachDraftWriter with no connection open, then
stage_next_in_batch() opens a second connection to write the result. See
PYTHON_STANDARDS.md "Connection Lifetime vs. Slow External Work".

Because the two phases are separate transactions, phase 1 claims the step
(PostgresOutreachBatchRepository.claim_outcome) before logging anything, and
phase 2 stages the next draft only if that claim still holds. A repeated report
therefore logs one message, and a Stop between the phases deletes the batch so
phase 2 does nothing and no next tab opens. A report for a step that was
claimed but never finished (phase 2 crashed, or a duplicate delivery arrived
mid-step) resumes it without logging again.

The frontend owns queue ordering (OutreachQueue.tsx's `queue` memo); this
module never recomputes it -- start_batch takes the order as given."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from backend.contacts.outreach_drafts import (
    log_outreach_and_clear_draft,
    render_outreach_template,
)
from backend.db import Repositories
from backend.db.repositories.outreach_batches import DuplicateOutreachBatchError
from backend.rows.contacts import ContactRow
from backend.utils.utils import CandidateProfileMissingError, get_candidate_profile

logger = logging.getLogger(__name__)

__all__ = [
    "AdvanceOutcome",
    "BatchStarted",
    "DuplicateOutreachBatchError",
    "NextBatchStep",
    "outreach_batch_outcome",
    "stage_next_in_batch",
    "start_batch",
    "stop_batch",
]


# ai: claude-sonnet-5 | 2026-12-01
@dataclass(frozen=True)
class BatchStarted:
    total_count: int


# ai: claude-sonnet-5 | 2026-12-01
@dataclass(frozen=True)
class AdvanceOutcome:
    accepted: bool  # False: stale/duplicate report, or no active batch at all
    done: bool  # True: the batch finished -- nothing left to open
    next_contact_id: int | None = None
    next_full_name: str | None = None
    next_profile_url: str | None = None


# ai: claude-sonnet-5 | 2026-12-01
@dataclass(frozen=True)
class NextBatchStep:
    """What outreach_batch_outcome found, for the caller to finish outside any
    open DB connection (render/personalize), then hand to stage_next_in_batch.
    next_contact is the full contact row -- OutreachDraftWriter.write() needs
    more than just its name (position, company_raw) to personalize."""

    accepted: bool
    done: bool
    next_contact: ContactRow | None = None  # ai: claude-sonnet-5-5 | 2026-12-14
    template_draft: str | None = None  # render_outreach_template()'s output -- pre-AI
    use_ai: bool = False
    candidate_profile: str = ""  # fetched here (still has a connection); "" if use_ai is False
    remaining_contact_ids: list[int] | None = None  # already past next_contact
    batch_id: int | None = None  # ai: claude-opus-5-5 | 2026-12-10 -- phase 2's guard


def start_batch(
    user_id: int,
    ordered_contact_ids: list[int],
    template_id: int,
    use_ai: bool,
    repos: Repositories,
    now: datetime,
) -> BatchStarted:
    """ordered_contact_ids[0] must already be staged by the caller (the same
    stage_outreach_draft call a one-off "Open in LinkedIn" click makes) before
    calling this. Raises DuplicateOutreachBatchError if a batch is already
    active for this user."""
    now_iso = now.isoformat(timespec="seconds")
    repos["outreach_batches"].start(
        user_id,
        template_id,
        use_ai,
        current_contact_id=ordered_contact_ids[0],
        remaining_contact_ids=ordered_contact_ids[1:],
        total_count=len(ordered_contact_ids),
        now=now_iso,
    )
    return BatchStarted(total_count=len(ordered_contact_ids))


# ai: claude-opus-5-5 | 2026-12-12 -- the one definition the listener's request model and callback use too
OutreachOutcome = Literal["sent", "cancelled"]


# ai: claude-opus-5-5 | 2026-12-10 -- claims the step before logging; resumes a claimed step
def outreach_batch_outcome(
    user_id: int,
    finished_contact_id: int,
    outcome: OutreachOutcome,  # ai: claude-opus-5-5 | 2026-12-12
    repos: Repositories,
    now: datetime,
) -> NextBatchStep:
    """Phase 1 (one DB connection, no AI call): claims the outcome for
    finished_contact_id and records it (a real outreach log on "sent", nothing
    persisted on "cancelled" -- matching today's session-only skip semantics
    so a future batch still offers the contact again), then finds the next
    contact in the batch's queue that still exists and renders its template
    draft. A report the batch isn't waiting on (stale, duplicate after the
    step finished, or no active batch) is a no-op. A report for a step already
    claimed but not yet finished recomputes the next step without recording
    the outcome again. The caller personalizes template_draft with AI (if
    use_ai) with no connection open, then calls stage_next_in_batch."""
    now_iso = now.isoformat(timespec="seconds")
    batch = repos["outreach_batches"].claim_outcome(user_id, finished_contact_id, now_iso)
    if batch is not None:
        if outcome == "sent":
            log_outreach_and_clear_draft(user_id, finished_contact_id, "linkedin", now_iso, repos, now_iso)
        else:
            repos["contacts"].clear_outreach_draft(user_id, finished_contact_id)
    else:
        batch = repos["outreach_batches"].get_active(user_id)
        if batch is None or batch.obt_claimed_contact_id != finished_contact_id:
            return NextBatchStep(accepted=False, done=False)

    template = repos["outreach_templates"].get_by_id(user_id, batch.template_id)
    remaining = list(batch.remaining_contact_ids)
    while remaining:
        next_id = remaining.pop(0)
        contact = repos["contacts"].get_by_id(user_id, next_id)
        if contact is None or template is None:
            continue  # the contact (or the batch's template) was deleted mid-run -- skip it
        # ai: claude-sonnet-5-5 | 2026-12-18 -- a batch step is a LinkedIn profile tab; with no
        # URL the extension would open a blank tab and nothing could ever report an outcome
        if not contact.profile_url:
            continue
        candidate_profile = ""
        if batch.use_ai:
            try:
                candidate_profile = get_candidate_profile(user_id, repos)
            except CandidateProfileMissingError:
                pass  # optional context: the AI personalizes from the template alone
        return NextBatchStep(
            accepted=True,
            done=False,
            next_contact=contact,
            template_draft=render_outreach_template(template.body, contact),  # ai: claude-sonnet-5-5 | 2026-12-14
            use_ai=batch.use_ai,
            candidate_profile=candidate_profile,
            remaining_contact_ids=remaining,
            batch_id=batch.id,
        )

    repos["outreach_batches"].delete(user_id)
    return NextBatchStep(accepted=True, done=True)


# ai: claude-opus-5-5 | 2026-12-10 -- stages the draft only once the guarded cursor move succeeds
def stage_next_in_batch(
    user_id: int,
    finished_contact_id: int,
    step: NextBatchStep,
    draft: str,
    repos: Repositories,
    now: datetime,
) -> AdvanceOutcome | None:
    """Phase 2 (a fresh DB connection, after any AI personalization): moves
    the batch's cursor to step.next_contact and stages its draft, both in the
    caller's transaction and the draft only if the move succeeded.
    accepted=False means the step is no longer this call's to finish: a Stop
    deleted the batch, or another delivery of the same report finished it.
    None means the claim still holds but the next contact was deleted since
    phase 1; the caller runs outreach_batch_outcome again, which resumes the
    claimed step and skips that contact."""
    if step.next_contact is None or step.batch_id is None:
        raise ValueError("stage_next_in_batch needs an accepted, unfinished step")
    now_iso = now.isoformat(timespec="seconds")
    next_contact_id = step.next_contact.id  # ai: claude-sonnet-5-5 | 2026-12-14
    batches = repos["outreach_batches"]
    if not batches.finish_advance(
        user_id, step.batch_id, finished_contact_id, next_contact_id, step.remaining_contact_ids or [], now_iso
    ):
        batch = batches.get_active(user_id)
        still_claimed = (
            batch is not None
            and batch.id == step.batch_id
            and batch.obt_claimed_contact_id == finished_contact_id
            and batch.current_contact_id is None
        )
        return None if still_claimed else AdvanceOutcome(accepted=False, done=False)
    repos["contacts"].stage_outreach_draft(user_id, next_contact_id, draft, now_iso)
    return AdvanceOutcome(
        accepted=True,
        done=False,
        next_contact_id=next_contact_id,
        next_full_name=step.next_contact.full_name,
        next_profile_url=step.next_contact.profile_url,
    )


def stop_batch(user_id: int, repos: Repositories, now: datetime) -> bool:
    return repos["outreach_batches"].truncate_remaining_or_delete(user_id, now.isoformat(timespec="seconds"))
