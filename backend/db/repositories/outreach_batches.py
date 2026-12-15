# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

"""One in-progress LinkedIn auto-send batch per user (Contacts tab's outreach
queue) -- see backend/contacts/outreach_batches.py for the logic that uses this.
One row per user (UNIQUE(user_id) on the table), so starting a second batch
while one is active is a conflict, not a second row."""

from __future__ import annotations

from psycopg2.extras import Json

from backend.rows.outreach_batches import OutreachBatchRow

from ..base import _BaseRepo

# ai: claude-opus-5-5 | 2026-12-10
_COLUMNS = (
    "id, user_id, template_id, use_ai, current_contact_id, remaining_contact_ids,"
    " obt_claimed_contact_id, total_count, completed_count, started_at, updated_at"
)


# ai: claude-sonnet-5 | 2026-12-01
class DuplicateOutreachBatchError(Exception):
    """Raised by start() when this user already has an active batch."""


# ai: claude-sonnet-5 | 2026-12-01
class PostgresOutreachBatchRepository(_BaseRepo):
    def start(
        self,
        user_id: int,
        template_id: int,
        use_ai: bool,
        current_contact_id: int,
        remaining_contact_ids: list[int],
        total_count: int,
        now: str,
    ) -> OutreachBatchRow:
        cur = self._execute(
            f"""
            INSERT INTO outreach_batches
                (user_id, template_id, use_ai, current_contact_id,
                 remaining_contact_ids, total_count, started_at, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (user_id) DO NOTHING
            RETURNING {_COLUMNS}
            """,
            (
                user_id, template_id, use_ai, current_contact_id,
                Json(remaining_contact_ids), total_count, now, now,
            ),
        )
        row = cur.fetchone()
        if row is None:
            raise DuplicateOutreachBatchError(f"User {user_id} already has an active outreach batch")
        return OutreachBatchRow.from_db(row)

    def get_active(self, user_id: int) -> OutreachBatchRow | None:
        cur = self._execute(f"SELECT {_COLUMNS} FROM outreach_batches WHERE user_id = %s", (user_id,))
        row = cur.fetchone()
        return OutreachBatchRow.from_db(row) if row else None

    # ai: claude-opus-5-5 | 2026-12-10
    def claim_outcome(self, user_id: int, finished_contact_id: int, now: str) -> OutreachBatchRow | None:
        """Claims the outcome report for finished_contact_id, the step the batch
        is waiting on, and returns the batch as it now stands. The single
        conditional UPDATE is the claim: of two reports for the same step (a
        retried call, two tabs), only one matches current_contact_id, so only
        one goes on to log a sent message. The row then holds the claim in
        obt_claimed_contact_id with current_contact_id NULL until
        finish_advance() stages the next contact. None if no batch is waiting
        on that contact."""
        cur = self._execute(
            f"""
            UPDATE outreach_batches
            SET obt_claimed_contact_id = current_contact_id, current_contact_id = NULL,
                completed_count = completed_count + 1, updated_at = %s
            WHERE user_id = %s AND current_contact_id = %s
            RETURNING {_COLUMNS}
            """,
            (now, user_id, finished_contact_id),
        )
        row = cur.fetchone()
        return OutreachBatchRow.from_db(row) if row else None

    # ai: claude-opus-5-5 | 2026-12-10
    def finish_advance(
        self,
        user_id: int,
        batch_id: int,
        claimed_contact_id: int,
        next_contact_id: int,
        remaining_contact_ids: list[int],
        now: str,
    ) -> bool:
        """Moves the batch on to next_contact_id, only if it is still the same
        batch and still holds the claim for claimed_contact_id. False if a Stop
        deleted the batch since the claim, another delivery of the same report
        already finished the step, or next_contact_id no longer exists (deleted
        since the caller looked it up)."""
        cur = self._execute(
            """
            UPDATE outreach_batches b
            SET current_contact_id = %s, obt_claimed_contact_id = NULL,
                remaining_contact_ids = %s, updated_at = %s
            WHERE b.id = %s AND b.user_id = %s
              AND b.obt_claimed_contact_id = %s AND b.current_contact_id IS NULL
              AND EXISTS (SELECT 1 FROM contacts c WHERE c.id = %s AND c.user_id = b.user_id)
            RETURNING b.id
            """,
            (
                next_contact_id, Json(remaining_contact_ids), now,
                batch_id, user_id, claimed_contact_id, next_contact_id,
            ),
        )
        return cur.fetchone() is not None

    def delete(self, user_id: int) -> bool:
        cur = self._execute("DELETE FROM outreach_batches WHERE user_id = %s RETURNING id", (user_id,))
        return cur.fetchone() is not None

    def truncate_remaining_or_delete(self, user_id: int, now: str) -> bool:
        """Stop: if a contact is currently open (its tab may still report an
        outcome), empty the remaining queue so the batch ends once that report
        lands, without losing or misreporting it. Otherwise there is nothing
        left to wait on, so delete outright: either the open contact was
        deleted (its FK nulled current_contact_id), or an outcome is claimed
        and the next contact not yet staged (claim_outcome() nulled it), and
        deleting the row is what makes that step's finish_advance() fail, so
        no next tab opens. Returns False only if there was no active batch to
        stop."""  # ai: claude-opus-5-5 | 2026-12-10
        cur = self._execute(
            "UPDATE outreach_batches SET remaining_contact_ids = '[]'::jsonb, updated_at = %s"
            " WHERE user_id = %s AND current_contact_id IS NOT NULL RETURNING id",
            (now, user_id),
        )
        if cur.fetchone() is not None:
            return True
        cur = self._execute(
            "DELETE FROM outreach_batches WHERE user_id = %s AND current_contact_id IS NULL RETURNING id",
            (user_id,),
        )
        return cur.fetchone() is not None
