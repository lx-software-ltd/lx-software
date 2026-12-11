"""Validation, recurrence, and buckets for the founder's calendar.

Dates are Hong Kong calendar dates (``YYYY-MM-DD``). A repeating row is one
series: ticking it records the occurrence and rolls ``dueDate`` forward.
"""

from __future__ import annotations

import calendar
import re
from datetime import date, timedelta
from typing import Any

from contract_constants import BOARD_ACTION_STATUSES, BOARD_MAX_ACTION_NOTE_LEN, BOARD_PERSONA_IDS

MAX_ITEMS = 500
MAX_TITLE = 140
MAX_DETAIL = 2000
MAX_SOURCE = 200
MAX_NOTE = BOARD_MAX_ACTION_NOTE_LEN
MAX_BOARD_NOTE = 600
MAX_BOARD_NOTES = 20
MAX_MINUTES = 600
MAX_HISTORY = 20
MIN_YEAR = 2026
MAX_YEAR = 2035
CATEGORIES = (
    "decide",
    "approve",
    "visit",
    "pitch",
    "community",
    "publish",
    "setup",
    "event",
    "review",
    "other",
)
REPEATS = ("none", "daily", "weekly", "monthly")
DUE_KINDS = ("on", "by")
STATUSES = tuple(BOARD_ACTION_STATUSES)
BUCKETS = ("overdue", "today", "underway", "week", "later", "done", "dismissed")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
EMAIL_RE = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
# A phone is a plus number, a local 8-digit number (optional 852), or two groups of four.
# A year range such as 2026 2027, or a longer reference number, is not a phone.
PHONE_RE = re.compile(
    r"(?<![\d-])\+\d{8,15}(?![\d-])"
    r"|(?<![\d-])(?:852)?(?!(?:19|20)\d{6})[2-9]\d{7}(?![\d-])"
    r"|(?<!\d)(?!(?:19|20)\d{2} )\d{4} \d{4}(?!\d)"
)
CONTACT_MESSAGE = "Leave email addresses and phone numbers out. Name the organisation or the place."
RESERVED_IDS = frozenset({"seed"})

CREATE_FIELDS = frozenset(
    {
        "itemId",
        "title",
        "detail",
        "dueDate",
        "dueTime",
        "dueKind",
        "startDate",
        "repeat",
        "repeatUntil",
        "category",
        "persona",
        "minutes",
        "source",
        "note",
    }
)
UPDATE_FIELDS = CREATE_FIELDS - {"itemId"} | {"status", "occurrence", "expectedDueDate"}
OCCURRENCE_FIELDS = frozenset({"occurrence", "expectedDueDate"})


class CalendarError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def reject_unknown(body: dict[str, Any], allowed: frozenset[str]) -> None:
    unknown = sorted(set(body) - allowed)
    if unknown:
        raise CalendarError(400, f"Unknown field '{unknown[0]}'.")


def has_contact(value: str) -> bool:
    return EMAIL_RE.search(value) is not None or PHONE_RE.search(value) is not None


def checked_note(text: str, *, limit: int = MAX_NOTE) -> str:
    return _text({"note": text}, "note", limit=limit)


def _text(body: dict[str, Any], key: str, *, limit: int, required: bool = False) -> str:
    raw = body.get(key, "")
    if raw is None:
        raw = ""
    if not isinstance(raw, str):
        raise CalendarError(400, f"{key} must be a string")
    text = " ".join(raw.split()) if key == "title" else raw.strip()
    if required and len(text) < 3:
        raise CalendarError(400, "title must be 3 to 140 characters")
    if key == "title" and text and len(text) < 3:
        raise CalendarError(400, "title must be 3 to 140 characters")
    if len(text) > limit:
        raise CalendarError(400, f"{key} must be at most {limit} characters")
    if text and has_contact(text):
        raise CalendarError(400, CONTACT_MESSAGE)
    return text


def _choice(body: dict[str, Any], key: str, allowed: tuple[str, ...], default: str) -> str:
    raw = body.get(key, default)
    if not isinstance(raw, str) or raw not in allowed:
        raise CalendarError(400, f"{key} must be one of {', '.join(allowed)}")
    return raw


def parse_date(value: str, key: str) -> date:
    if not isinstance(value, str) or not DATE_RE.fullmatch(value):
        raise CalendarError(400, f"{key} must be YYYY-MM-DD")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise CalendarError(400, f"{key} must be YYYY-MM-DD") from exc
    if parsed.year < MIN_YEAR or parsed.year > MAX_YEAR:
        raise CalendarError(400, f"{key} must be from {MIN_YEAR} to {MAX_YEAR}")
    return parsed


def _minutes(body: dict[str, Any]) -> int:
    raw = body.get("minutes", 0)
    if raw is None or raw == "":
        return 0
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise CalendarError(400, "minutes must be a whole number")
    if raw < 0 or raw > MAX_MINUTES:
        raise CalendarError(400, f"minutes must be from 0 to {MAX_MINUTES}")
    return raw


