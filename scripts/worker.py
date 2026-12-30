import time
import uuid

from app.engine.worker import run_once

owner = f"worker-{uuid.uuid4().hex[:8]}"
print(owner, "started. Ctrl+C to stop.")
while True:
    if not run_once(owner):
        time.sleep(2)
