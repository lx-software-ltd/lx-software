"""Instagram two-step publish: wait until the container is ready.

Meta returns a creation id from ``POST /{ig-user}/media`` before it has
fetched the image. ``media_publish`` in that window is Graph 9007 /
2207027 ("Media ID is not available"). Calendar posts and
``meta_propose_story`` share this helper so both wait for
``status_code=FINISHED``.
"""

from __future__ import annotations

import time
from typing import Any

import board_deadline
import board_meta

POLL_SECONDS = 2.0
# Leave room for the last ``media_publish`` Graph call inside the 25s slow op.
PUBLISH_RESERVE_SECONDS = 4.0
MAX_WAIT_WHEN_UNBOUND_SECONDS = 18.0
_NOT_READY_MARKERS = ("2207027", "9007", "not ready", "not available")


def _not_ready(exc: board_meta.MetaError) -> bool:
    text = str(exc).lower()
    return any(marker in text for marker in _NOT_READY_MARKERS)


def wait_ig_container(creation_id: str) -> None:
    """Poll until FINISHED, or until the op must spend its last seconds publishing."""
    unbound_until = time.monotonic() + MAX_WAIT_WHEN_UNBOUND_SECONDS
    while True:
        try:
            data = board_meta.graph("GET", creation_id, params={"fields": "status_code"})
        except board_meta.MetaError:
            data = {}
        status = str(data.get("status_code") or "").upper()
        if status == "FINISHED" or not status:
            return
        if status in {"ERROR", "EXPIRED"}:
            raise board_meta.MetaError(f"Instagram container {status.lower()}")
        left = board_deadline.seconds_left()
        if left is None:
            if time.monotonic() >= unbound_until:
                return
            nap = POLL_SECONDS
        else:
            if left <= PUBLISH_RESERVE_SECONDS:
                return
            nap = min(POLL_SECONDS, max(0.0, left - PUBLISH_RESERVE_SECONDS))
        time.sleep(nap)


def publish_ig_container(ig_user_id: str, body: dict[str, Any]) -> str:
    """Create a container, wait until it is ready, then publish it. Returns the media id."""
    created = board_meta.graph("POST", f"{ig_user_id}/media", body=body)
    creation_id = str(created.get("id") or "")
    if not creation_id:
        raise board_meta.MetaError("Instagram did not return a creation id")
    wait_ig_container(creation_id)
    last_error: board_meta.MetaError | None = None
    for attempt in range(3):
        try:
            published = board_meta.graph("POST", f"{ig_user_id}/media_publish", body={"creation_id": creation_id})
            return str(published.get("id") or "")
        except board_meta.MetaError as exc:
            last_error = exc
            if not _not_ready(exc) or attempt == 2:
                raise
            time.sleep(POLL_SECONDS)
            wait_ig_container(creation_id)
    raise last_error or board_meta.MetaError("Instagram media_publish failed")
