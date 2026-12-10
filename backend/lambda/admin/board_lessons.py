"""WP4 lessons — veto / correction / return → confirmed prompt rules."""

from __future__ import annotations

import json
from typing import Any

import board_budget
import board_store
from http_common import _log_event

_FALLBACK = "Do not repeat this action the same way without extra founder review."


def _desk_instruction(
    table: Any,
    settings: dict[str, Any],
    *,
    kind: str,
    what: str,
    note: str,
    preview: str,
) -> str:
    try:
        completion = board_budget.board_completion(
            table=table,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Draft one imperative standing instruction (≤200 characters) "
                        "the staff should follow next time. JSON only: "
                        '{"instruction":"…"}'
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        {"kind": kind, "what": what, "note": note, "preview": preview},
                        ensure_ascii=False,
                    )[:4000],
                },
            ],
            model=board_budget.model_for("standup", settings),
            timeout=12,
            json_mode=True,
            temperature=0,
            max_tokens=120,
            tag="board_lesson_draft",
        )
        parsed = json.loads(completion.text or "{}")
        text = str(parsed.get("instruction") or "").strip()
        if text:
            return text[:200]
    except Exception as exc:
        _log_event("warning", tag="board_lesson_draft_failed", error=str(exc)[:200])
    if note.strip():
        return note.strip()[:200]
    return _FALLBACK[:200]


_SKIP_RETURN_FLAGS = frozenset({"no_evidence", "salvaged"})


def _recent_class_draft(table: Any, subject: str, class_key: str) -> dict[str, Any] | None:
    from datetime import datetime, timedelta, timezone

    from timeutil import format_iso_millis

    cutoff = format_iso_millis(datetime.now(timezone.utc) - timedelta(hours=1))
    for row in board_store.list_lessons(table, subject or None, limit=80):
        if row.get("confirmed") or row.get("dismissed") or str(row.get("kind") or "") != "veto":
            continue
        if str(row.get("subject") or "") != subject or str(row.get("classKey") or "") != class_key:
            continue
        if str(row.get("createdAt") or "") >= cutoff:
            return row
    return None


def _extend_class_draft(table: Any, existing: dict[str, Any], hold: dict[str, Any]) -> dict[str, Any]:
    extra = str(hold.get("summary") or hold.get("op") or "").strip()
    what = str(existing.get("what") or "")
    if extra and extra not in what:
        existing["what"] = f"{what}; {extra}"[:400]
    existing["updatedAt"] = board_store.now_iso()
    board_store.put_lesson(table, existing)
    return existing


def _write(
    table: Any,
    *,
    kind: str,
    subject: str,
    class_key: str,
    what: str,
    instruction: str,
    source_ref: str,
) -> dict[str, Any]:
    now = board_store.now_iso()
    for existing in board_store.list_lessons(table, subject or None, limit=80):
        if str(existing.get("sourceRef") or "") != source_ref:
            continue
        if str(existing.get("subject") or "") != subject:
            continue
        existing["kind"] = kind
        existing["classKey"] = class_key
        existing["what"] = what[:400]
        existing["instruction"] = instruction[:200]
        existing["updatedAt"] = now
        board_store.put_lesson(table, existing)
        return existing
    doc = {
        "lessonId": board_store.new_id(),
        "kind": kind,
        "subject": subject,
        "classKey": class_key,
        "what": what[:400],
        "instruction": instruction[:200],
        "confirmed": False,
        "sourceRef": source_ref,
        "createdAt": now,
    }
    board_store.put_lesson(table, doc)
    return doc


def create_from_veto(table: Any, hold: dict[str, Any], *, class_once: bool = False) -> dict[str, Any]:
    subject = str(hold.get("seatId") or hold.get("personaId") or "")
    class_key = str(hold.get("classKey") or hold.get("actionClass") or "")
    if class_once:
        existing = _recent_class_draft(table, subject, class_key)
        if existing is not None:
            return _extend_class_draft(table, existing, hold)
    settings = board_store.load_settings(table)
    what = str(hold.get("summary") or hold.get("op") or "held action")
    preview = json.dumps(hold.get("preview") or hold.get("arguments") or {}, default=str)[:1500]
    instruction = _desk_instruction(
        table,
        settings,
        kind="veto",
        what=what,
        note=str(hold.get("vetoReason") or ""),
        preview=preview,
    )
    return _write(
        table,
        kind="veto",
        subject=str(hold.get("seatId") or hold.get("personaId") or ""),
        class_key=str(hold.get("classKey") or hold.get("actionClass") or ""),
        what=what,
        instruction=instruction,
        source_ref=str(hold.get("holdId") or ""),
    )


