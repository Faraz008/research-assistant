import hashlib
import json
import threading
from contextlib import contextmanager

import httpx

from app.config import settings
from app.engine import store, usage
from app.engine.errors import is_permanent
from app.engine.pipeline import STEPS


def make_key(task, step, deps):
    data = {
        "type": task["type"],
        "version": step.version,
        "model": [
            settings.llm_provider,
            settings.gemini_model,
            settings.groq_model,
        ],
        "input": task["input"],
        "deps": deps if step.uses_deps else None,
    }

    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


@contextmanager
def heartbeat(task, owner, lease):
    stop = threading.Event()

    def beat():
        while not stop.wait(lease / 3):
            try:
                store.heartbeat(task, owner, lease)
            except (OSError, TimeoutError) as error:
                print("Heartbeat failed:", type(error).__name__)

    thread = threading.Thread(target=beat, daemon=True)
    thread.start()

    try:
        yield
    finally:
        stop.set()
        thread.join()


def run_once(owner, steps=STEPS, lease=60):
    for dead in store.expired_for_good():
        store.fail(
            dead,
            dead["lease_owner"],
            "Lease expired too often",
            True,
            steps[dead["type"]].optional,
        )

    task = store.claim(owner, lease)

    if not task:
        return False

    step = steps[task["type"]]

    print(f"run {task['run_id']}: {task['name']} (attempt {task['attempts']})")

    with heartbeat(task, owner, lease):
        try:
            deps = store.dep_outputs(task["id"])

            key = make_key(task, step, deps)

            output = store.find_artifact(key)

            reused = output is not None

            if not reused:
                with usage.task_context(
                    task["run_id"],
                    task["id"],
                ):
                    output = step.run(task["input"], deps)

            store.complete(
                task,
                owner,
                key,
                output,
                step.expand,
                reused,
            )

        except (
            OSError,
            TimeoutError,
            ValueError,
            RuntimeError,
            httpx.HTTPError,
        ) as error:
            message = f"{type(error).__name__}: {error}"

            print("  failed:", message[:200])

            store.fail(
                task,
                owner,
                message,
                is_permanent(error),
                step.optional,
            )

    return True
