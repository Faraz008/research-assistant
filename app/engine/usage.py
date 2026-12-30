from contextlib import contextmanager
from contextvars import ContextVar

from app.engine.db import connect
from app.engine.errors import BudgetExceeded

current: ContextVar[tuple | None] = ContextVar("current", default=None)


@contextmanager
def task_context(run_id, task_id):
    token = current.set((run_id, task_id))
    try:
        yield
    finally:
        current.reset(token)


def reserve():
    if not current.get():
        return  # week 1 scripts have no run
    with connect() as conn:
        row = conn.execute(
            "UPDATE runs SET calls_used=calls_used+1 WHERE id=%s "
            "AND calls_used < max_calls AND tokens_used < max_tokens RETURNING id",
            (current.get()[0],),
        ).fetchone()
    if not row:
        raise BudgetExceeded("Run budget used up")


def record(provider, tokens_in, tokens_out, latency_ms, outcome):
    if not current.get():
        return
    run_id, task_id = current.get()
    with connect() as conn:
        conn.execute(
            "INSERT INTO llm_calls (run_id, task_id, provider, tokens_in, tokens_out, "
            "latency_ms, outcome) VALUES (%s,%s,%s,%s,%s,%s,%s)",
            (run_id, task_id, provider, tokens_in, tokens_out, latency_ms, outcome),
        )
        conn.execute(
            "UPDATE runs SET tokens_used=tokens_used+%s WHERE id=%s",
            (tokens_in + tokens_out, run_id),
        )
