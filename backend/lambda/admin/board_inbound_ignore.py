"""Static ignore list for inbound mail and Meta (WhatsApp, Page, Instagram).

Edit ``board_inbound_ignore.json`` next to this module. A matched sender is
archived (mail) or left unread-cleared with no staff task (Meta). Matching
uses the raw address, handle, phone, or Meta sender id — never the persona
alias.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

_PATH = Path(__file__).resolve().parent / "board_inbound_ignore.json"
_PHONE_RE = re.compile(r"\D+")


def _digits(value: str) -> str:
    return _PHONE_RE.sub("", value or "")


def _norm_handle(value: str) -> str:
    return str(value or "").strip().lstrip("@").casefold()


def _norm_email(value: str) -> str:
    return "".join(str(value or "").split()).strip("<>").casefold()


@lru_cache(maxsize=1)
def _document() -> dict[str, Any]:
    if not _PATH.is_file():
        return {"version": 1, "entries": []}
    try:
        raw = json.loads(_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"version": 1, "entries": []}
    return raw if isinstance(raw, dict) else {"version": 1, "entries": []}


def reload_for_tests() -> None:
    """Drop the cached document so a test can swap the JSON path content."""
    _document.cache_clear()


def entries() -> list[dict[str, Any]]:
    rows = _document().get("entries")
    if not isinstance(rows, list):
        return []
    out: list[dict[str, Any]] = []
    for row in rows:
        if isinstance(row, dict) and str(row.get("id") or "").strip():
            out.append(row)
    return out


def match_email(address: str) -> str:
    """Return the entry id when ``address`` is ignored, else empty.

    An entry may list a full address (``hello@example.com``) or a domain
    wildcard (``@example.com``).
    """
    email = _norm_email(address)
    if not email or "@" not in email:
        return ""
    _, _, host = email.partition("@")
    if not host:
        return ""
    for row in entries():
        for raw in row.get("emails") or []:
            rule = _norm_email(str(raw))
            if not rule:
                continue
            if rule.startswith("@") and host == rule[1:]:
                return str(row["id"])
            if rule == email:
                return str(row["id"])
    return ""


def match_meta(*, handle: str = "", sender_id: str = "", phone: str = "") -> str:
    """Return the entry id when a Meta sender is ignored, else empty.

    Handles are Instagram / Page usernames (``@`` optional). Display names
    are not matched — add ``senderIds`` or ``phones`` when the username is
    unknown.
    """
    handle_key = _norm_handle(handle)
    sender = str(sender_id or "").strip()
    phone_digits = _digits(phone)
    for row in entries():
        for raw in row.get("handles") or []:
            if handle_key and handle_key == _norm_handle(str(raw)):
                return str(row["id"])
        for raw in row.get("senderIds") or []:
            if sender and sender == str(raw).strip():
                return str(row["id"])
        for raw in row.get("phones") or []:
            want = _digits(str(raw))
            if (
                want
                and phone_digits
                and (phone_digits == want or phone_digits.endswith(want) or want.endswith(phone_digits))
            ):
                return str(row["id"])
    return ""


def reason_for(entry_id: str) -> str:
    if not entry_id:
        return ""
    return f"ignored sender {entry_id}"
