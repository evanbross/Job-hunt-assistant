# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

"""Groups Gmail messages carrying the user's recruiter label into suggested-lead
candidates (recruiter lead tracking, phase 3: "you apply a Recruiter label in
Gmail, and the app reads that label"). Pure: no network, no database --
routes/lead_suggestions.py fetches the messages via GmailClient and this module
only groups them.

Reuses linkedin_messages.py's SuggestionCandidate/ExportMessage shape so
lead_suggestions.py's storage code (contacts_verdict, _store_candidate) works
unchanged for either source -- only the source/channel tags and how a
candidate's ref and messages are built differ. A Gmail message id is already a
stable, unique identity (unlike LinkedIn's export, which carries none), so a
message's external_ref is just its Gmail id; no hash is needed.

Grouping mirrors linkedin_messages.scan_export: one candidate per sender email
address, across every thread they appear in. A thread the owner started, or one
with more than one distinct non-owner sender, is too ambiguous to attribute and
is skipped -- the same one-to-one assumption LinkedIn's importer makes."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parseaddr

from backend.leads.linkedin_messages import (
    MAX_MESSAGE_CHARS,
    SUGGESTION_REF_PREFIX,
    ExportMessage,
    SuggestionCandidate,
)

# ai: claude-sonnet-5 | 2026-12-04
# lead_suggestions.source for these rows.
SUGGESTION_SOURCE = "gmail_recruiter_label"
# interactions.source of a message logged on an accepted person's timeline, and
# the channel it's logged under -- both already valid per backend/db/schema.py.
LOGGED_MESSAGE_SOURCE = "gmail"
CHANNEL = "email"

# Why a thread was not a candidate, as reported back to the user.
SKIP_STARTED_BY_YOU = "started_by_you"
SKIP_GROUP = "group"
SKIP_NO_SENDER = "no_sender"


# ai: claude-sonnet-5 | 2026-12-04
@dataclass(frozen=True)
class LabeledMessage:
    """One fetched Gmail message carrying the recruiter label."""

    message_id: str
    thread_id: str
    sent_at: datetime  # UTC
    from_address: str  # lowercased
    from_name: str
    subject: str
    text: str


def labeled_message_from_gmail(
    *, message_id: str, thread_id: str, internal_date_ms: str, sender_header: str, subject: str, body_text: str
) -> LabeledMessage:
    """Build a LabeledMessage from a Gmail message's raw pieces: its id and
    thread id, internalDate (epoch milliseconds, as the Gmail API returns it),
    and the "From" header, subject and body GmailClient.extract_text already
    pulled out."""
    display_name, address = parseaddr(sender_header)
    sent_at = datetime.fromtimestamp(int(internal_date_ms) / 1000, tz=UTC).replace(microsecond=0)
    return LabeledMessage(
        message_id=message_id,
        thread_id=thread_id,
        sent_at=sent_at,
        from_address=address.strip().lower(),
        from_name=display_name.strip(),
        subject=subject.strip(),
        text=body_text.strip()[:MAX_MESSAGE_CHARS],
    )


# ai: claude-sonnet-5 | 2026-12-04
_REF_PREFIX = f"{SUGGESTION_REF_PREFIX}email:"


def suggestion_ref(email_address: str) -> str:
    """A suggestion's key: the person, by email address, not any one thread."""
    return f"{_REF_PREFIX}{email_address.strip().lower()}"


def address_from_ref(ref: str) -> str:
    """The email address a suggestion_ref() was built from."""
    return ref.removeprefix(_REF_PREFIX)


@dataclass
class LabelScan:
    candidates: list[SuggestionCandidate]
    message_count: int
    thread_count: int
    skipped: Counter[str] = field(default_factory=Counter)


# ai: claude-sonnet-5 | 2026-12-04
def scan_labeled_messages(messages: list[LabeledMessage], owner_email: str) -> LabelScan:
    """Group labeled messages into one candidate per sender, keeping only
    threads someone else started one-to-one."""
    owner = owner_email.strip().lower()
    threads: dict[str, list[LabeledMessage]] = defaultdict(list)
    for message in messages:
        threads[message.thread_id].append(message)

    scan = LabelScan(candidates=[], message_count=len(messages), thread_count=len(threads))
    by_person: dict[str, list[LabeledMessage]] = defaultdict(list)
    for thread_messages in threads.values():
        thread_messages.sort(key=lambda m: m.sent_at)
        first = thread_messages[0]
        others = {m.from_address for m in thread_messages if m.from_address != owner}
        if first.from_address == owner:
            scan.skipped[SKIP_STARTED_BY_YOU] += 1
        elif not first.from_address:
            scan.skipped[SKIP_NO_SENDER] += 1
        elif len(others) != 1:
            scan.skipped[SKIP_GROUP] += 1
        else:
            by_person[next(iter(others))].extend(thread_messages)

    scan.candidates = [_candidate(address, msgs, owner) for address, msgs in by_person.items()]
    scan.candidates.sort(key=lambda c: c.last_message_at, reverse=True)
    return scan


def _candidate(address: str, messages: list[LabeledMessage], owner: str) -> SuggestionCandidate:
    messages = sorted(messages, key=lambda m: m.sent_at)
    inbound = [m for m in messages if m.from_address != owner]
    latest_inbound = max(inbound, key=lambda m: m.sent_at) if inbound else messages[-1]
    export_messages = tuple(
        ExportMessage(
            external_ref=m.message_id,
            sent_at=m.sent_at.isoformat(),
            sender_name=m.from_name,
            from_owner=m.from_address == owner,
            subject=m.subject,
            text=m.text,
        )
        for m in messages
    )
    return SuggestionCandidate(
        ref=suggestion_ref(address),
        title=next((m.subject for m in reversed(messages) if m.subject), ""),
        counterpart_name=latest_inbound.from_name.strip() or address,
        counterpart_profile_url=None,
        conversation_ids=tuple(dict.fromkeys(m.thread_id for m in messages)),
        messages=export_messages,
    )
