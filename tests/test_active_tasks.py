# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-opus-5-5 | 2026-11-06
"""backend/active_tasks.py: which run each account last started, shared by processes.

Checked against the in-memory store and the real Redis store (skipped when no Redis is
reachable). The cross-process cases use two registries with their own Redis clients,
which is what a web worker and a Celery worker are."""

from __future__ import annotations

import importlib
import threading
import time
import uuid
from collections.abc import Callable, Iterator

import pytest
import redis

import config
from backend.active_tasks import (
    ActiveRunTask,
    ActiveTasks,
    ActiveTaskStore,
    MemoryActiveTaskStore,
    RedisActiveTaskStore,
    TaskRecord,
    set_active_tasks,
)
from backend.celery_app import celery_app
from tests.redis_doubles import unreachable_redis

_KIND = "career_scan"
_USER = 1


def _redis_client() -> redis.Redis:
    return redis.Redis.from_url(config.REDIS_URL, socket_connect_timeout=1, socket_timeout=1)


@pytest.fixture
def redis_prefix() -> Iterator[str]:
    client = _redis_client()
    try:
        client.ping()
    except (redis.RedisError, OSError):
        pytest.skip("no Redis reachable at REDIS_URL")
    prefix = f"jha:test-task:{uuid.uuid4().hex}"  # never the running app's keys
    yield prefix
    for key in client.scan_iter(f"{prefix}*"):
        client.delete(key)


@pytest.fixture(params=["memory", "redis"])
def make_store(request: pytest.FixtureRequest) -> Callable[[], ActiveTaskStore]:
    """A factory: each call is another "process" looking at the same shared state."""
    if request.param == "memory":
        shared = MemoryActiveTaskStore()
        return lambda: shared
    prefix = request.getfixturevalue("redis_prefix")
    return lambda: RedisActiveTaskStore(_redis_client(), key_prefix=prefix)


class _Celery:
    """Task states as Celery's result backend would report them, and which tasks'
    workers have since died (backend/task_liveness.py)."""

    def __init__(self) -> None:
        self.states: dict[str, str] = {}
        self.dispatched: list[str] = []
        self.dead_workers: set[str] = set()  # ai: claude-opus-5-5 | 2026-11-17

    def state(self, task_id: str) -> str:
        return self.states.get(task_id, "PENDING")

    def worker_alive(self, task_id: str) -> bool:
        return task_id not in self.dead_workers

    def dispatch(self, state: str = "STARTED") -> str:
        task_id = f"task-{len(self.dispatched) + 1}"
        self.states[task_id] = state
        self.dispatched.append(task_id)
        return task_id


def test_nothing_recorded_dispatches(make_store: Callable[[], ActiveTaskStore]) -> None:
    celery = _Celery()
    tasks = ActiveTasks(make_store(), celery.state, celery.worker_alive)

    task_id = tasks.submit_unless_running(_KIND, _USER, celery.dispatch)

    assert task_id == "task-1"
    record = tasks.latest(_KIND, _USER)
    assert record is not None and record.task_id == "task-1"


def test_a_running_task_started_by_another_process_blocks_a_second(
    make_store: Callable[[], ActiveTaskStore],
) -> None:
    celery = _Celery()
    web_worker = ActiveTasks(make_store(), celery.state, celery.worker_alive)
    celery_worker = ActiveTasks(make_store(), celery.state, celery.worker_alive)
    web_worker.submit_unless_running(_KIND, _USER, celery.dispatch)

    assert celery_worker.submit_unless_running(_KIND, _USER, celery.dispatch) is None
    assert celery.dispatched == ["task-1"]


def test_a_finished_task_does_not_block(make_store: Callable[[], ActiveTaskStore]) -> None:
    celery = _Celery()
    tasks = ActiveTasks(make_store(), celery.state, celery.worker_alive)
    tasks.submit_unless_running(_KIND, _USER, celery.dispatch)
    celery.states["task-1"] = "SUCCESS"

    assert tasks.submit_unless_running(_KIND, _USER, celery.dispatch) == "task-2"


# ai: claude-opus-5-5 | 2026-11-17
@pytest.mark.parametrize("state", ["STARTED", "PROGRESS", "RETRY"])
def test_a_run_whose_worker_died_does_not_block(
    make_store: Callable[[], ActiveTaskStore], state: str
) -> None:
    """A worker killed mid-run never stores a final state; the run it held must not
    block the next one for the day that stale state lives."""
    celery = _Celery()
    tasks = ActiveTasks(make_store(), celery.state, celery.worker_alive)
    tasks.submit_unless_running(_KIND, _USER, lambda: celery.dispatch(state))
    celery.dead_workers.add("task-1")

    assert tasks.submit_unless_running(_KIND, _USER, celery.dispatch) == "task-2"


