# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-opus-5-5 | 2026-10-27
import pytest

from backend.db import get_connection
from backend.db.repositories.application_stages import (
    PostgresApplicationStageStatusRepository,
)
from backend.utils.stage_status_normalization import (
    is_terminal_stage_status,
    normalize_stage_status,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Interview 1 - HR Screen", "hr_screen_done"),
        ("HR Screen Scheduled", "hr_screen_scheduled"),
        ("HR Screen Done", "hr_screen_done"),
        ("HR Screen", "hr_screen_done"),
        ("Interview 1", "interview_1"),
        ("Interview 3", "interview_3"),
        ("Code Eval", "code_eval"),
        ("Eval 1", "hr_screen_done"),
        ("eval_2", "interview_1"),
        ("eval_3", "interview_2"),
        ("Eval / Test", "code_eval"),
        ("Need to do Eval", "code_eval"),
    ],
)
def test_stage_labels_normalize_to_catalog_keys(raw: str, expected: str) -> None:
    assert normalize_stage_status(raw) == expected


def test_every_seeded_label_normalizes_to_its_own_key(pg_dsn: str) -> None:
    """The Applications Sheet submits a stage's label, not its key, and the
    routes only accept what normalizes to a catalog key."""
    conn = get_connection(pg_dsn)
    try:
        cur = conn.cursor()
        cur.execute("SELECT key, label FROM application_stage_statuses")
        rows = cur.fetchall()
    finally:
        conn.close()
    assert rows
    for row in rows:
        assert normalize_stage_status(row["label"]) == row["key"]


# ai: claude-sonnet-5 | 2026-12-06
_FAKE_TERMINAL_KEYS = frozenset({"rejected", "ghosted", "job_filled"})


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("rejected", True),
        ("Rejected", True),
        ("employer_rejected", True),  # legacy alias -> rejected
        ("ghosted", True),
        ("job_filled", True),
        ("job_was_filled", True),  # legacy alias -> job_filled
        ("filled", True),
        ("Job Was Filled", True),
        ("applied", False),
        ("interview_1", False),
        ("waiting_call", False),
        ("", False),
        (None, False),
    ],
)
def test_is_terminal_stage_status(raw: object, expected: bool) -> None:
    assert is_terminal_stage_status(raw, _FAKE_TERMINAL_KEYS) is expected


def test_is_terminal_stage_status_uses_the_given_terminal_keys_not_a_hardcoded_set() -> None:
    """terminal_keys is supplied by the caller (from the DB), not baked into
    this function -- it must not fall back to any built-in notion of which
    statuses are terminal."""
    assert is_terminal_stage_status("rejected", frozenset()) is False
    assert is_terminal_stage_status("applied", frozenset({"applied"})) is True


def test_is_terminal_stage_status_matches_the_real_catalogs_is_terminal_flag(pg_dsn: str) -> None:
    """application_stage_statuses.is_terminal is authoritative (schema.py's
    SEED_STAGE_STATUSES); every seeded key must classify the same way through
    is_terminal_stage_status() paired with terminal_keys()."""
    conn = get_connection(pg_dsn)
    try:
        repo = PostgresApplicationStageStatusRepository(conn)
        rows = repo.get_all()
        terminal_keys = repo.terminal_keys()
    finally:
        conn.close()
    assert rows
    for row in rows:
        assert is_terminal_stage_status(row["key"], terminal_keys) == bool(row["is_terminal"])
