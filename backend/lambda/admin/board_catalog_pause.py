"""Stops that keep catalog duties from opening sheets the founder will cancel."""

from __future__ import annotations

import re
from datetime import timedelta
from typing import Any
from urllib.parse import urlparse

_COOLDOWN_HOURS = 48
_FAIL_GAP = 3
_CANCEL_WINDOW_DAYS = 14
_SCAN = 1000
# Closes the board makes itself. They are not the founder cancelling a sheet.
_OWN_CANCEL = frozenset({"board_staff:stale", "board_staff:unchanged", "board_staff:unreadable"})
_NOT_FAMILY = (
    "toilet",
    "公廁",
    "公共廁所",
    "refuse collection",
    "垃圾站",
    "latrine",
    "public convenience",
)
# Longer phrases first so "repulse bay" is recorded as well as "repulse".
_PLACES = (
    "repulse bay",
    "deep water bay",
    "wong chuk hang",
    "ap lei chau",
    "pok fu lam",
    "stanley",
    "repulse",
    "aberdeen",
    "shek o",
)


def apply_switches(raw: Any, out: dict[str, Any]) -> None:
    """Copy the catalog on/off switches onto an already defaulted config."""
    if not isinstance(raw, dict):
        return
    for key in ("autoImport", "microBatchEnabled", "enrichEnabled"):
        if key in raw:
            out[key] = bool(raw.get(key))


def enrich_enabled(settings: dict[str, Any] | None) -> bool:
    catalog = (settings or {}).get("catalog") if isinstance(settings, dict) else None
    if isinstance(catalog, dict) and "enrichEnabled" in catalog:
        return bool(catalog.get("enrichEnabled"))
    return True


def describe_limit() -> int:
    """One organisation fewer than the fetch cap, so one bad link can be replaced."""
    from contract_constants import BOARD_CATALOG_DESCRIBE_BATCH_SIZE, BOARD_CATALOG_FETCH_CAP

    spare = max(1, int(BOARD_CATALOG_FETCH_CAP) - 1)
    return max(1, min(int(BOARD_CATALOG_DESCRIBE_BATCH_SIZE), spare))


def drop_row(name: str, url: str = "", address: str = "") -> bool:
    """True when the row is not a family activity, or the link names another place.

    ``address`` is ignored. A Southern street can name a neighbouring area
    (an Aberdeen club can sit on a Wong Chuk Hang road), so only the link
    is compared with the name.
    """
    del address
    blob = str(name or "").casefold()
    if any(marker.casefold() in blob for marker in _NOT_FAMILY):
        return True
    return _place_conflict(name, url)


def page_rejected(text: str, url: str, rules: dict[str, Any] | None) -> bool:
    """True when this page does not name the organisation its link was for.

    A sheet with no URLs still requires any listed name. A listed URL with
    no paired name falls back to those names, so a scheme or ``www``
    difference cannot skip the check.
    """
    if not isinstance(rules, dict):
        return False
    pairs = rules.get("pairs") or []
    wanted = [name for raw, name in pairs if name and _same(raw, url)]
    listed = [str(name) for name in (rules.get("names") or []) if str(name or "").strip()]
    names = (wanted or listed) if rules.get("urls") else listed
    if not names:
        return False
    return not _mentions(text, names)


def failed_count(table: Any, district_id: str) -> int:
    """Failed and parked describes, plus describes cancelled in the last two weeks."""
    import board_store

    did = str(district_id or "").strip().lower()
    count = 0
    cutoff = _iso_ago(days=_CANCEL_WINDOW_DAYS)
    for status in ("failed", "needs_owner"):
        for task in board_store.list_tasks(table, status, limit=_SCAN):
            if _enrich_district(task) == did:
                count += 1
    for task in board_store.list_tasks(table, "cancelled", limit=_SCAN):
        if _own_cancel(task) or _enrich_district(task) != did:
            continue
        if str(task.get("createdAt") or "") >= cutoff:
            count += 1
    return count


def held_claims(table: Any) -> set[str]:
    """Micro-batch claims skipped for 48 hours, or after three cancels in 14 days."""
    import board_store

    recent_cut = _iso_ago(hours=_COOLDOWN_HOURS)
    window_cut = _iso_ago(days=_CANCEL_WINDOW_DAYS)
    recent: set[str] = set()
    counts: dict[str, int] = {}
    for task in board_store.list_tasks(table, "cancelled", limit=_SCAN):
        if _own_cancel(task):
            continue
        key = _micro_claim(task)
        if not key:
            continue
        when = str(task.get("createdAt") or "")
        if when >= recent_cut:
            recent.add(key)
        if when >= window_cut:
            counts[key] = counts.get(key, 0) + 1
    paused = {key for key, n in counts.items() if n >= _FAIL_GAP}
    return recent | paused


def _place_conflict(name: str, link: str) -> bool:
    in_name = _expand(_places(name))
    in_link = _expand(_places(link))
    if not in_name or not in_link:
        return False
    return in_name.isdisjoint(in_link)


def _places(text: str) -> set[str]:
    low = str(text or "").casefold()
    found: set[str] = set()
    for token in _PLACES:
        if re.search(rf"(?<!\w){re.escape(token)}(?!\w)", low):
            found.add(token)
    return found


def _expand(places: set[str]) -> set[str]:
    if "repulse bay" in places:
        return {*places, "repulse"}
    return places


def _mentions(text: str, names: list[str]) -> bool:
    blob = str(text or "").casefold()
    if not blob:
        return False
    for name in names:
        marker = str(name or "").strip()
        if len(marker) >= 3 and marker.casefold() in blob:
            return True
    return False


def _same(left: str, right: str) -> bool:
    key = _page_key(left)
    return bool(key) and key == _page_key(right)


def _page_key(url: str) -> str:
    """Host + path + query, ignoring scheme, www, fragment and a trailing slash."""
    parsed = urlparse(str(url or "").strip())
    host = parsed.netloc.lower()
    if "@" in host:
        host = host.rsplit("@", 1)[-1]
    if host.startswith("www."):
        host = host[4:]
    if not host:
        return ""
    path = parsed.path.rstrip("/") or "/"
    query = parsed.query
    return f"{host}{path}" + (f"?{query}" if query else "")


def _own_cancel(task: dict[str, Any]) -> bool:
    return str(task.get("cancelledBy") or "") in _OWN_CANCEL


def _enrich_district(task: dict[str, Any]) -> str:
    ref = task.get("eventRef") or {}
    if str(ref.get("kind") or "") != "catalog-enrich":
        return ""
    return str(ref.get("districtId") or "").strip().lower()


def _micro_claim(task: dict[str, Any]) -> str:
    ref = task.get("eventRef") or {}
    if str(ref.get("kind") or "") != "catalog-micro-batch":
        return ""
    did = str(ref.get("districtId") or "").strip().lower()
    aid = str(ref.get("areaId") or "").strip().lower()
    if did and aid:
        return f"{did}:{aid}"
    return did


def _iso_ago(*, hours: int = 0, days: int = 0) -> str:
    import board_hk

    when = board_hk.now_hkt() - timedelta(hours=hours, days=days)
    return board_hk.to_iso(when)
