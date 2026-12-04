"""Optional neighbourhood on a newsletter subscription. Counts, never addresses."""

from __future__ import annotations

import re
from typing import Any

import board_pii
import board_store

_NEIGHBOURHOOD = re.compile(r"^[a-z0-9-]{1,80}$")
_MAX_AREAS = 20


def sub_row(raw: dict[str, Any] | None) -> dict[str, Any]:
    if not raw:
        return {}
    if isinstance(raw, dict) and "email" in raw:
        return raw
    unwrapped = board_store._from_ddb_nested(raw)  # noqa: SLF001
    return _g if isinstance(_g := unwrapped, dict) else {}


def _slug(value: Any) -> str:
    text = str(value or "").strip()
    return text if _NEIGHBOURHOOD.fullmatch(text) else ""


def slugs_of(doc: dict[str, Any]) -> list[str]:
    found: list[str] = []
    raw = doc.get("neighbourhoods")
    if isinstance(raw, list):
        for item in raw:
            slug = _slug(item)
            if slug and slug not in found:
                found.append(slug)
    legacy = _slug(doc.get("neighbourhood"))
    if legacy and legacy not in found:
        found.append(legacy)
    return found[:_MAX_AREAS]


def with_neighbourhood(doc: dict[str, Any], value: Any) -> dict[str, Any]:
    names = slugs_of(doc)
    slug = _slug(value)
    if slug and slug not in names:
        names.append(slug)
    names = names[:_MAX_AREAS]
    if not names:
        return doc
    return {**doc, "neighbourhood": names[-1], "neighbourhoods": names}


def tracking(existing: dict[str, Any]) -> bool:
    """True when this list already has the address and is not unsubscribed."""
    if not existing.get("email"):
        return False
    if existing.get("unsubscribedAt"):
        return False
    if existing.get("confirmedAt"):
        return True
    return bool(existing.get("confirmSentAt"))


def note_on_existing(table: Any, digest: str, list_name: str, existing: dict[str, Any], value: Any, now: str) -> None:
    """Remember another slug on a row that already exists. Does not email."""
    updated = with_neighbourhood(existing, value)
    if slugs_of(updated) == slugs_of(existing):
        return
    updated["updatedAt"] = now
    board_store.put_newsletter_sub(table, digest, list_name, updated)


def recipients(
    table: Any, list_name: str, *, cursor: str | None = None, limit: int = 200
) -> tuple[list[dict[str, Any]], str | None]:
    raw_rows, next_cursor = board_store.list_newsletter_subs(table, list_name, limit=limit, cursor=cursor)
    out: list[dict[str, Any]] = []
    for raw in raw_rows:
        row = sub_row(raw)
        email = board_pii.normalize_email(str(row.get("email") or ""))
        if not row.get("confirmedAt") or row.get("unsubscribedAt") or not email:
            continue
        out.append(row)
    return out, next_cursor


def confirmed_neighbourhood_counts(table: Any, list_name: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    cursor: str | None = None
    while True:
        rows, cursor = recipients(table, list_name, cursor=cursor, limit=200)
        for row in rows:
            for name in slugs_of(row):
                counts[name] = counts.get(name, 0) + 1
        if not cursor:
            return counts


def area_counts(table: Any, list_name: str) -> dict[str, Any]:
    """Counts only. The result has no email address."""
    return {"list": list_name, "counts": confirmed_neighbourhood_counts(table, list_name)}
