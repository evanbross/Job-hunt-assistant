# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

"""Persistence for each user's candidate profile text (the career summary that
feeds fit scoring, cover letters, and pitches)."""

from __future__ import annotations

from backend.rows.candidate_profiles import CandidateProfileRow

from ..base import _BaseRepo

# Every column the row class declares.
_COLUMNS = "content, updated_at"



# ai: claude-sonnet-5 | 2026-09-26
class PostgresCandidateProfileRepository(_BaseRepo):
    def get(self, user_id: int) -> CandidateProfileRow | None:
        cur = self._execute(
            "SELECT content, updated_at FROM candidate_profiles WHERE user_id = %s",
            (user_id,),
        )
        row = cur.fetchone()
        return CandidateProfileRow.from_db(row) if row else None

    def get_for_update(self, user_id: int) -> CandidateProfileRow | None:
        """Like get(), but row-locks the profile until the transaction ends so a
        read-modify-write (e.g. appending a learned rule) can't lose a
        concurrent edit."""
        cur = self._execute(
            "SELECT content, updated_at FROM candidate_profiles WHERE user_id = %s FOR UPDATE",
            (user_id,),
        )
        row = cur.fetchone()
        return CandidateProfileRow.from_db(row) if row else None

    def upsert(self, user_id: int, content: str, updated_at: str) -> None:
        self._execute(
            """
            INSERT INTO candidate_profiles (user_id, content, updated_at)
            VALUES (%s, %s, %s)
            ON CONFLICT (user_id) DO UPDATE
                SET content = EXCLUDED.content, updated_at = EXCLUDED.updated_at
            """,
            (user_id, content, updated_at),
        )
