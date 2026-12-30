import random

from psycopg.types.json import Jsonb

from app.engine.db import connect

BACKOFF_BASE = 5.0


def _event(conn, run_id, task_id, kind, detail=""):
    conn.execute(
        "INSERT INTO events (run_id, task_id, type, detail) VALUES (%s,%s,%s,%s)",
        (run_id, task_id, kind, detail[:500]),
    )


def _insert(conn, run_id, specs):
    for s in specs:
        conn.execute(
            "INSERT INTO tasks (run_id, name, type, input) VALUES (%s,%s,%s,%s) "
            "ON CONFLICT DO NOTHING",
            (run_id, s["name"], s["type"], Jsonb(s["input"])),
        )
    for s in specs:
        conn.execute(
            "INSERT INTO task_deps SELECT t.id, d.id FROM tasks t, tasks d "
            "WHERE t.run_id=%s AND d.run_id=%s AND t.name=%s AND d.name = ANY(%s) "
            "ON CONFLICT DO NOTHING",
            (run_id, run_id, s["name"], s["deps"]),
        )


def _unblock(conn, run_id):
    conn.execute(
        "UPDATE tasks t SET status='ready' WHERE t.run_id=%s AND t.status='blocked' "
        "AND NOT EXISTS (SELECT 1 FROM task_deps x JOIN tasks d ON d.id=x.depends_on "
        "WHERE x.task_id=t.id AND d.status NOT IN ('done','failed'))",
        (run_id,),
    )


def _finish(conn, run_id):
    conn.execute(
        "UPDATE runs SET status='done' WHERE id=%s AND status='running' AND NOT EXISTS "
        "(SELECT 1 FROM tasks WHERE run_id=%s AND status NOT IN ('done','failed'))",
        (run_id, run_id),
    )


def _lock_run(conn, run_id):
    conn.execute("SELECT id FROM runs WHERE id=%s FOR UPDATE", (run_id,))


def _owns(conn, task, owner):
    return conn.execute(
        "SELECT 1 FROM tasks WHERE id=%s AND status='running' AND lease_owner=%s "
        "AND attempts=%s FOR UPDATE",
        (task["id"], owner, task["attempts"]),
    ).fetchone()


def create_run(question, specs):
    with connect() as conn:
        run_id = conn.execute(
            "INSERT INTO runs (question) VALUES (%s) RETURNING id", (question,)
        ).fetchone()["id"]
        _insert(conn, run_id, specs)
        _unblock(conn, run_id)
    return run_id


def claim(owner, lease_seconds):
    with connect() as conn:
        task = conn.execute(
            """
            WITH picked AS (
              SELECT t.id FROM tasks t JOIN runs r ON r.id = t.run_id
              WHERE r.status = 'running' AND (
                (t.status = 'ready' AND t.available_at <= now()) OR
                (t.status = 'running' AND t.lease_until < now()
                 AND t.attempts < t.max_attempts))
              ORDER BY t.id LIMIT 1
              FOR UPDATE OF t SKIP LOCKED
            )
            UPDATE tasks SET status='running', lease_owner=%s, attempts=attempts+1,
              lease_until=now() + make_interval(secs => %s)
            FROM picked WHERE tasks.id = picked.id
            RETURNING tasks.*
            """,
            (owner, lease_seconds),
        ).fetchone()
        if task:
            _event(conn, task["run_id"], task["id"], "claimed", owner)
    return task


def heartbeat(task, owner, lease_seconds):
    with connect() as conn:
        conn.execute(
            "UPDATE tasks SET lease_until=now() + make_interval(secs => %s) "
            "WHERE id=%s AND lease_owner=%s AND attempts=%s AND status='running'",
            (lease_seconds, task["id"], owner, task["attempts"]),
        )


def dep_outputs(task_id):
    with connect() as conn:
        rows = conn.execute(
            "SELECT d.name, a.output FROM task_deps x "
            "JOIN tasks d ON d.id=x.depends_on JOIN artifacts a ON a.key=d.artifact_key "
            "WHERE x.task_id=%s AND d.status='done'",
            (task_id,),
        ).fetchall()
    return {r["name"]: r["output"] for r in rows}


def find_artifact(key):
    with connect() as conn:
        row = conn.execute("SELECT output FROM artifacts WHERE key=%s", (key,)).fetchone()
    return row["output"] if row else None


def complete(task, owner, key, output, expand=None, reused=False):
    run_id = task["run_id"]
    with connect() as conn:
        _lock_run(conn, run_id)
        if not _owns(conn, task, owner):
            return False
        conn.execute(
            "INSERT INTO artifacts (key, output) VALUES (%s,%s) ON CONFLICT DO NOTHING",
            (key, Jsonb(output)),
        )
        saved = conn.execute("SELECT output FROM artifacts WHERE key=%s", (key,)).fetchone()
        conn.execute(
            "UPDATE tasks SET status='done', artifact_key=%s, error=NULL, "
            "lease_owner=NULL, lease_until=NULL WHERE id=%s",
            (key, task["id"]),
        )
        if expand:
            _insert(conn, run_id, expand(task["input"], saved["output"]))
        _unblock(conn, run_id)
        _finish(conn, run_id)
        _event(conn, run_id, task["id"], "reused" if reused else "done", task["name"])
    return True


def fail(task, owner, error, permanent, optional):
    run_id = task["run_id"]
    with connect() as conn:
        _lock_run(conn, run_id)
        if not _owns(conn, task, owner):
            return False
        retry = not permanent and task["attempts"] < task["max_attempts"]
        delay = min(300, BACKOFF_BASE * 2 ** task["attempts"]) * random.uniform(0.5, 1.5)
        conn.execute(
            "UPDATE tasks SET status=%s, error=%s, lease_owner=NULL, lease_until=NULL, "
            "available_at=now() + make_interval(secs => %s) WHERE id=%s",
            ("ready" if retry else "failed", error[:500], delay, task["id"]),
        )
        _event(conn, run_id, task["id"], "retry" if retry else "failed", error)
        if not retry and not optional:
            conn.execute(
                "UPDATE runs SET status='failed' WHERE id=%s AND status='running'", (run_id,)
            )
        elif not retry:
            _unblock(conn, run_id)
            _finish(conn, run_id)
    return True


def expired_for_good():
    with connect() as conn:
        return conn.execute(
            "SELECT * FROM tasks WHERE status='running' AND lease_until < now() "
            "AND attempts >= max_attempts"
        ).fetchall()


def resume(run_id, extra_calls=0):
    with connect() as conn:
        _lock_run(conn, run_id)
        row = conn.execute(
            "UPDATE runs SET status='running', max_calls=max_calls+%s, "
            "max_tokens=max_tokens+%s WHERE id=%s AND status IN ('failed','cancelled') "
            "RETURNING id",
            (extra_calls, extra_calls * 5000, run_id),
        ).fetchone()
        if row:
            conn.execute(
                "UPDATE tasks SET status='blocked', attempts=0, error=NULL "
                "WHERE run_id=%s AND status IN ('failed','ready')",
                (run_id,),
            )
            _unblock(conn, run_id)
            _finish(conn, run_id)
    return bool(row)


def cancel(run_id):
    with connect() as conn:
        conn.execute(
            "UPDATE runs SET status='cancelled' WHERE id=%s AND status='running'", (run_id,)
        )