# ai: claude-opus-5-5 | 2026-11-17
def test_a_queued_run_blocks_before_any_worker_has_it(
    make_store: Callable[[], ActiveTaskStore],
) -> None:
    """Freshly queued (PENDING within the pickup grace) no worker has recorded taking
    it yet, so liveness says nothing about it."""
    celery = _Celery()
    tasks = ActiveTasks(make_store(), celery.state, celery.worker_alive)
    tasks.submit_unless_running(_KIND, _USER, lambda: celery.dispatch("PENDING"))
    celery.dead_workers.add("task-1")

    assert tasks.submit_unless_running(_KIND, _USER, celery.dispatch) is None


def test_runs_are_tracked_per_account_and_per_kind(make_store: Callable[[], ActiveTaskStore]) -> None:
    celery = _Celery()
    tasks = ActiveTasks(make_store(), celery.state, celery.worker_alive)
    tasks.submit_unless_running(_KIND, _USER, celery.dispatch)

    assert tasks.submit_unless_running(_KIND, _USER + 1, celery.dispatch) == "task-2"
    assert tasks.submit_unless_running("jd_health_check", _USER, celery.dispatch) == "task-3"


# ai: claude-opus-5-5 | 2026-12-10 -- the pickup window is now 15 minutes, not 30 s
def test_an_unclaimed_run_is_running_only_within_the_pickup_timeout(
    make_store: Callable[[], ActiveTaskStore],
) -> None:
    """PENDING is both "queued, not picked up yet" and "lost before any worker took
    it"; the submit time (wall clock, since it crosses processes) tells them apart."""
    celery = _Celery()
    store = make_store()
    tasks = ActiveTasks(store, celery.state, celery.worker_alive)

    store.set(_KIND, _USER, TaskRecord(task_id="queued", submitted_at=time.time()))
    assert tasks.submit_unless_running(_KIND, _USER, celery.dispatch) is None

    store.set(_KIND, _USER, TaskRecord(task_id="expired", submitted_at=time.time() - 3600))
    assert tasks.submit_unless_running(_KIND, _USER, celery.dispatch) == "task-1"


def test_two_processes_racing_dispatch_exactly_once(make_store: Callable[[], ActiveTaskStore]) -> None:
    celery = _Celery()
    gate = threading.Barrier(4)
    results: list[str | None] = []
    lock = threading.Lock()

    def slow_dispatch() -> str:
        time.sleep(0.05)  # widen the window a check-then-dispatch race would need
        return celery.dispatch()

    def submit() -> None:
        tasks = ActiveTasks(make_store(), celery.state, celery.worker_alive)
        gate.wait()
        task_id = tasks.submit_unless_running(_KIND, _USER, slow_dispatch)
        with lock:
            results.append(task_id)

    threads = [threading.Thread(target=submit) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)

    assert len(celery.dispatched) == 1
    assert sorted(results, key=str) == sorted([*celery.dispatched, None, None, None], key=str)


def test_redis_records_expire(redis_prefix: str) -> None:
    client = _redis_client()
    RedisActiveTaskStore(client, key_prefix=redis_prefix).set(
        _KIND, _USER, TaskRecord(task_id="t", submitted_at=time.time())
    )

    ttl = client.ttl(f"{redis_prefix}:{_KIND}:{_USER}")

    assert 0 < ttl <= 24 * 3600


def test_an_unreachable_redis_raises_instead_of_dispatching_unchecked() -> None:
    celery = _Celery()
    dead = unreachable_redis()
    tasks = ActiveTasks(RedisActiveTaskStore(dead), celery.state, celery.worker_alive)

    with pytest.raises(redis.RedisError):
        tasks.submit_unless_running(_KIND, _USER, celery.dispatch)
    assert celery.dispatched == []


# ai: claude-opus-5-5 | 2026-12-10
# Review 2026-12-09 #5: the old 30-second pickup grace let a second submission in
# while the first still sat in a busy queue, and both later ran.
def test_a_run_queued_behind_busy_workers_still_blocks_a_second(
    make_store: Callable[[], ActiveTaskStore],
) -> None:
    celery = _Celery()
    store = make_store()
    tasks = ActiveTasks(store, celery.state, celery.worker_alive)
    store.set(_KIND, _USER, TaskRecord(task_id="queued", submitted_at=time.time() - 5 * 60))

    assert tasks.submit_unless_running(_KIND, _USER, celery.dispatch) is None
    assert tasks.claim(_KIND, _USER, "queued") is True  # picked up at last, still the owner


def test_a_lost_run_is_replaced_and_cannot_run_if_it_resurfaces(
    make_store: Callable[[], ActiveTaskStore],
) -> None:
    celery = _Celery()
    store = make_store()
    tasks = ActiveTasks(store, celery.state, celery.worker_alive)
    store.set(_KIND, _USER, TaskRecord(task_id="lost", submitted_at=time.time() - 20 * 60))

    assert tasks.submit_unless_running(_KIND, _USER, celery.dispatch) == "task-1"
    assert tasks.claim(_KIND, _USER, "lost") is False  # the broker delivered it after all
    assert tasks.claim(_KIND, _USER, "task-1") is True
    record = tasks.latest(_KIND, _USER)
    assert record is not None and record.task_id == "task-1" and record.claimed_at is not None


