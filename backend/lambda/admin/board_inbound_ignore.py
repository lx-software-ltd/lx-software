"""Static ignore list for inbound mail and Meta (WhatsApp, Page, Instagram).

Edit ``board_data/inbound_ignore.json``. A matched sender is archived (mail)
or left unread-cleared with no staff task (Meta). Matching uses the raw
address, handle, display name, phone, or Meta sender id — never the persona
alias. The file lives under ``board_data/`` so Docker Lambda bundling copies
it with the directory (top-level ``*.json`` is also copied).
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from http_common import _log_event

_PATH = Path(__file__).resolve().parent / "board_data" / "inbound_ignore.json"
_ANGLE_EMAIL_RE = re.compile(r"<([^<>\s]+@[^<>\s]+)>")
_EMPTY = {"version": 1, "entries": []}


def _norm_handle(value: str) -> str:
    return str(value or "").strip().lstrip("@").casefold()


def _norm_name(value: str) -> str:
    return "".join(ch for ch in str(value or "").casefold() if ch.isalnum())


def _norm_email(value: str) -> str:
    text = str(value or "").strip()
    angled = _ANGLE_EMAIL_RE.search(text)
    if angled:
        text = angled.group(1)
    return "".join(text.split()).strip("<>").casefold()


def _e164(value: str) -> str:
    from board_prospect_identity import e164_phone

    return e164_phone(value)


@lru_cache(maxsize=1)
def _document() -> dict[str, Any]:
    if not _PATH.is_file():
        _log_event("warning", tag="board_inbound_ignore_missing", path=str(_PATH))
        return dict(_EMPTY)
    try:
        raw = json.loads(_PATH.read_text(encoding="utf-8"))
    except OSError as exc:
        _log_event("warning", tag="board_inbound_ignore_unreadable", path=str(_PATH), error=str(exc)[:200])
        return dict(_EMPTY)
    except json.JSONDecodeError as exc:
        _log_event("warning", tag="board_inbound_ignore_invalid_json", path=str(_PATH), error=str(exc)[:200])
        return dict(_EMPTY)
    if not isinstance(raw, dict):
        _log_event("warning", tag="board_inbound_ignore_not_object", path=str(_PATH))
        return dict(_EMPTY)
    rows = raw.get("entries")
    if not isinstance(rows, list):
        _log_event("warning", tag="board_inbound_ignore_entries_missing", path=str(_PATH))
        return dict(_EMPTY)
    return raw


def reload_for_tests() -> None:
    """Drop the cached document so a test can swap the JSON path content."""
    _document.cache_clear()


def document_path() -> Path:
    return _PATH


def entries() -> list[dict[str, Any]]:
    rows = _document().get("entries")
    if not isinstance(rows, list):
        return []
    out: list[dict[str, Any]] = []
    for row in rows:
        if isinstance(row, dict) and str(row.get("id") or "").strip():
            out.append(row)
    return out


def normalize_entries(raw: Any) -> list[dict[str, Any]]:
    """Settings entries. A bad row is dropped. The static file is separate."""
    rows = raw if isinstance(raw, list) else []
    out: list[dict[str, Any]] = []
    for row in rows[:40]:
        if not isinstance(row, dict):
            continue
        entry_id = str(row.get("id") or "").strip()[:40]
        if not entry_id:
            continue
        out.append(
            {
                "id": entry_id,
                "note": str(row.get("note") or "")[:200],
                "emails": _clean_list(row.get("emails"), 20),
                "handles": _clean_list(row.get("handles"), 20),
                "names": _clean_list(row.get("names"), 20),
                "phones": _clean_list(row.get("phones"), 20),
                "senderIds": _clean_list(row.get("senderIds"), 20),
            }
        )
    return out


def _clean_list(raw: Any, limit: int) -> list[str]:
    if not isinstance(raw, list):
        return []
    out: list[str] = []
    for item in raw:
        text = str(item or "").strip()
        if text and text not in out:
            out.append(text[:120])
        if len(out) >= limit:
            break
    return out


def _rows(settings: dict[str, Any] | None) -> list[dict[str, Any]]:
    extra = ((settings or {}).get("boundaries") or {}).get("inboundIgnore") if isinstance(settings, dict) else None
    return [*entries(), *normalize_entries(extra)]


def match_email(address: str, settings: dict[str, Any] | None = None) -> str:
    """Return the entry id when ``address`` is ignored, else empty.

    An entry may list a full address (``hello@example.com``) or a domain
    wildcard (``@example.com``). Domain wildcards match that host only, not
    subdomains such as ``mail.example.com``.
    """
    email = _norm_email(address)
    if not email or "@" not in email:
        return ""
    _, _, host = email.partition("@")
    if not host:
        return ""
    for row in _rows(settings):
        for raw in row.get("emails") or []:
            rule = _norm_email(str(raw))
            if not rule:
                continue
            if rule.startswith("@") and host == rule[1:]:
                return str(row["id"])
            if rule == email:
                return str(row["id"])
    return ""


def match_meta(
    *,
    handle: str = "",
    sender_id: str = "",
    phone: str = "",
    display_name: str = "",
    settings: dict[str, Any] | None = None,
) -> str:
    """Return the entry id when a Meta sender is ignored, else empty.

    Handles are Instagram / Page usernames (``@`` optional). ``names`` match
    the Graph display name after stripping non-alphanumerics. Phones compare
    normalized E.164 exactly.
    """
    handle_key = _norm_handle(handle)
    name_key = _norm_name(display_name)
    sender = str(sender_id or "").strip()
    phone_key = _e164(phone)
    for row in _rows(settings):
        for raw in row.get("handles") or []:
            if handle_key and handle_key == _norm_handle(str(raw)):
                return str(row["id"])
        for raw in row.get("names") or []:
            if name_key and name_key == _norm_name(str(raw)):
                return str(row["id"])
        for raw in row.get("senderIds") or []:
            if sender and sender == str(raw).strip():
                return str(row["id"])
        for raw in row.get("phones") or []:
            want = _e164(str(raw))
            if want and phone_key and phone_key == want:
                return str(row["id"])
    return ""


def reason_for(entry_id: str) -> str:
    if not entry_id:
        return ""
    return f"ignored sender {entry_id}"
