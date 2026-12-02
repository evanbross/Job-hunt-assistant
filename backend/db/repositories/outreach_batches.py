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

from typing import Any

from psycopg2.extras import Json

from ..base import _BaseRepo
from ..connection import _row_to_dict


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
    ) -> dict[str, Any]:
        cur = self._execute(
            """
            INSERT INTO outreach_batches
                (user_id, template_id, use_ai, current_contact_id,
                 remaining_contact_ids, total_count, started_at, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (user_id) DO NOTHING
            RETURNING id, user_id, template_id, use_ai, current_contact_id,
                      remaining_contact_ids, total_count, completed_count, started_at, updated_at
            """,
            (
                user_id, template_id, use_ai, current_contact_id,
                Json(remaining_contact_ids), total_count, now, now,
            ),
        )
        row = cur.fetchone()
        if row is None:
            raise DuplicateOutreachBatchError(f"User {user_id} already has an active outreach batch")
        return _row_to_dict(row)

    def get_active(self, user_id: int) -> dict[str, Any] | None:
        cur = self._execute(
            "SELECT id, user_id, template_id, use_ai, current_contact_id,"
            " remaining_contact_ids, total_count, completed_count, started_at, updated_at"
            " FROM outreach_batches WHERE user_id = %s",
            (user_id,),
        )
        row = cur.fetchone()
        return _row_to_dict(row) if row else None

    def set_current(
        self,
        user_id: int,
        expected_current_contact_id: int,
        next_contact_id: int,
        remaining_contact_ids: list[int],
        now: str,
    ) -> bool:
        """Advances to next_contact_id only if the batch is still waiting on
        expected_current_contact_id -- the guard that makes a stale or
        duplicate outcome report (two tabs, a retried call) a safe no-op, and
        that a concurrent Stop (which clears current_contact_id) wins the race
        instead of being silently overwritten."""
        cur = self._execute(
            """
            UPDATE outreach_batches
            SET current_contact_id = %s, remaining_contact_ids = %s,
                completed_count = completed_count + 1, updated_at = %s
            WHERE user_id = %s AND current_contact_id = %s
            RETURNING id
            """,
            (next_contact_id, Json(remaining_contact_ids), now, user_id, expected_current_contact_id),
        )
        return cur.fetchone() is not None

    def delete(self, user_id: int) -> bool:
        cur = self._execute("DELETE FROM outreach_batches WHERE user_id = %s RETURNING id", (user_id,))
        return cur.fetchone() is not None

    def truncate_remaining_or_delete(self, user_id: int, now: str) -> bool:
        """Stop: if a contact is currently open (its tab may still report an
        outcome), empty the remaining queue so advance_batch ends the batch
        once that report lands, without losing or misreporting it. Otherwise
        (the in-flight contact was deleted, nulling current_contact_id via its
        FK) there is nothing left to wait on, so delete outright. Returns
        False only if there was no active batch to stop."""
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