def test_a_claimed_run_blocks_until_it_finishes(make_store: Callable[[], ActiveTaskStore]) -> None:
    celery = _Celery()
    tasks = ActiveTasks(make_store(), celery.state, celery.worker_alive)
    tasks.submit_unless_running(_KIND, _USER, lambda: celery.dispatch("PENDING"))
    assert tasks.claim(_KIND, _USER, "task-1") is True
    celery.states["task-1"] = "PROGRESS"

    assert tasks.submit_unless_running(_KIND, _USER, celery.dispatch) is None
    celery.states["task-1"] = "SUCCESS"
    assert tasks.submit_unless_running(_KIND, _USER, celery.dispatch) == "task-2"


def test_a_claim_with_no_record_takes_a_fresh_one(make_store: Callable[[], ActiveTaskStore]) -> None:
    celery = _Celery()
    tasks = ActiveTasks(make_store(), celery.state, celery.worker_alive)

    assert tasks.claim(_KIND, _USER, "untracked") is True
    assert tasks.submit_unless_running(_KIND, _USER, celery.dispatch) is None  # it is running now


def test_a_record_written_before_claims_existed_still_reads(redis_prefix: str) -> None:
    client = _redis_client()
    client.set(f"{redis_prefix}:{_KIND}:{_USER}", '{"task_id": "old", "submitted_at": 1.0}')

    record = RedisActiveTaskStore(client, key_prefix=redis_prefix).get(_KIND, _USER)

    assert record == TaskRecord(task_id="old", submitted_at=1.0, claimed_at=None)


_ran: list[int] = []


@celery_app.task(bind=True, base=ActiveRunTask, active_task_kind=_KIND, name="tests.active_run_probe")
def _probe_task(self, user_id: int) -> str:
    _ran.append(user_id)
    return "worked"


@pytest.fixture
def worker_store() -> Iterator[MemoryActiveTaskStore]:
    """The store the process-wide registry (what ActiveRunTask claims through) uses."""
    celery = _Celery()
    store = MemoryActiveTaskStore()
    set_active_tasks(ActiveTasks(store, celery.state, celery.worker_alive))
    _ran.clear()
    yield store
    set_active_tasks(None)


def _run_as_worker(task_id: str, user_id: int) -> object:
    """Call the task the way a worker does: not eager, with its own task id."""
    _probe_task.push_request(id=task_id, is_eager=False)
    try:
        return _probe_task(user_id)
    finally:
        _probe_task.pop_request()


def test_a_replaced_task_skips_its_body_when_a_worker_runs_it(worker_store: MemoryActiveTaskStore) -> None:
    # "old" waited past the pickup timeout and a new submission replaced it.
    worker_store.set(_KIND, _USER, TaskRecord(task_id="new", submitted_at=time.time()))

    assert _run_as_worker("old", _USER) is None
    assert _run_as_worker("new", _USER) == "worked"
    assert _ran == [_USER]


_GUARDED_TASKS = [
    ("routes.applications", "run_req_closed_scan_task", "CLOSED_REQ_SCAN_TASK_KIND"),
    ("routes.board_search", "run_board_search_task", "BOARD_SEARCH_TASK_KIND"),
    ("routes.career_sites", "run_career_site_scan_task", "CAREER_SCAN_TASK_KIND"),
    ("routes.fit", "run_re_evaluate_task", "RE_EVALUATE_TASK_KIND"),
    ("routes.jd_health_check", "run_jd_health_check_task", "JD_HEALTH_CHECK_TASK_KIND"),
    ("routes.jobs", "run_wttj_repair_task", "WTTJ_REPAIR_TASK_KIND"),
    ("routes.jobs", "run_rescan_broken_imports_task", "RESCAN_IMPORTS_TASK_KIND"),
    ("routes.jobs", "run_import_repair_task", "IMPORT_REPAIR_TASK_KIND"),
    ("routes.lead_suggestions", "run_lead_suggestion_check_task", "LEAD_SUGGESTION_CHECK_TASK_KIND"),
    ("routes.scan", "run_scan_task", "SCAN_TASK_KIND"),
]


@pytest.mark.parametrize(("module_name", "task_name", "kind_name"), _GUARDED_TASKS)
def test_each_guarded_task_claims_the_kind_its_route_submits(
    module_name: str, task_name: str, kind_name: str
) -> None:
    module = importlib.import_module(module_name)
    task = getattr(module, task_name)

    assert isinstance(task, ActiveRunTask)
    assert task.active_task_kind == getattr(module, kind_name)