def create_from_rejection(table: Any, approval: dict[str, Any], *, subject: str, class_key: str) -> dict[str, Any]:
    """Draft a lesson from the founder's own words. No model call: a decision is an HTTP request."""
    note = str(approval.get("note") or "").strip()
    doc = _write(
        table,
        kind="veto",
        subject=subject,
        class_key=class_key,
        what=str(approval.get("summary") or approval.get("op") or "rejected proposal"),
        instruction=note if standing_rule(note) else "",
        source_ref=str(approval.get("approvalId") or ""),
    )
    if not standing_rule(note):
        doc["status"] = "noted"
        doc["dismissed"] = True
        doc["instruction"] = ""
    else:
        doc["status"] = "proposed"
        doc["blockedSentence"] = blocked_sentence(note)
    doc["updatedAt"] = board_store.now_iso()
    board_store.put_lesson(table, doc)
    return doc


def create_from_correction(table: Any, call_id: str, note: str) -> dict[str, Any]:
    settings = board_store.load_settings(table)
    call = board_store.get_tool_call(table, call_id) or {"callId": call_id}
    what = str(call.get("summary") or call.get("op") or call_id)
    preview = str(call.get("resultPreview") or "")[:1500]
    instruction = _desk_instruction(
        table,
        settings,
        kind="correction",
        what=what,
        note=note,
        preview=preview,
    )
    class_key = str(call.get("classKey") or call.get("toolId") or "")
    if class_key:
        try:
            import board_holds

            board_holds.record_ramp(table, settings, class_key, vetoed=True)
        except Exception as exc:
            _log_event("warning", tag="board_ramp_correction_failed", error=str(exc)[:200], classKey=class_key)
    return _write(
        table,
        kind="correction",
        subject=str(call.get("seatId") or call.get("personaId") or ""),
        class_key=class_key,
        what=what,
        instruction=instruction,
        source_ref=str(call_id),
    )


def create_from_return(table: Any, task: dict[str, Any]) -> dict[str, Any]:
    flags = {str(f) for f in (task.get("flags") or [])}
    if flags & _SKIP_RETURN_FLAGS:
        return {}
    settings = board_store.load_settings(table)
    notes = str((task.get("lastReview") or {}).get("notes") or "")
    what = str(task.get("summary") or task.get("brief") or task.get("taskId") or "returned task")
    instruction = _desk_instruction(
        table,
        settings,
        kind="return",
        what=what,
        note=notes,
        preview=str(task.get("brief") or "")[:1500],
    )
    return _write(
        table,
        kind="return",
        subject=str(task.get("assignee") or ""),
        class_key="internal",
        what=what,
        instruction=instruction,
        source_ref=str(task.get("taskId") or ""),
    )


def confirm(table: Any, lesson_id: str, instruction: str | None = None) -> dict[str, Any]:
    existing = board_store.get_lesson(table, lesson_id)
    if not existing:
        raise KeyError(lesson_id)
    if instruction is not None:
        text = str(instruction).strip()
        if text:
            existing["instruction"] = text[:200]
    existing["confirmed"] = True
    existing["confirmedAt"] = board_store.now_iso()
    existing["status"] = "live"
    existing["undoUntil"] = _plus(existing["confirmedAt"], days=UNDO_DAYS)
    board_store.put_lesson(table, existing)
    return existing


def dismiss(table: Any, lesson_id: str) -> dict[str, Any]:
    existing = board_store.get_lesson(table, lesson_id)
    if not existing:
        raise KeyError(lesson_id)
    existing["confirmed"] = False
    existing["dismissed"] = True
    existing["dismissedAt"] = board_store.now_iso()
    board_store.put_lesson(table, existing)
    return existing


def list_lessons(table: Any, subject: str | None = None, *, limit: int = 80) -> list[dict[str, Any]]:
    return board_store.list_lessons(table, subject, limit=limit)


