# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-opus-5-5 | 2026-11-06
"""Which background task of a given kind each account last started, shared by every
process.

A "Run now" button in a web worker and a scheduled tick in a Celery worker must agree
on whether a run is already going, or they start two. A module-level dict only answers
that for the process it lives in, so the record lives in Redis instead, keyed
`jha:task:<kind>:<user_id>`, and the check-then-dispatch runs under a Redis lock so two
processes can't both see "nothing running" and both dispatch.

ai: claude-opus-5-5 | 2026-11-17 -- a stored STARTED/PROGRESS state only counts while
the worker that took the task is alive (backend/task_liveness.py): a worker killed
mid-task never writes a final state, which used to block new runs for a day.

ai: claude-opus-5-5 | 2026-12-10 -- each run claims its record when it starts
(ActiveRunTask), under the same lock. A queued run can't be told from a lost one
by Celery state alone (both read PENDING), so a never-claimed record counts as
running until _PICKUP_TIMEOUT_SECONDS passes; after that a new submission may
replace it. If the replaced run is picked up later after all, its claim finds
another task id recorded and it exits without doing any work, so queue delay
can never let two runs of a kind work for one account at once.

Errors reaching Redis are logged and re-raised: the caller decides what the user sees.
(Dispatching without the check is exactly the double run this exists to prevent, and
Celery's broker is the same Redis, so the dispatch would fail anyway.)
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, replace
from typing import Any, Protocol, cast

import redis
from celery import Task
from celery.result import AsyncResult

from backend.celery_app import celery_app
from backend.security.redis_tls import app_redis_client
from backend.task_liveness import get_worker_liveness

logger = logging.getLogger(__name__)

# Long enough to outlive any run (Celery keeps results for a day, celery_app.py); a
# record older than that has no result left to say whether it is running anyway.
_RECORD_TTL_SECONDS = 24 * 3600
# The lock covers reading the record and the dispatch: usually milliseconds, but a
# dispatch may clear old results first (routes/scan.py's rescan-all). The expiry
# only matters when a process dies holding the lock, so err long: a lock that
# expired mid-dispatch would let a second run in.
_LOCK_TIMEOUT_SECONDS = 120
_LOCK_WAIT_SECONDS = 10
# ai: claude-opus-5-5 | 2026-12-10
# How long a submitted run may wait in the queue, unclaimed, before it counts as lost
# (the broker dropped it, or Redis was flushed) and a new submission may replace it.
# Long enough to ride out a busy worker; replacing early is safe anyway (the old
# run exits on its claim), it just sends the user's run to the back of the queue.
_PICKUP_TIMEOUT_SECONDS = 15 * 60
_TERMINAL_STATES = frozenset({"SUCCESS", "FAILURE", "REVOKED"})
_ACTIVE_STATES = frozenset({"STARTED", "PROGRESS", "RETRY"})


@dataclass(frozen=True)
class TaskRecord:
    task_id: str
    submitted_at: float  # time.time(): comparable across processes, unlike monotonic
    claimed_at: float | None = None  # ai: claude-opus-5-5 | 2026-12-10 -- set when a worker starts it


class ActiveTaskStore(Protocol):
    def get(self, kind: str, user_id: int) -> TaskRecord | None: ...

    def set(self, kind: str, user_id: int, record: TaskRecord) -> None: ...

    def lock(self, kind: str, user_id: int) -> AbstractContextManager[object]: ...


class MemoryActiveTaskStore:
    """One process only: tests, and nothing else."""

    def __init__(self) -> None:
        self._records: dict[tuple[str, int], TaskRecord] = {}
        self._locks: dict[tuple[str, int], threading.Lock] = {}
        self._guard = threading.Lock()

    def get(self, kind: str, user_id: int) -> TaskRecord | None:
        return self._records.get((kind, user_id))

    def set(self, kind: str, user_id: int, record: TaskRecord) -> None:
        self._records[(kind, user_id)] = record

    def lock(self, kind: str, user_id: int) -> AbstractContextManager[object]:
        with self._guard:
            return self._locks.setdefault((kind, user_id), threading.Lock())


class RedisActiveTaskStore:
    def __init__(self, client: redis.Redis, key_prefix: str = "jha:task") -> None:
        self._client = client
        self._prefix = key_prefix

    def _key(self, kind: str, user_id: int) -> str:
        return f"{self._prefix}:{kind}:{user_id}"

    def get(self, kind: str, user_id: int) -> TaskRecord | None:
        # ai: claude-opus-5-5 | 2026-12-12 -- redis-py types every reply as ResponseT (sync or awaitable); this sync client, decode_responses off, returns bytes
        raw = cast(bytes | None, self._client.get(self._key(kind, user_id)))
        if raw is None:
            return None
        data = json.loads(raw)
        claimed_at = data.get("claimed_at")  # absent in records written before 2026-12-10
        return TaskRecord(
            task_id=str(data["task_id"]),
            submitted_at=float(data["submitted_at"]),
            claimed_at=float(claimed_at) if claimed_at is not None else None,
        )

    def set(self, kind: str, user_id: int, record: TaskRecord) -> None:
        payload = json.dumps(
            {"task_id": record.task_id, "submitted_at": record.submitted_at, "claimed_at": record.claimed_at}
        )
        self._client.set(self._key(kind, user_id), payload, ex=_RECORD_TTL_SECONDS)

    def lock(self, kind: str, user_id: int) -> AbstractContextManager[object]:
        return self._client.lock(
            f"{self._key(kind, user_id)}:lock",
            timeout=_LOCK_TIMEOUT_SECONDS,
            blocking_timeout=_LOCK_WAIT_SECONDS,
        )


def _celery_state(task_id: str) -> str:
    return AsyncResult(task_id, app=celery_app).state


# ai: claude-opus-5-5 | 2026-11-17
def _worker_still_running(task_id: str) -> bool:
    return get_worker_liveness().run_is_alive(task_id)


class ActiveTasks:
    def __init__(
        self,
        store: ActiveTaskStore,
        task_state: Callable[[str], str] = _celery_state,
        worker_alive: Callable[[str], bool] = _worker_still_running,  # ai: claude-opus-5-5 | 2026-11-17
    ) -> None:
        self._store = store
        self._task_state = task_state
        self._worker_alive = worker_alive

    def latest(self, kind: str, user_id: int) -> TaskRecord | None:
        """The last task of this kind the account started, running or not."""
        with self._logged(kind, user_id):
            return self._store.get(kind, user_id)

    # ai: claude-opus-5-5 | 2026-12-10 -- a queued run is told from a lost one by its claim
    def is_running(self, record: TaskRecord, state: str | None = None) -> bool:
        """Whether *record*'s task is still going, or still waiting to start. Pass
        *state* when the caller has already read it (a status route reading the
        task's progress anyway)."""
        current_state = self._task_state(record.task_id) if state is None else state
        if current_state in _TERMINAL_STATES:
            return False
        if record.claimed_at is not None or current_state in _ACTIVE_STATES:
            # Started: only while the worker that took it is alive
            # (backend/task_liveness.py); a killed one never writes a final state.
            return self._worker_alive(record.task_id)
        # PENDING and never claimed: queued behind other work, or lost.
        return time.time() - record.submitted_at < _PICKUP_TIMEOUT_SECONDS

    def submit_unless_running(
        self, kind: str, user_id: int, dispatch: Callable[[], str]
    ) -> str | None:
        """Call *dispatch* (which queues the task and returns its id) unless a task of
        this kind is already running for the account. Returns the new id, or None."""
        with self._logged(kind, user_id), self._store.lock(kind, user_id):
            existing = self._store.get(kind, user_id)
            if existing is not None and self.is_running(existing):
                return None
            task_id = dispatch()
            self._store.set(kind, user_id, TaskRecord(task_id=task_id, submitted_at=time.time()))
            return task_id

    # ai: claude-opus-5-5 | 2026-12-10
    def claim(self, kind: str, user_id: int, task_id: str) -> bool:
        """Called by the task itself as it starts (ActiveRunTask). True if *task_id*
        is the run recorded for this kind and account, now marked as started. False
        if a newer submission replaced it while it waited, in which case the
        caller must not do the work. Runs under the submission lock, so a claim
        can't interleave with a replacement. Waits for a submission still holding
        the lock, which is how a task picked up instantly sees its own record.
        No record at all (expired, or the task was queued some other way) means
        nothing else is tracked as running, so the run claims a fresh one."""
        with self._logged(kind, user_id), self._store.lock(kind, user_id):
            existing = self._store.get(kind, user_id)
            now = time.time()
            if existing is None:
                self._store.set(kind, user_id, TaskRecord(task_id=task_id, submitted_at=now, claimed_at=now))
                return True
            if existing.task_id != task_id:
                return False
            self._store.set(kind, user_id, replace(existing, claimed_at=now))
            return True

    @staticmethod
    @contextmanager
    def _logged(kind: str, user_id: int) -> Iterator[None]:
        try:
            yield
        except (redis.RedisError, OSError) as exc:
            logger.warning("Active-task registry unavailable (%s, user %s): %s", kind, user_id, exc)
            raise


_active_tasks: ActiveTasks | None = None
_lock = threading.Lock()


# ai: claude-opus-5-5 | 2026-12-10
class ActiveRunTask(Task):
    """Base for a task started through ActiveTasks.submit_unless_running. Declare
    the kind on the decorator, which Celery copies onto the task class:

        @celery_app.task(bind=True, base=ActiveRunTask, active_task_kind=SCAN_TASK_KIND)
        def run_scan_task(self, user_id: int, ...) -> dict: ...

    The task's first argument must be the account's user_id. Before the body runs,
    the task claims its record; a run that was replaced while it waited in the
    queue returns None instead of working alongside its replacement. Eager calls
    (tests) skip the claim: they run inside submit_unless_running's lock, before
    the record exists."""

    active_task_kind: str = ""

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        if not self.request.is_eager and self.request.id:
            user_id = kwargs["user_id"] if "user_id" in kwargs else args[0]
            if not get_active_tasks().claim(self.active_task_kind, int(user_id), self.request.id):
                logger.info(
                    "Skipping %s task %s for user %s: a newer run replaced it while it was queued",
                    self.active_task_kind, self.request.id, user_id,
                )
                return None
        return super().__call__(*args, **kwargs)


def get_active_tasks() -> ActiveTasks:
    global _active_tasks
    with _lock:
        if _active_tasks is None:
            client = app_redis_client(socket_timeout=2, socket_connect_timeout=2)
            _active_tasks = ActiveTasks(RedisActiveTaskStore(client))
        return _active_tasks


def set_active_tasks(active_tasks: ActiveTasks | None) -> None:
    global _active_tasks
    with _lock:
        _active_tasks = active_tasks