def _clock(body: dict[str, Any]) -> str:
    raw = body.get("dueTime", "")
    if raw is None:
        raw = ""
    if not isinstance(raw, str) or (raw and TIME_RE.fullmatch(raw) is None):
        raise CalendarError(400, "dueTime must be HH:MM")
    return raw


def checked_item(body: dict[str, Any], *, item_id: str, require_minutes: bool = False) -> dict[str, Any]:
    """Return the stored fields for one activity. ``item_id`` is already chosen."""
    title = _text(body, "title", limit=MAX_TITLE, required=True)
    detail = _text(body, "detail", limit=MAX_DETAIL)
    source = _text(body, "source", limit=MAX_SOURCE)
    note = _text(body, "note", limit=MAX_NOTE)
    due = parse_date(str(body.get("dueDate") or ""), "dueDate") if body.get("dueDate") else None
    if due is None:
        raise CalendarError(400, "dueDate is required")
    start_raw = body.get("startDate") or ""
    start = parse_date(str(start_raw), "startDate") if start_raw else None
    if start is not None and start > due:
        raise CalendarError(400, "startDate must be on or before dueDate")
    repeat = _choice(body, "repeat", REPEATS, "none")
    until_raw = body.get("repeatUntil") or ""
    until = parse_date(str(until_raw), "repeatUntil") if until_raw else None
    if repeat == "none" and until is not None:
        raise CalendarError(400, "repeatUntil must be empty when the activity does not repeat")
    if repeat != "none" and start is not None:
        raise CalendarError(400, "A repeating activity has no start date")
    if until is not None and until < due:
        raise CalendarError(400, "repeatUntil must be on or after dueDate")
    minutes = _minutes(body)
    if require_minutes and minutes < 1:
        raise CalendarError(400, "minutes is required on a new activity")
    persona = body.get("persona") or ""
    if not isinstance(persona, str) or (persona and persona not in BOARD_PERSONA_IDS):
        raise CalendarError(400, "persona must be a board member id")
    category = _choice(body, "category", CATEGORIES, "other")
    due_kind = _choice(body, "dueKind", DUE_KINDS, "by")
    return {
        "itemId": item_id,
        "title": title,
        "detail": detail,
        "dueDate": due.isoformat(),
        "dueTime": _clock(body),
        "dueKind": due_kind,
        "startDate": start.isoformat() if start else "",
        "repeat": repeat,
        "repeatUntil": until.isoformat() if until else "",
        "repeatDay": due.day if repeat == "monthly" else 0,
        "category": category,
        "persona": persona,
        "minutes": minutes,
        "source": source,
        "note": note,
    }


def check_item_id(value: str) -> str:
    if not isinstance(value, str) or ID_RE.fullmatch(value) is None or value in RESERVED_IDS:
        raise CalendarError(400, "itemId must be 2 to 63 lowercase letters, digits, or hyphens")
    return value


def step_date(due: date, repeat: str, repeat_day: int) -> date:
    if repeat == "daily":
        return due + timedelta(days=1)
    if repeat == "weekly":
        return due + timedelta(days=7)
    month = due.month + 1
    year = due.year + (1 if month == 13 else 0)
    month = 1 if month == 13 else month
    last = calendar.monthrange(year, month)[1]
    return date(year, month, min(repeat_day or due.day, last))


def first_on_or_after(due: date, repeat: str, repeat_day: int, today: date) -> date:
    if repeat == "daily":
        return today if today > due else step_date(due, repeat, repeat_day)
    if repeat == "weekly":
        delta = (today - due).days
        if delta <= 0:
            return step_date(due, repeat, repeat_day)
        steps = (delta + 6) // 7
        landed = due + timedelta(days=7 * steps)
        return landed if landed >= today else landed + timedelta(days=7)
    cursor = due
    for _ in range(240):
        nxt = step_date(cursor, repeat, repeat_day)
        if nxt >= today:
            return nxt
        cursor = nxt
    return cursor


def roll_forward(due: date, repeat: str, repeat_day: int, today: date, until: date | None) -> date | None:
    """Next occurrence, or None when the series ends."""
    nxt = step_date(due, repeat, repeat_day)
    if nxt < today:
        nxt = first_on_or_after(due, repeat, repeat_day, today)
    if until is not None and nxt > until:
        return None
    return nxt


def bucket_for(item: dict[str, Any], today: date) -> str:
    status = str(item.get("status") or "open")
    if status == "done":
        return "done"
    if status == "dismissed":
        return "dismissed"
    due = date.fromisoformat(str(item["dueDate"]))
    if due < today:
        return "overdue"
    if due == today:
        return "today"
    start_raw = str(item.get("startDate") or "")
    if start_raw and date.fromisoformat(start_raw) <= today:
        return "underway"
    if due <= today + timedelta(days=7):
        return "week"
    return "later"


def monday_of(today: date) -> date:
    return today - timedelta(days=today.weekday())
