# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

from __future__ import annotations

from datetime import UTC, datetime

from backend.leads.gmail_recruiter_messages import (
    SKIP_GROUP,
    SKIP_NO_SENDER,
    SKIP_STARTED_BY_YOU,
    LabeledMessage,
    labeled_message_from_gmail,
    scan_labeled_messages,
    suggestion_ref,
)

OWNER = "pat@example.com"


def _msg(thread_id: str, from_address: str, sent_at: str, text: str = "hi", subject: str = "", from_name: str = "") -> LabeledMessage:
    return LabeledMessage(
        message_id=f"{thread_id}-{sent_at}",
        thread_id=thread_id,
        sent_at=datetime.fromisoformat(sent_at).replace(tzinfo=UTC),
        from_address=from_address,
        from_name=from_name,
        subject=subject,
        text=text,
    )


def test_recruiter_thread_becomes_one_candidate() -> None:
    scan = scan_labeled_messages(
        [_msg("t1", "rita@agency.com", "2026-12-01T09:00:00", "Open to a Staff role?", from_name="Rita Recruiter")],
        OWNER,
    )

    assert len(scan.candidates) == 1
    candidate = scan.candidates[0]
    assert candidate.ref == suggestion_ref("rita@agency.com")
    assert candidate.counterpart_name == "Rita Recruiter"
    assert candidate.counterpart_profile_url is None
    assert candidate.messages[0].from_owner is False
    assert not scan.skipped


def test_two_threads_from_the_same_sender_merge_into_one_candidate() -> None:
    scan = scan_labeled_messages(
        [
            _msg("t1", "rita@agency.com", "2026-12-01T09:00:00", "Staff role?"),
            _msg("t2", "rita@agency.com", "2026-12-02T09:00:00", "Following up"),
        ],
        OWNER,
    )

    assert len(scan.candidates) == 1
    candidate = scan.candidates[0]
    assert set(candidate.conversation_ids) == {"t1", "t2"}
    assert len(candidate.messages) == 2


def test_thread_started_by_owner_is_skipped() -> None:
    scan = scan_labeled_messages(
        [
            _msg("t1", OWNER, "2026-12-01T09:00:00", "Checking in on your opening"),
            _msg("t1", "rita@agency.com", "2026-12-01T10:00:00", "Sure, let's talk"),
        ],
        OWNER,
    )

    assert scan.candidates == []
    assert scan.skipped[SKIP_STARTED_BY_YOU] == 1


def test_thread_with_two_outside_senders_is_skipped_as_group() -> None:
    scan = scan_labeled_messages(
        [
            _msg("t1", "rita@agency.com", "2026-12-01T09:00:00", "We're hiring"),
            _msg("t1", "sam@agency.com", "2026-12-01T10:00:00", "Adding my colleague"),
        ],
        OWNER,
    )

    assert scan.candidates == []
    assert scan.skipped[SKIP_GROUP] == 1


def test_thread_with_no_sender_is_skipped() -> None:
    scan = scan_labeled_messages(
        [_msg("t1", "", "2026-12-01T09:00:00", "undecipherable")],
        OWNER,
    )

    assert scan.candidates == []
    assert scan.skipped[SKIP_NO_SENDER] == 1


def test_candidate_title_is_the_most_recent_subject() -> None:
    scan = scan_labeled_messages(
        [
            _msg("t1", "rita@agency.com", "2026-12-01T09:00:00", "hi", subject="Staff role"),
            _msg("t1", "rita@agency.com", "2026-12-02T09:00:00", "bump", subject=""),
        ],
        OWNER,
    )

    assert scan.candidates[0].title == "Staff role"


def test_message_refs_are_the_gmail_message_id_directly() -> None:
    scan = scan_labeled_messages(
        [_msg("t1", "rita@agency.com", "2026-12-01T09:00:00", "hi")],
        OWNER,
    )

    assert scan.candidates[0].messages[0].external_ref == "t1-2026-12-01T09:00:00"


def test_labeled_message_from_gmail_parses_header_and_epoch_date() -> None:
    message = labeled_message_from_gmail(
        message_id="m1",
        thread_id="t1",
        internal_date_ms="1764590400000",  # 2025-12-01T08:00:00Z
        sender_header="Rita Recruiter <rita@agency.com>",
        subject="Staff role",
        body_text="  Open to a chat?  ",
    )

    assert message.from_address == "rita@agency.com"
    assert message.from_name == "Rita Recruiter"
    assert message.text == "Open to a chat?"
    assert message.sent_at.tzinfo is UTC
