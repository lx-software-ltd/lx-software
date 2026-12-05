"""Stops that keep catalog duties from opening sheets the founder will cancel."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

_COOLDOWN_HOURS = 48
_FAIL_GAP = 3
_CANCEL_WINDOW_DAYS = 14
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
    """One fetch per organisation, and not more fetches than the catalog cap."""
    from contract_constants import BOARD_CATALOG_DESCRIBE_BATCH_SIZE, BOARD_CATALOG_FETCH_CAP

    return max(1, min(int(BOARD_CATALOG_DESCRIBE_BATCH_SIZE), int(BOARD_CATALOG_FETCH_CAP)))


def drop_row(name: str, url: str = "", address: str = "") -> bool:
    """True when the row is not a family activity, or the link names another place."""
    blob = str(name or "").casefold()
    if any(marker.casefold() in blob for marker in _NOT_FAMILY):
        return True
    return _place_conflict(name, f"{url} {address}")


def page_rejected(text: str, url: str, rules: dict[str, Any] | None) -> bool:
    """True when this page does not name the organisation its link was for.

    A sheet with no URLs still requires any listed name, which is the
    previous check. A listed URL with no paired name is accepted.
    """
    if not isinstance(rules, dict):
        return False
    pairs = rules.get("pairs") or []
    wanted = [name for raw, name in pairs if name and _same(raw, url)]
    names = (
        wanted if rules.get("urls") else [str(name) for name in (rules.get("names") or []) if str(name or "").strip()]
    )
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
        for task in board_store.list_tasks(table, status, limit=200):
            if _enrich_district(task) == did:
                count += 1
    for task in board_store.list_tasks(table, "cancelled", limit=200):
        if _enrich_district(task) != did:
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
    for task in board_store.list_tasks(table, "cancelled", limit=200):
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
    return {token for token in _PLACES if token in low}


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
    return str(left or "").strip().rstrip("/").casefold() == str(right or "").strip().rstrip("/").casefold()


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
