"""Optional neighbourhood on a newsletter subscription. Counts, never addresses."""

from __future__ import annotations

import re
from typing import Any

_NEIGHBOURHOOD = re.compile(r"^[a-z0-9-]{1,80}$")


def neighbourhood_fields(value: Any) -> dict[str, str]:
    text = str(value or "").strip()
    if not _NEIGHBOURHOOD.fullmatch(text):
        return {}
    return {"neighbourhood": text}


def recipients(
    table: Any, list_name: str, *, cursor: str | None = None, limit: int = 200
) -> tuple[list[dict[str, Any]], str | None]:
    import board_newsletter
    import board_pii
    import board_store

    raw_rows, next_cursor = board_store.list_newsletter_subs(table, list_name, limit=limit, cursor=cursor)
    out: list[dict[str, Any]] = []
    for raw in raw_rows:
        row = board_newsletter._sub_row(raw)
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
            name = str(row.get("neighbourhood") or "")
            if not _NEIGHBOURHOOD.fullmatch(name):
                continue
            counts[name] = counts.get(name, 0) + 1
        if not cursor:
            return counts
