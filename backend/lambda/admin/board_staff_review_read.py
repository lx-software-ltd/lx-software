"""Read a manager review. An unreadable reply is retried once and is not a return."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Any

import board_store

_REPORT_DUTIES = ("review-headline:", "target-qualify:")


def parse_completion(completion: Any) -> tuple[str, str, bool]:
    verdict = "return"
    notes = ""
    parsed_ok = False
    try:
        parsed = json.loads(getattr(completion, "text", None) or "")
        raw_verdict = str(parsed.get("verdict") or "").lower()
        if raw_verdict in ("accept", "return"):
            verdict = raw_verdict
            parsed_ok = True
        notes = str(parsed.get("notes") or "")[:2000]
    except json.JSONDecodeError:
        notes = (getattr(completion, "text", None) or "")[:2000]
    return verdict, notes, parsed_ok


def digest(raw: str) -> str:
    return hashlib.sha256((raw or "").encode("utf-8")).hexdigest()[:16]


def is_report_task(task: dict[str, Any]) -> bool:
    ref = task.get("eventRef") or {}
    event_id = str(ref.get("id") or "")
    return event_id.startswith(_REPORT_DUTIES)


def same_deliverable(task: dict[str, Any], raw: str) -> bool:
    """True when this text was already returned and has not changed."""
    token = digest(raw)
    last = task.get("lastReview") or {}
    return bool(token and token == str(task.get("reviewedDigest") or "") and str(last.get("verdict") or "") == "return")


def skip_unchanged(table: Any, task: dict[str, Any], raw: str) -> bool:
    """Close a resubmitted deliverable before another review call. True when closed."""
    if not same_deliverable(task, raw):
        return False
    _unchanged(table, task)
    return True


def settle(
    table: Any,
    settings: dict[str, Any],
    task: dict[str, Any],
    raw: str,
    completion: Any,
    retry: Callable[[], Any],
    apply_review: Callable[..., dict[str, Any]],
    log: Callable[..., None],
) -> None:
    """Apply a parsed verdict. An unreadable review is asked once more, then closed."""
    if skip_unchanged(table, task, raw):
        return
    verdict, notes, parsed_ok = parse_completion(completion)
    if not parsed_ok:
        verdict, notes, parsed_ok = parse_completion(retry())
    if not parsed_ok:
        log("warning", tag="board_staff_review_unparsed", taskId=str(task.get("taskId") or ""))
        _unreadable(table, task)
        return
    if verdict == "return":
        task["reviewedDigest"] = digest(raw)
    apply_review(table, settings, task, verdict=verdict, notes=notes, by="manager")


def _unreadable(table: Any, task: dict[str, Any]) -> None:
    """A review that cannot be read is closed, not left for the founder."""
    reason = "The review could not be read after a second try, so it was closed."
    if str(task.get("origin") or "") in ("duty", "target"):
        import board_staff

        board_staff.cancel_task(
            table,
            str(task.get("taskId") or ""),
            "board_staff:unreadable",
            reason=reason,
        )
        return
    now = board_store.now_iso()
    task["status"] = "failed"
    task["failureReason"] = reason
    task["finishedAt"] = now
    task["updatedAt"] = now
    board_store.put_task(table, task)


def _unchanged(table: Any, task: dict[str, Any]) -> None:
    """A seat that resubmits the same text is not reviewed again."""
    reason = "Same deliverable submitted again, so it was not reviewed again."
    if str(task.get("origin") or "") in ("duty", "target"):
        import board_staff

        board_staff.cancel_task(
            table,
            str(task.get("taskId") or ""),
            "board_staff:unchanged",
            reason=reason,
        )
        return
    now = board_store.now_iso()
    task["status"] = "needs_owner"
    task["finishedAt"] = None
    task["updatedAt"] = now
    task["lastReview"] = {"verdict": "return", "notes": reason, "at": now, "by": "manager"}
    board_store.put_task(table, task)
