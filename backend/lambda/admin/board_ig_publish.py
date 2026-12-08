"""Instagram two-step publish: wait until the container is ready.

Meta returns a creation id from ``POST /{ig-user}/media`` before it has
fetched the image. ``media_publish`` in that window is Graph 9007 /
2207027 ("Media ID is not available"). Calendar posts and stories share
this helper. A retry does not start once the op deadline has passed, so
the worker cannot post after the tool runner has already given up.
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from typing import Any

import board_deadline
import board_meta

POLL_SECONDS = 2.0
# Leave room for one ``media_publish`` inside the slow op budget.
PUBLISH_RESERVE_SECONDS = 4.0
# Callers with no deadline (tests, a direct call) stop after this many polls.
# Counted once per publish, including retries, so a stuck container cannot
# spin for 18 real seconds on every attempt when ``sleep`` is mocked.
MAX_UNBOUND_POLLS = 9
# Instagram's own limit. The calendar allows fewer: see board_content_render.SLIDES_MAX.
CAROUSEL_MAX = 10
CAROUSEL_OUT_OF_TIME = "Instagram carousel stopped before publishing: out of time"
# After its pictures a carousel still makes its own container, waits on it and
# publishes: two calls and a status read where a single post has one call.
CAROUSEL_RESERVE_SECONDS = 9.0
AMBIGUOUS = "ambiguous"
AMBIGUOUS_ERROR = "Instagram may already have this post"
_UNCERTAIN_STATUSES = ("failed", "scheduled", "creative", "drafted")
_NOT_READY_CODE = 9007
_NOT_READY_SUBCODE = 2207027


class _PollBudget:
    def __init__(self) -> None:
        self.used = 0


def _not_ready(exc: board_meta.MetaError) -> bool:
    return exc.code == _NOT_READY_CODE and exc.subcode == _NOT_READY_SUBCODE


def _past_deadline() -> bool:
    left = board_deadline.seconds_left()
    return left is not None and left <= 0


def _stop_for_reserve() -> bool:
    left = board_deadline.seconds_left()
    return left is not None and left <= PUBLISH_RESERVE_SECONDS


def _carousel_out_of_time() -> bool:
    left = board_deadline.seconds_left()
    return left is not None and left <= CAROUSEL_RESERVE_SECONDS


def _can_retry() -> bool:
    left = board_deadline.seconds_left()
    return left is None or left > PUBLISH_RESERVE_SECONDS


def _sleep_for_another_poll(budget: _PollBudget) -> bool:
    """Return False when another status poll would miss the publish window."""
    if _stop_for_reserve() or _past_deadline():
        return False
    left = board_deadline.seconds_left()
    if left is None:
        if budget.used >= MAX_UNBOUND_POLLS:
            return False
        budget.used += 1
        time.sleep(POLL_SECONDS)
        return True
    time.sleep(min(POLL_SECONDS, max(0.0, left - PUBLISH_RESERVE_SECONDS)))
    return True


def wait_ig_container(creation_id: str, budget: _PollBudget | None = None) -> None:
    """Poll until FINISHED, or until the op must spend its last seconds publishing.

    ``PUBLISHED`` and ``ERROR`` / ``EXPIRED`` raise. A failed status read is
    retried until the same budget; it does not publish early.
    """
    polls = budget or _PollBudget()
    while True:
        if board_deadline.seconds_left() is None and polls.used >= MAX_UNBOUND_POLLS:
            return
        if _stop_for_reserve():
            return
        try:
            data = board_meta.graph("GET", creation_id, params={"fields": "status_code,status"})
        except board_meta.MetaError:
            if not _sleep_for_another_poll(polls):
                return
            continue
        status = str(data.get("status_code") or "").upper()
        if status == "PUBLISHED":
            raise board_meta.MetaError("Instagram container already published")
        if status in {"ERROR", "EXPIRED"}:
            reason = str(data.get("status") or "").strip()
            detail = f": {reason}" if reason else ""
            raise board_meta.MetaError(f"Instagram container {status.lower()}{detail}")
        if status == "FINISHED" or not status:
            return
        if not _sleep_for_another_poll(polls):
            return


def _publish_once(ig_user_id: str, creation_id: str) -> str:
    if _past_deadline():
        raise board_meta.MetaError("Instagram publish stopped before media_publish")
    published = board_meta.graph("POST", f"{ig_user_id}/media_publish", body={"creation_id": creation_id})
    return str(published.get("id") or "")


def _publish_when_ready(ig_user_id: str, creation_id: str, budget: _PollBudget) -> str:
    wait_ig_container(creation_id, budget)
    last_error: board_meta.MetaError | None = None
    for attempt in range(3):
        try:
            return _publish_once(ig_user_id, creation_id)
        except board_meta.MetaError as exc:
            last_error = exc
            if not _not_ready(exc) or attempt == 2 or not _can_retry():
                raise
            if not _sleep_for_another_poll(budget):
                raise
            wait_ig_container(creation_id, budget)
    raise last_error or board_meta.MetaError("Instagram media_publish failed")


def _create(ig_user_id: str, body: dict[str, Any]) -> str:
    created = board_meta.graph("POST", f"{ig_user_id}/media", body=body)
    creation_id = str(created.get("id") or "")
    if not creation_id:
        raise board_meta.MetaError("Instagram did not return a creation id")
    return creation_id


def publish_ig_container(ig_user_id: str, body: dict[str, Any]) -> str:
    """Create a container, wait until it is ready, then publish it. Returns the media id."""
    return _publish_when_ready(ig_user_id, _create(ig_user_id, body), _PollBudget())


def publish_ig_carousel(ig_user_id: str, image_urls: list[str], caption: str) -> str:
    """One post of several pictures: a container per picture, one for the set, then publish.

    Only the last call makes a post. When the op runs out of time on the way,
    this raises and Instagram is left with unused containers, which expire.
    """
    if not 2 <= len(image_urls) <= CAROUSEL_MAX:
        raise board_meta.MetaError(f"an Instagram carousel takes 2 to {CAROUSEL_MAX} pictures")
    budget = _PollBudget()
    if _carousel_out_of_time():
        raise board_meta.MetaError(CAROUSEL_OUT_OF_TIME)
    # One request per picture, made together so six slides cost about one
    # round trip. Each worker keeps the op's deadline.
    with ThreadPoolExecutor(max_workers=len(image_urls)) as pool:
        made = [
            pool.submit(board_deadline.bind_context(_create), ig_user_id, {"image_url": url, "is_carousel_item": True})
            for url in image_urls
        ]
        children = [future.result() for future in made]
    for child in children:
        wait_ig_container(child, budget)
    if _carousel_out_of_time():
        raise board_meta.MetaError(CAROUSEL_OUT_OF_TIME)
    body = {"media_type": "CAROUSEL", "children": ",".join(children), "caption": caption}
    return _publish_when_ready(ig_user_id, _create(ig_user_id, body), budget)


def publish_images(ig_user_id: str, image_urls: list[str], caption: str, *, story: bool = False) -> str:
    """A carousel for several pictures, else one feed post or one story."""
    if len(image_urls) > 1:
        return publish_ig_carousel(ig_user_id, image_urls, caption)
    body: dict[str, Any] = {"image_url": image_urls[0] if image_urls else "", "caption": caption}
    if story:
        body["media_type"] = "STORIES"
    return publish_ig_container(ig_user_id, body)


def recent_duplicate(table: Any, caption_hash: str) -> str | None:
    """A live post id, or ``AMBIGUOUS`` when a recent timeout may already have published."""
    import board_hk
    import board_store

    cutoff = board_hk.to_iso(board_hk.now_hkt() - timedelta(minutes=10))
    for row in board_store.list_content(table, "published", limit=40):
        if str(row.get("captionHash") or "") != caption_hash:
            continue
        if str(row.get("publishedAt") or "") < cutoff:
            continue
        post_id = str(row.get("platformPostId") or "")
        if post_id:
            return post_id
    for status in _UNCERTAIN_STATUSES:
        for row in board_store.list_content(table, status, limit=40):
            if not _uncertain_match(row, caption_hash, cutoff):
                continue
            return AMBIGUOUS
    return None


def _uncertain_match(row: dict[str, Any], caption_hash: str, cutoff: str) -> bool:
    if str(row.get("captionHash") or "") != caption_hash:
        return False
    if str(row.get("updatedAt") or "") < cutoff:
        return False
    return "unreachable" in str(row.get("lastError") or "").lower()


def remember_uncertain(table: Any, doc: dict[str, Any], exc: BaseException, digest: str) -> None:
    """Remember a publish whose request may have reached Meta, so a retry does not double-post."""
    import board_store

    if "unreachable" not in str(exc).lower():
        return
    doc["captionHash"] = digest
    doc["lastError"] = str(exc)[:200]
    doc["updatedAt"] = board_store.now_iso()
    board_store.put_content(table, doc)