MAX_RULES = 12
VETO_HOURS = 48
UNDO_DAYS = 7
_NOT_A_RULE = "not needed"


def standing_rule(note: str) -> bool:
    """A one-off dismissal is not a standing instruction."""
    text = " ".join(str(note or "").lower().split())
    if not text:
        return False
    if _NOT_A_RULE in text and "check" in text:
        return False
    return True


def blocked_sentence(note: str) -> str:
    import re

    found = re.findall(r"""["']([^"']{8,180})["']""", note or "")
    if found:
        return found[0]
    text = " ".join(str(note or "").split())
    if standing_rule(text) and 8 <= len(text) <= 180:
        return text
    return ""


def _hits(sentence: str, blob: str) -> bool:
    import re

    left = " ".join(sentence.lower().split())
    right = " ".join(blob.lower().split())
    if not left:
        return False
    if left in right:
        return True
    words = [word for word in re.findall(r"[a-z0-9']+", left) if len(word) > 3]
    return len(words) >= 2 and all(word in right for word in words)


def breaks_rule(table: Any, subject: str, text: str) -> str | None:
    blob = str(text or "")
    if not blob.strip():
        return None
    for row in board_store.list_lessons(table, subject or None, limit=200):
        if row.get("dismissed"):
            continue
        if subject and str(row.get("subject") or "") not in ("", subject):
            continue
        sentence = str(row.get("blockedSentence") or "").strip()
        if sentence and _hits(sentence, blob):
            return f"This repeats a rejected sentence: {sentence}"
        if row.get("confirmed"):
            rule = str(row.get("instruction") or "").strip()
            if rule and _hits(rule, blob):
                return f"This breaks a live rule: {rule}"
    return None


def _plus(stamp: str, *, hours: int = 0, days: int = 0) -> str:
    from datetime import datetime, timedelta, timezone

    when = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return (when + timedelta(hours=hours, days=days)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[
        :-3
    ] + "Z"


def tick(table: Any) -> None:
    """Merge proposed lessons, then let a merged rule go live after 48 hours."""
    rows = board_store.list_lessons(table, None, limit=400)
    by_subject: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        by_subject.setdefault(str(row.get("subject") or ""), []).append(row)
    now = board_store.now_iso()
    for _subject, group in by_subject.items():
        active = [
            row for row in group if not row.get("dismissed") and (row.get("confirmed") or row.get("status") == "merged")
        ]
        room = max(0, MAX_RULES - len(active))
        proposed = [
            row
            for row in group
            if row.get("status") == "proposed"
            and not row.get("dismissed")
            and not row.get("confirmed")
            and str(row.get("instruction") or "").strip()
        ]
        for row in proposed[:room]:
            row["status"] = "merged"
            row["vetoUntil"] = _plus(now, hours=VETO_HOURS)
            row["updatedAt"] = now
            board_store.put_lesson(table, row)
    current = board_store.now_iso()
    for row in board_store.list_lessons(table, None, limit=400):
        if row.get("dismissed") or row.get("confirmed") or row.get("status") != "merged":
            continue
        until = str(row.get("vetoUntil") or "")
        if until and current >= until:
            row["confirmed"] = True
            row["confirmedAt"] = current
            row["status"] = "live"
            row["undoUntil"] = _plus(current, days=UNDO_DAYS)
            row["updatedAt"] = current
            board_store.put_lesson(table, row)


def memo_lines(table: Any) -> list[str]:
    now = board_store.now_iso()
    lines: list[str] = []
    for row in board_store.list_lessons(table, None, limit=200):
        if row.get("dismissed"):
            continue
        instruction = str(row.get("instruction") or "").strip()
        if not instruction:
            continue
        subject = str(row.get("subject") or "a seat")
        if row.get("status") == "merged" and not row.get("confirmed"):
            lines.append(f"New rule for {subject}, veto by {row.get('vetoUntil')}: {instruction}")
        elif row.get("confirmed") and str(row.get("undoUntil") or "") > now:
            lines.append(f"Live rule for {subject}, undo until {row.get('undoUntil')}: {instruction}")
        if len(lines) >= 12:
            break
    return lines
