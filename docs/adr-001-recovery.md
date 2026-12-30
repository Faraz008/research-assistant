# ADR-001: Task Recovery, Idempotency, and Persistent Result Reuse

**Status:** Accepted  
**Date:** 2026-12-30

## 1. Problem

The research assistant executes a multi-step pipeline:

`plan → search → read → write`

Individual steps can take time, call external APIs, or fail because of network problems, provider errors, or worker crashes.

Restarting an entire run after a failure would waste completed work, repeat expensive LLM calls, and make recovery difficult.

The system therefore needs to:

- Persist task state across application restarts.
- Allow workers to recover tasks left unfinished.
- Avoid repeating work when identical inputs have already been processed.
- Re-execute a step when its implementation or prompt changes.

## 2. Why PostgreSQL Is the Queue

PostgreSQL serves as both the persistent task queue and the source of truth for execution state.

Instead of introducing a separate message broker, tasks are stored in the database with statuses such as:

- `ready` – waiting for execution.
- `running` – currently claimed by a worker.
- `done` – successfully completed.
- `failed` – permanently failed.

Workers claim tasks directly from PostgreSQL.

The claim operation uses `FOR UPDATE SKIP LOCKED`, allowing multiple workers to safely claim different tasks without waiting on tasks already locked by other workers.

This keeps task state, dependencies, artifacts, and execution events in one place.

## 3. Leases and Worker Recovery

When a worker claims a task, it receives a time-limited lease.

The current default lease is 60 seconds. A background heartbeat renews it approximately every 20 seconds while the task is executing.

If a worker crashes or stops renewing its lease, another worker can reclaim the task after the lease expires, provided retry limits have not been reached.

The recovery process is:

1. A worker claims a ready task.
2. The task becomes `running` and receives a lease.
3. The worker periodically renews the lease.
4. If the worker disappears, the lease expires.
5. Another worker can claim the task and attempt execution again.

This prevents tasks from remaining permanently stuck in the running state after a worker failure.

## 4. Idempotency Keys and Result Reuse

The system generates a deterministic SHA-256 key for each task in `make_key()`.

The key is based on:

- Task type.
- Step version.
- Configured LLM provider and model identifiers.
- Task input.
- Dependency outputs, when `uses_deps=True`.

Conceptually:

`key = SHA256(type + version + model + input + dependencies)`

Before executing a task, the worker checks PostgreSQL for an artifact with the generated key.

If an artifact exists, its saved output is reused instead of executing the step again.

If no artifact exists, the step executes and its result is persisted.

The `complete()` operation uses `INSERT ... ON CONFLICT DO NOTHING` to avoid inserting duplicate artifacts for the same key.

This makes repeated processing of identical task inputs reuse previously completed results.

### Version-based invalidation

Each pipeline step has a version, defaulting to `"1"`.

When its prompt, schema, or implementation changes in a way that requires fresh results, its version can be incremented.

For example:

`write: version="1" → version="2"`

The changed version produces a different key, forcing that step to execute again while unchanged upstream steps can continue using their existing artifacts.

**Important:** Reuse does not expire automatically. A version change is the mechanism for intentionally invalidating previous results.

## 5. The Remaining Duplicate-Call Case

The system cannot guarantee exactly-once execution of external model calls.

Consider this sequence:

1. A worker claims a task.
2. It sends a request to an LLM provider.
3. The provider successfully generates a response.
4. The worker crashes before saving the result and completing the task in PostgreSQL.
5. The lease expires and another worker reclaims the task.
6. The second worker cannot find a saved artifact, so it calls the provider again.

The model call can therefore happen twice even though the task eventually completes only once in the database.

This is an unavoidable gap between an external API call and a PostgreSQL transaction unless the external provider supports a suitable idempotency mechanism.

The design provides persistent result reuse and recoverable, at-least-once task execution, not exactly-once external side effects.

## 6. Why Not LangGraph or Temporal?

**LangGraph:** The pipeline is a relatively small, predefined dependency graph. The project already has explicit task definitions, dependency handling, and execution logic. Introducing LangGraph would add another orchestration abstraction without solving a requirement that the existing implementation could not handle.

**Temporal:** Temporal provides a more extensive durable workflow orchestration platform, including workflow history and recovery. However, it would introduce another system and operational complexity. PostgreSQL already provides the persistence and concurrency primitives needed for this project's current workflow.

The decision was to implement a small, understandable orchestration layer around PostgreSQL rather than introduce a larger framework prematurely.

## 7. Validation

The implementation was tested using the same research question across multiple runs.

### Test 1: Identical question

The second run reused previously completed results for tasks with identical keys.

### Test 2: Change the write version

The `write` step version was changed from `"1"` to `"2"`.

The subsequent run produced:

| Task | Result |
|---|---|
| plan | Reused |
| search | Reused |
| read:0–read:7 | Reused |
| write | Executed again |

The database event records confirmed that upstream tasks reused their artifacts while the write task generated a new result.

The final run completed successfully with 11 tasks, zero failures, and zero LLM calls.

## 8. Consequences

**Benefits**
- Persistent task state survives worker restarts.
- Expired leases allow unfinished tasks to be recovered.
- Identical inputs reuse previously saved results.
- Step versions provide explicit cache invalidation.
- PostgreSQL avoids the need for a separate queue service.

**Limitations**
- External model calls can repeat in the crash window before database completion.
- Cached results remain available indefinitely unless their keys change or artifacts are otherwise managed.
- PostgreSQL handles the current workload, but a substantially larger workflow system may eventually justify dedicated orchestration infrastructure.

---

**Decision:** Retain PostgreSQL as the task queue and artifact store, use leases for recovery, and use deterministic versioned keys for persistent result reuse.