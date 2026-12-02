# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

"""backend/contacts/outreach_batches.py and PostgresOutreachBatchRepository
against a real database: starting/advancing/stopping an auto-send batch never
clicks LinkedIn's own Send button (see browser-extension/linkedin-outreach.js)
-- these only cover the server-side bookkeeping once the extension reports
that the user sent or cancelled a message."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from backend.contacts.outreach_batches import (
    outreach_batch_outcome,
    stage_next_in_batch,
    start_batch,
    stop_batch,
)
from backend.db import (
    DuplicateOutreachBatchError,
    PostgresContactRepository,
    PostgresOutreachBatchRepository,
    PostgresOutreachTemplateRepository,
    PostgresUserAccountRepository,
    get_connection,
)
from backend.db.repositories.interactions import PostgresInteractionRepository
from backend.db.row_level_security import set_current_user

_NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
_NOW_ISO = _NOW.isoformat(timespec="seconds")


def _setup(pg_dsn: str, names: list[str]) -> tuple[object, int, dict[str, int], dict[str, object]]:
    conn = get_connection(pg_dsn)
    user_id = PostgresUserAccountRepository(conn).create_pending(
        "owner@example.com", "seed-owner", "2099-01-01"
    )["id"]
    set_current_user(conn.cursor(), user_id)
    contacts = PostgresContactRepository(conn)
    contacts.sync_import(
        user_id,
        [
            {
                "dedup_key": f"https://www.linkedin.com/in/{name.lower().replace(' ', '-')}",
                "full_name": name,
                "company_raw": "Acme",
                "company_normalized": "acme",
                "position": "Engineer",
                "normalized_title": "engineer",
                "profile_url": f"https://www.linkedin.com/in/{name.lower().replace(' ', '-')}",
                "connected_on": None,
                "imported_at": _NOW_ISO,
            }
            for name in names
        ],
    )
    ids = {c["full_name"]: c["id"] for c in contacts.get_all(user_id)}
    repos = {
        "contacts": contacts,
        "outreach_batches": PostgresOutreachBatchRepository(conn),
        "outreach_templates": PostgresOutreachTemplateRepository(conn),
        "interactions": PostgresInteractionRepository(conn),
    }
    return conn, user_id, ids, repos


def _start(repos: dict, user_id: int, ids: dict[str, int], order: list[str], use_ai: bool = False) -> dict:
    template = repos["outreach_templates"].insert(user_id, "General", "Hi {first_name}", _NOW_ISO)
    first = ids[order[0]]
    repos["contacts"].stage_outreach_draft(user_id, first, "Hi there", _NOW_ISO)
    start_batch(user_id, [ids[n] for n in order], template["id"], use_ai, repos, _NOW)
    return template


def test_start_batch_raises_when_one_is_already_active(pg_dsn: str) -> None:
    conn, user_id, ids, repos = _setup(pg_dsn, ["Jane Doe", "Bob Roe"])
    try:
        _start(repos, user_id, ids, ["Jane Doe", "Bob Roe"])
        conn.commit()

        with pytest.raises(DuplicateOutreachBatchError):
            start_batch(user_id, [ids["Bob Roe"]], 1, False, repos, _NOW)
    finally:
        conn.close()


def test_outcome_sent_logs_outreach_and_stages_the_next_contact(pg_dsn: str) -> None:
    conn, user_id, ids, repos = _setup(pg_dsn, ["Jane Doe", "Bob Roe"])
    try:
        _start(repos, user_id, ids, ["Jane Doe", "Bob Roe"])
        conn.commit()

        step = outreach_batch_outcome(user_id, ids["Jane Doe"], "sent", repos, _NOW)
        assert step.accepted is True
        assert step.done is False
        assert step.next_contact["id"] == ids["Bob Roe"]
        assert step.template_draft == "Hi Bob"
        assert step.use_ai is False

        result = stage_next_in_batch(
            user_id, ids["Jane Doe"], step.next_contact, step.template_draft, step.remaining_contact_ids, repos, _NOW
        )
        conn.commit()
        assert result.accepted is True
        assert result.next_contact_id == ids["Bob Roe"]

        # Jane's message was actually logged and her staged draft cleared;
        # Bob's draft is now staged for the extension to claim/paste.
        sent = repos["interactions"].list_for_contact(user_id, ids["Jane Doe"])
        assert [(i["channel"], i["direction"], i["kind"]) for i in sent] == [("linkedin", "outbound", "message")]
        jane = repos["contacts"].get_by_id(user_id, ids["Jane Doe"])
        assert jane["outreach_draft"] is None
        bob = repos["contacts"].get_by_id(user_id, ids["Bob Roe"])
        assert bob["outreach_draft"] == "Hi Bob"

        active = repos["outreach_batches"].get_active(user_id)
        assert (active["current_contact_id"], active["completed_count"]) == (ids["Bob Roe"], 1)
    finally:
        conn.close()


def test_outcome_cancelled_does_not_log_outreach(pg_dsn: str) -> None:
    conn, user_id, ids, repos = _setup(pg_dsn, ["Jane Doe", "Bob Roe"])
    try:
        _start(repos, user_id, ids, ["Jane Doe", "Bob Roe"])
        conn.commit()

        step = outreach_batch_outcome(user_id, ids["Jane Doe"], "cancelled", repos, _NOW)
        stage_next_in_batch(
            user_id, ids["Jane Doe"], step.next_contact, step.template_draft, step.remaining_contact_ids, repos, _NOW
        )
        conn.commit()

        assert repos["interactions"].list_for_contact(user_id, ids["Jane Doe"]) == []
        jane = repos["contacts"].get_by_id(user_id, ids["Jane Doe"])
        assert jane["outreach_draft"] is None  # draft cleared even though nothing was sent
    finally:
        conn.close()


def test_a_stale_or_duplicate_report_is_a_no_op(pg_dsn: str) -> None:
    conn, user_id, ids, repos = _setup(pg_dsn, ["Jane Doe", "Bob Roe"])
    try:
        _start(repos, user_id, ids, ["Jane Doe", "Bob Roe"])
        conn.commit()

        # Bob isn't the batch's current contact (Jane is) -- a report naming
        # him is stale/duplicate, not the real current step.
        step = outreach_batch_outcome(user_id, ids["Bob Roe"], "sent", repos, _NOW)
        assert step.accepted is False
        assert repos["interactions"].list_for_contact(user_id, ids["Bob Roe"]) == []
        # The batch is untouched -- still waiting on Jane.
        assert repos["outreach_batches"].get_active(user_id)["current_contact_id"] == ids["Jane Doe"]
    finally:
        conn.close()


def test_batch_finishes_after_the_last_contact(pg_dsn: str) -> None:
    conn, user_id, ids, repos = _setup(pg_dsn, ["Jane Doe"])
    try:
        _start(repos, user_id, ids, ["Jane Doe"])
        conn.commit()

        step = outreach_batch_outcome(user_id, ids["Jane Doe"], "sent", repos, _NOW)
        conn.commit()

        assert (step.accepted, step.done, step.next_contact) == (True, True, None)
        assert repos["outreach_batches"].get_active(user_id) is None
    finally:
        conn.close()


def test_a_contact_deleted_mid_batch_is_skipped(pg_dsn: str) -> None:
    conn, user_id, ids, repos = _setup(pg_dsn, ["Jane Doe", "Bob Roe", "Cy Noe"])
    try:
        _start(repos, user_id, ids, ["Jane Doe", "Bob Roe", "Cy Noe"])
        conn.commit()
        # Bob is deleted after being queued but before his turn comes up.
        conn.cursor().execute("DELETE FROM contacts WHERE id = %s", (ids["Bob Roe"],))
        conn.commit()

        step = outreach_batch_outcome(user_id, ids["Jane Doe"], "sent", repos, _NOW)

        assert step.accepted is True
        assert step.next_contact["id"] == ids["Cy Noe"]  # Bob silently skipped
        assert step.remaining_contact_ids == []
    finally:
        conn.close()


def test_stop_truncates_the_queue_but_lets_the_open_contact_still_report(pg_dsn: str) -> None:
    conn, user_id, ids, repos = _setup(pg_dsn, ["Jane Doe", "Bob Roe"])
    try:
        _start(repos, user_id, ids, ["Jane Doe", "Bob Roe"])
        conn.commit()

        assert stop_batch(user_id, repos, _NOW) is True
        conn.commit()

        # Jane's tab is still open; reporting her outcome must still work and
        # must end the batch (nothing was left queued behind her).
        step = outreach_batch_outcome(user_id, ids["Jane Doe"], "sent", repos, _NOW + timedelta(seconds=5))
        conn.commit()
        assert (step.accepted, step.done) == (True, True)
        assert repos["outreach_batches"].get_active(user_id) is None
    finally:
        conn.close()


def test_stop_with_no_active_batch_returns_false(pg_dsn: str) -> None:
    conn, user_id, _ids, repos = _setup(pg_dsn, ["Jane Doe"])
    try:
        assert stop_batch(user_id, repos, _NOW) is False
    finally:
        conn.close()


# ai: claude-sonnet-5 | 2026-12-01
def test_batches_are_scoped_to_their_owner(pg_dsn: str) -> None:
    conn, user_id, ids, repos = _setup(pg_dsn, ["Jane Doe", "Bob Roe"])
    try:
        _start(repos, user_id, ids, ["Jane Doe", "Bob Roe"])
        conn.commit()

        other_id = PostgresUserAccountRepository(conn).create_pending(
            "other@example.com", "seed-other", "2099-01-01"
        )["id"]
        set_current_user(conn.cursor(), other_id)
        assert repos["outreach_batches"].get_active(other_id) is None
        assert stop_batch(other_id, repos, _NOW) is False
    finally:
        conn.close()
