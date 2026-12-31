import hashlib
import json
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

from app.config import settings

T = TypeVar("T")


def cached(
    namespace: str,
    request: dict,
    fetch: Callable[[], T],
) -> T:
    """Return a cached result or fetch and persist a new one."""

    serialized = json.dumps(
        request,
        sort_keys=True,
        ensure_ascii=False,
    )

    key = hashlib.sha256(serialized.encode("utf-8")).hexdigest()

    path = Path(settings.cache_dir) / namespace / f"{key}.json"

    if settings.cache_mode != "live" and path.exists():
        return json.loads(path.read_text(encoding="utf-8"))

    if settings.cache_mode == "replay":
        raise RuntimeError(f"No recording for this {namespace} request")

    value = fetch()

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temp = path.with_suffix(f".{uuid.uuid4().hex}.tmp")

    temp.write_text(
        json.dumps(
            value,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    temp.replace(path)

    return value
