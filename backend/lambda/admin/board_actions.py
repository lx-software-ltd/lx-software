"""Executive Board: action items handed to the founder."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any

import board_hk
import board_store
from contract_constants import BOARD_ACTION_STATUSES, BOARD_MAX_ACTION_NOTE_LEN
from http_common import _audit, _json_response, _parse_json_body, _utc_iso_z

_WORD_RE = re.compile(r"[a-z0-9]+")
SIMILARITY_THRESHOLD = 0.8
REPEAT_SHARE = 0.6
REPEAT_WINDOW_DAYS = 14
_STOP = frozenset("a an the to of for and or in on with from by at as is be this that it up do we our".split())


def handle_actions_get(event: dict[str, Any]) -> dict[str, Any]:
    from urllib.parse import parse_qs

    table = board_store.records_table()
    qs = parse_qs(event.get("rawQueryString") or "")
    status = (qs.get("status") or [""])[0].strip().lower()
    persona = (qs.get("persona") or [""])[0].strip().lower()
    meeting_id = (qs.get("meetingId") or [""])[0].strip()
    items = board_store.list_actions(table)
    if status and status in BOARD_ACTION_STATUSES:
        items = [a for a in items if a.get("status") == status]
    if persona:
        items = [a for a in items if a.get("persona") == persona]
    if meeting_id:
        items = [a for a in items if a.get("meetingId") == meeting_id]
    items.sort(key=_sort_key)
    return _json_response(200, {"actions": items})


def handle_action_put(event: dict[str, Any], action_id: str, user_sub: str | None) -> dict[str, Any]:
    table = board_store.records_table()
    doc = board_store.get_action(table, action_id)
    if not doc:
        return _json_response(404, {"message": "Action not found"})
    body = _parse_json_body(event)
    changed = False
    status = body.get("status")
    if status is not None:
        if not isinstance(status, str) or status not in BOARD_ACTION_STATUSES:
            return _json_response(400, {"message": "status must be open, done or dismissed"})
        if status != doc.get("status"):
            doc["status"] = status
            doc["statusChangedAt"] = board_store.now_iso()
            changed = True
    note = body.get("note")
    if note is not None:
        if not isinstance(note, str):
            return _json_response(400, {"message": "note must be a string"})
        if len(note) > BOARD_MAX_ACTION_NOTE_LEN:
            return _json_response(400, {"message": f"note must be at most {BOARD_MAX_ACTION_NOTE_LEN} characters"})
        doc["note"] = note.strip()
        changed = True
    if changed:
        doc["updatedAt"] = board_store.now_iso()
        doc["updatedBySub"] = user_sub or ""
        board_store.put_action(table, doc)
        _audit(user_sub, "BOARD_ACTION_UPDATE", action_id, event)
    return _json_response(200, {"action": doc})


def create_actions_from_minutes(
    table: Any, *, minutes: dict[str, Any], meeting_id: str
) -> tuple[list[str], list[str], list[dict[str, Any]]]:
    """Persist minutes actions, skipping ones that duplicate an open action.

    Returns ``(created_ids, reaffirmed_ids, dropped)``. A drop is a title
    similar to one closed in the last 14 days, or to another title in this
    same list. Each drop is stored so the count can be read back.
    """
    existing = board_store.list_actions(table)
    open_actions = [a for a in existing if a.get("status") == "open"]
    open_by_id = {str(a.get("actionId")): a for a in open_actions}
    created: list[str] = []
    reaffirmed: list[str] = []
    dropped: list[dict[str, Any]] = []
    now = datetime.now(timezone.utc)
    recent_closed = [a for a in existing if _closed_within(a, now)]
    seen_titles: list[str] = []
    for proposal in minutes.get("actions") or []:
        if not isinstance(proposal, dict):
            continue
        title = str(proposal.get("title") or "").strip()
        if not title:
            continue
        owner = _owner(proposal)
        existing_id = proposal.get("sameAs") or proposal.get("existingActionId")
        if isinstance(existing_id, str) and existing_id in open_by_id:
            if _apply_outcome(table, open_by_id[existing_id], meeting_id, proposal):
                reaffirmed.append(existing_id)
            continue
        match = find_repeat(title, owner, open_actions)
        if match is not None:
            if _apply_outcome(table, match, meeting_id, proposal):
                reaffirmed.append(str(match.get("actionId")))
            continue
        closed = find_repeat(title, owner, recent_closed)
        if closed is not None:
            dropped.append(_drop(title, closed, meeting_id, "closed"))
            continue
        batch = next((seen for seen in seen_titles if repeats(title, seen, owner, owner)), "")
        if batch:
            dropped.append(_drop(title, {"title": batch}, meeting_id, "batch"))
            continue
        seen_titles.append(title)
        due_days = proposal.get("dueInDays")
        due_at = _utc_iso_z(now + timedelta(days=int(due_days))) if isinstance(due_days, int) and due_days > 0 else None
        doc: dict[str, Any] = {
            "actionId": board_store.new_id(),
            "title": title[:120],
            "detail": str(proposal.get("detail") or "")[:800],
            "persona": str(proposal.get("persona") or ""),
            "assignee": str(proposal.get("assignee") or ""),
            "priority": str(proposal.get("priority") or "next"),
            "effort": str(proposal.get("effort") or "M"),
            "metric": str(proposal.get("metric") or "")[:300],
            "dependsOn": list(proposal.get("dependsOn") or [])[:5],
            "status": "open",
            "note": "",
            "meetingId": meeting_id,
            "reaffirmedByMeetingIds": [],
            "dueAt": due_at,
            "createdAt": _utc_iso_z(now),
            "updatedAt": _utc_iso_z(now),
        }
        board_store.put_action(table, doc)
        created.append(doc["actionId"])
    if dropped:
        _store_drops(table, dropped)
    return created, reaffirmed, dropped


def _apply_outcome(table: Any, action: dict[str, Any], meeting_id: str, proposal: dict[str, Any]) -> bool:
    """Close or task changes state. A plain carry increments the unchanged streak. True when reaffirmed."""
    outcome = str(proposal.get("outcome") or "")
    if outcome == "close":
        _close_action(table, action, proposal)
        return False
    if outcome == "task" and task_ready(proposal):
        _open_task(table, action, proposal)
        return False
    if str(action.get("waitingOn") or "") == "founder":
        return False
    _reaffirm(table, action, meeting_id, proposal)
    return True


def task_ready(proposal: dict[str, Any]) -> bool:
    assignee = str(proposal.get("assignee") or "").strip().lower()
    if assignee in ("", "founder", "owner", "none"):
        return False
    return proposal.get("dueInDays") is not None


def _close_action(table: Any, action: dict[str, Any], proposal: dict[str, Any]) -> None:
    reason = str(proposal.get("closeReason") or proposal.get("reason") or proposal.get("detail") or "").strip()
    now = board_store.now_iso()
    board_store.put_action(
        table,
        {
            **action,
            "status": "done",
            "statusChangedAt": now,
            "note": reason[:500],
            "carriedUnchanged": 0,
            "updatedAt": now,
        },
    )


def _open_task(table: Any, action: dict[str, Any], proposal: dict[str, Any]) -> None:
    """Reset the unchanged streak only after the staff task exists."""
    assignee = str(proposal.get("assignee") or "").strip()
    try:
        import board_staff

        settings = board_store.load_settings(table)
        if not board_staff.enabled(settings):
            return
        board_staff.create_task(
            table,
            settings,
            assignee=assignee,
            origin="minutes",
            brief=str(proposal.get("detail") or action.get("title") or "")[:1500],
            deliverable_type="markdown",
            created_by="board",
        )
    except Exception:
        return
    _reset_streak(table, action, assignee)


def _reset_streak(table: Any, action: dict[str, Any], assignee: str) -> None:
    now = board_store.now_iso()
    board_store.put_action(
        table,
        {
            **action,
            "carriedUnchanged": 0,
            "statusChangedAt": now,
            "note": f"Task for {assignee}."[:500],
            "updatedAt": now,
        },
    )


def _reaffirm(table: Any, action: dict[str, Any], meeting_id: str, proposal: dict[str, Any]) -> None:
    ids = list(action.get("reaffirmedByMeetingIds") or [])
    if meeting_id not in ids:
        ids.append(meeting_id)
    try:
        streak = int(action.get("carriedUnchanged") or 0)
    except (TypeError, ValueError):
        streak = 0
    updated = {
        **action,
        "reaffirmedByMeetingIds": ids[-20:],
        "carriedUnchanged": streak + 1,
        "updatedAt": board_store.now_iso(),
    }
    priority = proposal.get("priority")
    if priority in ("now", "next", "later"):
        updated["priority"] = priority
    board_store.put_action(table, updated)


def normalize_title(title: str) -> str:
    return " ".join(_WORD_RE.findall(str(title or "").lower()))


def dismissed_recently(action: dict[str, Any], *, now: datetime | None = None) -> bool:
    """True when the founder dismissed this action inside the repeat window."""
    if str(action.get("status") or "") != "dismissed":
        return False
    return _closed_within(action, now or datetime.now(timezone.utc))


def _closed_within(action: dict[str, Any], now: datetime) -> bool:
    if str(action.get("status") or "") not in ("done", "dismissed"):
        return False
    when = _stamp(action)
    if when is None:
        return False
    return now - when <= timedelta(days=REPEAT_WINDOW_DAYS)


def _stamp(action: dict[str, Any]) -> datetime | None:
    raw = str(action.get("statusChangedAt") or action.get("updatedAt") or "")
    if not raw:
        return None
    try:
        when = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when


def _drop(title: str, matched: dict[str, Any], meeting_id: str, reason: str) -> dict[str, str]:
    return {
        "title": title[:120],
        "matchedTitle": str(matched.get("title") or "")[:120],
        "matchedId": str(matched.get("actionId") or ""),
        "meetingId": meeting_id,
        "reason": reason,
        "at": board_store.now_iso(),
    }


def recent_drops(table: Any) -> list[dict[str, Any]]:
    hit = board_store.get_cache(table, "action-drops")
    payload = hit.get("payload") if isinstance(hit, dict) else None
    items = payload.get("items") if isinstance(payload, dict) else None
    return [row for row in items if isinstance(row, dict)] if isinstance(items, list) else []


def _store_drops(table: Any, dropped: list[dict[str, Any]]) -> None:
    rows = recent_drops(table) + dropped
    board_store.put_cache(table, "action-drops", {"items": rows[-50:]}, ttl_seconds=14 * 86400)


def _title_match(title: str, actions: list[dict[str, Any]]) -> dict[str, Any] | None:
    wanted = normalize_title(title)
    if not wanted:
        return None
    for action in actions:
        if normalize_title(str(action.get("title") or "")) == wanted:
            return action
    return None


def content_words(title: str) -> set[str]:
    return {word for word in _WORD_RE.findall(str(title or "").lower()) if word not in _STOP}


_NUMBERS = {
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "ten": "10",
}


def _place_index() -> tuple[dict[frozenset[str], str], frozenset[str]]:
    """English district and neighbourhood names from the address list."""
    phrases: dict[frozenset[str], str] = {}
    words: set[str] = set()
    for token, _district in board_hk.HK_DISTRICTS:
        if not token.isascii():
            continue
        parts = [word for word in _WORD_RE.findall(token.lower()) if word not in _STOP]
        if not parts:
            continue
        phrases.setdefault(frozenset(parts), " ".join(parts))
        words.update(parts)
    return phrases, frozenset(words)


_PLACE_PHRASES, _PLACE_WORDS = _place_index()


def repeats(left: str, right: str, owner: str, other_owner: str) -> bool:
    """Shared words are at least 60 percent of the shorter title, and the owner is the same.

    A different batch number, district, or neighbourhood is a different action.
    Kowloon City and Kwun Tong differ. Repulse Bay and Stanley differ.
    """
    if str(owner or "") != str(other_owner or ""):
        return False
    words_left, words_right = content_words(left), content_words(right)
    if not words_left or not words_right:
        return False
    shorter = min(len(words_left), len(words_right))
    if len(words_left & words_right) / shorter < REPEAT_SHARE:
        return False
    return not _distinguishes(words_left - words_right, words_right - words_left)


def _token(word: str) -> str:
    return _NUMBERS.get(word, word)


def _distinguishes(only_left: set[str], only_right: set[str]) -> bool:
    if _number_change(only_left, only_right):
        return True
    left = _place_label(only_left)
    right = _place_label(only_right)
    return left is not None and right is not None and left != right


def _number_change(only_left: set[str], only_right: set[str]) -> bool:
    if len(only_left) != 1 or len(only_right) != 1:
        return False
    left = _token(next(iter(only_left)))
    right = _token(next(iter(only_right)))
    return left != right and left.isdigit() and right.isdigit()


def _place_label(words: set[str]) -> str | None:
    if not words:
        return None
    named = _PLACE_PHRASES.get(frozenset(words))
    if named:
        return named
    if len(words) == 1:
        word = next(iter(words))
        if word in _PLACE_WORDS:
            return word
    return None


def _owner(action: dict[str, Any]) -> str:
    return str(action.get("assignee") or action.get("persona") or "")


def find_repeat(title: str, owner: str, actions: list[dict[str, Any]]) -> dict[str, Any] | None:
    for action in actions:
        if repeats(title, str(action.get("title") or ""), owner, _owner(action)):
            return action
    return None


def similarity(a: str, b: str) -> float:
    na, nb = normalize_title(a), normalize_title(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    sa, sb = set(na.split()), set(nb.split())
    union = sa | sb
    return len(sa & sb) / len(union) if union else 0.0


def find_similar_open_action(title: str, open_actions: list[dict[str, Any]]) -> dict[str, Any] | None:
    best: dict[str, Any] | None = None
    best_score = 0.0
    for a in open_actions:
        score = similarity(title, str(a.get("title") or ""))
        if score >= SIMILARITY_THRESHOLD and score > best_score:
            best, best_score = a, score
    return best


def _sort_key(a: dict[str, Any]) -> tuple[int, int, str]:
    status_rank = {"open": 0, "done": 1, "dismissed": 2}.get(str(a.get("status")), 3)
    priority_rank = {"now": 0, "next": 1, "later": 2}.get(str(a.get("priority")), 3)
    return (status_rank, priority_rank, str(a.get("createdAt") or ""))
