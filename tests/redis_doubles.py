# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-opus-5-5 | 2026-11-12
"""A Redis client that can never connect, for tests of behaviour during an outage."""

from __future__ import annotations

import logging

import redis

from backend.security.redis_tls import fail_fast_retry

logger = logging.getLogger(__name__)


# ai: claude-opus-5-5 | 2026-11-12
def unreachable_redis() -> redis.Redis:
    """A client pointed at a closed port, with the app's own retry policy.

    Using fail_fast_retry() (what app_redis_client() applies) keeps these tests
    exercising production's retry behaviour, and keeps each call to ~0.4 s instead
    of redis-py's default ~10 s of retries with backoff."""
    return redis.Redis(
        host="127.0.0.1",
        port=1,
        socket_connect_timeout=0.2,
        socket_timeout=0.2,
        retry=fail_fast_retry(),
    )


# ai: claude-sonnet-5-5 | 2026-12-19
def delete_test_keys(client: redis.Redis, pattern: str) -> None:
    """Best-effort teardown for a test's own Redis keys. The client's short socket timeout
    can expire while a loaded machine or a slow disk stalls the shared dev Redis; failing a
    test that already passed over that would only hide the real results. Every pattern names
    one test's keys (a per-test uuid) and the stores expire their keys, so a miss leaks
    nothing that lasts."""
    try:
        for key in client.scan_iter(match=pattern):
            client.delete(key)
    except (redis.RedisError, OSError) as exc:
        logger.warning("Could not remove the test's Redis keys %r: %s", pattern, exc)
