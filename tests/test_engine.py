import threading
from collections import Counter
from dataclasses import replace

import pytest

from app.engine import store
from app.engine.db import connect
from app.engine.pipeline import STEPS, root_tasks
from app.engine.worker import run_once


class Crash(BaseException):
    """Not an Exception, so the worker cannot catch it: like a killed process."""


def fake_steps(calls, crash=None, broken=None, gaps=()):
    crashed = []

    def make(kind):
        def run(data, deps):
            label = f"read:{data['paper']['title']}" if kind == "read" else kind
            calls[label] += 1

            if label == crash and not crashed:
                crashed.append(1)
                raise Crash()

            if label == broken:
                raise RuntimeError("injected")

            if kind == "plan":
                return {"search_queries": ["q"]}

            if kind == "search":
                return {"papers": [{"title": f"P{i}", "url": f"u{i}"} for i in range(3)]}

            if kind == "critic":
                return {
                    "queries": list(gaps),
                    "gaps": [],
                    "conflicts": [],
                }

            if kind == "gap_search":
                return {"papers": [{"title": "G0", "url": "g0"}]}

            return {"ok": label}

        return run

    return {kind: replace(step, run=make(kind)) for kind, step in STEPS.items()}


def start():
    return store.create_run("q", root_tasks("q"))


def drain(steps, owner="w"):
    while run_once(owner, steps):
        pass


def status(run_id):
    with connect() as conn:
        return conn.execute(
            "SELECT status FROM runs WHERE id=%s",
            (run_id,),
        ).fetchone()["status"]


def expire_leases():
    with connect() as conn:
        conn.execute(
            "UPDATE tasks SET lease_until=now() - interval '1 second' WHERE status='running'"
        )


@pytest.mark.parametrize("point", ["plan", "search", "read:P1", "write"])
def test_crash_only_repeats_the_unfinished_task(db, point):
    calls = Counter()
    steps = fake_steps(calls, crash=point)
    run_id = start()

    with pytest.raises(Crash):
        drain(steps, "a")

    expire_leases()
    drain(steps, "b")

    assert status(run_id) == "done"
    assert calls[point] == 2
    assert all(n == 1 for label, n in calls.items() if label != point)


def test_stale_worker_cannot_save(db):
    start()

    old = store.claim("a", 60)
    expire_leases()
    new = store.claim("b", 60)

    assert store.complete(old, "a", "k-old", {"v": 1}) is False
    assert store.complete(new, "b", "k-new", {"v": 2}) is True


def test_same_question_reuses_results(db):
    calls = Counter()

    start()
    drain(fake_steps(calls))

    before = sum(calls.values())

    second = start()
    drain(fake_steps(calls))

    assert status(second) == "done"
    assert sum(calls.values()) == before


def test_one_failed_read_is_tolerated(db):
    calls = Counter()
    run_id = start()

    drain(fake_steps(calls, broken="read:P1"))

    assert status(run_id) == "done"
    assert calls["read:P1"] == 4


def test_failed_run_can_be_resumed(db):
    calls = Counter()
    run_id = start()

    drain(fake_steps(calls, broken="write"))

    assert status(run_id) == "failed"
    assert store.resume(run_id)

    drain(fake_steps(calls))

    assert status(run_id) == "done"
    assert calls["plan"] == 1


def test_parallel_workers_do_not_duplicate_work(db):
    calls = Counter()
    steps = fake_steps(calls)
    run_id = start()

    def work(name):
        for _ in range(200):
            if status(run_id) != "running":
                return

            if not run_once(name, steps):
                threading.Event().wait(0.02)

    threads = [threading.Thread(target=work, args=(f"w{i}",)) for i in range(3)]

    for t in threads:
        t.start()

    for t in threads:
        t.join()

    assert status(run_id) == "done"
    assert all(n == 1 for n in calls.values())


def test_gap_round_runs_before_write(db):
    calls = Counter()
    run_id = start()

    drain(fake_steps(calls, gaps=["more"]))

    assert status(run_id) == "done"
    assert calls["read:G0"] == 1
    assert list(calls).index("read:G0") < list(calls).index("write")


def test_failed_gap_search_still_writes(db):
    calls = Counter()
    run_id = start()

    drain(fake_steps(calls, gaps=["more"], broken="gap_search"))

    assert status(run_id) == "done"
    assert calls["write"] == 1
