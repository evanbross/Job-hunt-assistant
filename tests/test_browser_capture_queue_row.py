# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5-5 | 2026-12-13
"""The browser_capture_queue row classes against the real table: the full row has
every column and only those, a non-Optional field exactly where the column is
NOT NULL, and each query hands back its class with the keys its consumers (the
browser extension among them) read."""

from __future__ import annotations

import dataclasses

from backend.db import CaptureQueueOrigin, open_repositories
from backend.db.row_level_security import set_current_user
from backend.rows.browser_capture_queue import (
    CaptureQueueLookup,
    CaptureQueueRef,
    CaptureQueueRow,
    ClaimedCapture,
)
from tests.schema_columns import is_optional, table_columns

_FIELDS = {field.name: field for field in dataclasses.fields(CaptureQueueRow)}


def test_capture_queue_row_has_a_field_for_every_column_and_no_other(pg_dsn: str) -> None:
    assert set(_FIELDS) == set(table_columns(pg_dsn, "browser_capture_queue"))


def test_capture_queue_fields_are_optional_exactly_where_the_column_is_nullable(pg_dsn: str) -> None:
    columns = table_columns(pg_dsn, "browser_capture_queue")
    mismatched = {
        f"{row_class.__name__}.{field.name}": str(field.type)
        for row_class in (CaptureQueueRef, ClaimedCapture, CaptureQueueLookup, CaptureQueueRow)
        for field in dataclasses.fields(row_class)
        if is_optional(field) != columns[field.name]
    }
    assert mismatched == {}


def test_repository_returns_capture_queue_rows(pg_dsn: str) -> None:
    repos = open_repositories(pg_dsn)
    try:
        account = repos["user_accounts"].create_pending(
            "capture-queue-row@example.com", "seed-capture-queue-row@example.com", "2099-01-01"
        )
        assert account is not None
        user_id = account.id
        set_current_user(repos["conn"].cursor(), user_id)
        queue = repos["browser_capture_queue"]
        url = "https://example.com/jobs/1"
        item_id = queue.enqueue(user_id, url, "Example", origin=CaptureQueueOrigin.MANUAL)

        lookup = queue.find_latest_for_url(user_id, url)
        assert isinstance(lookup, CaptureQueueLookup)
        assert (lookup.id, lookup.origin) == (item_id, "manual")

        (claimed,) = queue.claim_pending(user_id)
        assert isinstance(claimed, ClaimedCapture)
        # The extension's /queue payload: these keys, no more and no fewer.
        assert claimed.to_json() == {
            "id": item_id,
            "url": url,
            "site_name": "Example",
            "purpose": "import",
            "job_id": None,
            "source_id": None,
            "origin": "manual",
            "retry_count": 0,
        }

        failed = queue.mark_failed_if_current(user_id, item_id, claimed.retry_count, "gave up")
        assert failed == CaptureQueueRef(id=item_id, source_id=None)

        retried = queue.retry(user_id, item_id)
        assert isinstance(retried, CaptureQueueRow)
        assert retried.status == "pending"
        assert set(retried.to_json()) == set(_FIELDS)
        assert queue.get_all(user_id) == [retried]
    finally:
        repos["conn"].close()
