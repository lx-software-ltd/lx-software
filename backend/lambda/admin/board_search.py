"""Search Console reads for the web tool. D5.

Uses the Analytics service account. ``SEARCH_CONSOLE_SITE`` is
``sc-domain:example.com`` or an https origin, with an optional path.
Clicks are the last seven days ending yesterday. Sitemap URLs are the
``web`` rows' ``submitted`` count. The deprecated ``indexed`` field is
ignored, image rows are not counted, and a sitemap index is not added
to its children. Until a reading for this site is stored, the scoreboard
stays on "needs D5".
"""

from __future__ import annotations

import os
import re
from datetime import date, timedelta
from typing import Any
from urllib.parse import quote

import board_store
import board_web
from contract_constants import BOARD_WEB_CACHE_TTL_HOURS
from http_common import _log_event

ORIGIN = "https://www.googleapis.com/webmasters/v3"
CACHE = "web:search"
_DOMAIN = re.compile(r"^sc-domain:[a-z0-9.-]+$", re.IGNORECASE)
_ORIGIN = re.compile(r"^https://[a-z0-9.-]+(?:/[A-Za-z0-9._~:/@!$&'()*+,;=%-]*)?$", re.IGNORECASE)


def site() -> str:
    raw = (os.environ.get("SEARCH_CONSOLE_SITE") or "").strip()
    if _DOMAIN.fullmatch(raw):
        return raw.lower()
    if not _ORIGIN.fullmatch(raw):
        return ""
    rest = raw[len("https://") :]
    host, slash, path = rest.partition("/")
    normalized = "https://" + host.lower()
    if slash:
        path = path[:-1] if path.endswith("/") else path
        if path:
            normalized += "/" + path
    return normalized


def configured() -> bool:
    return bool(site()) and board_web.sa_configured()


def cached_totals(table: Any) -> tuple[int | None, int | None] | None:
    """Clicks and sitemap URLs for the configured site.

    ``None`` means Google has not answered for this site. A stored reading
    from another site is ignored. Either number inside the pair can still
    be missing when that half of the read failed.
    """
    hit = board_store.get_cache(table, CACHE)
    payload = hit.get("payload") if isinstance(hit, dict) else None
    if not isinstance(payload, dict) or payload.get("site") != site():
        return None
    return _whole(payload.get("clicks")), _whole(payload.get("sitemapUrls"))


def fetch() -> dict[str, Any]:
    site_url = site()
    if not site_url:
        raise board_web.WebError("SEARCH_CONSOLE_SITE is not set.")
    encoded = quote(site_url, safe="")
    start, end = _window()
    data = board_web._google(  # noqa: SLF001 - one Google client for the analytics account
        "POST",
        f"{ORIGIN}/sites/{encoded}/searchAnalytics/query",
        body={
            "startDate": start,
            "endDate": end,
            "rowLimit": 1,
            "dataState": "all",
        },
    )
    row = _first(data.get("rows"))
    return {
        "site": site_url,
        "startDate": start,
        "endDate": end,
        "clicks": _count(row.get("clicks")),
        "impressions": _count(row.get("impressions")),
        "sitemapUrls": _sitemap_urls(encoded),
    }


def refresh(table: Any) -> dict[str, str]:
    if not configured():
        return {CACHE: "skipped"}
    try:
        payload = fetch()
    except board_web.WebError as exc:
        _log_event("warning", tag="board_search_refresh_failed", error=str(exc)[:200])
        return {CACHE: str(exc)[:200]}
    _store(table, payload)
    return {CACHE: "ok"}


def op_search(ctx: Any, args: dict[str, Any]) -> dict[str, Any]:
    del args
    if not site():
        raise board_web.WebError("SEARCH_CONSOLE_SITE is not set.")
    hit = board_store.get_cache(ctx.table, CACHE)
    payload = hit.get("payload") if isinstance(hit, dict) else None
    if isinstance(hit, dict) and isinstance(payload, dict) and payload.get("site") == site():
        return {**payload, "cached": True, "fetchedAt": hit.get("fetchedAt")}
    stored = _store(ctx.table, fetch())
    return {**stored, "cached": False}


def _store(table: Any, payload: dict[str, Any]) -> dict[str, Any]:
    doc = board_store.put_cache(table, CACHE, payload, ttl_seconds=BOARD_WEB_CACHE_TTL_HOURS * 3600)
    return {**payload, "fetchedAt": doc.get("fetchedAt")}


def _window() -> tuple[str, str]:
    import board_hk

    end = date.fromisoformat(board_hk.today_hkt()) - timedelta(days=1)
    start = end - timedelta(days=6)
    return start.isoformat(), end.isoformat()


def _sitemap_urls(encoded: str) -> int | None:
    try:
        data = board_web._google("GET", f"{ORIGIN}/sites/{encoded}/sitemaps")  # noqa: SLF001
    except board_web.WebError as exc:
        _log_event("warning", tag="board_search_sitemaps_failed", error=str(exc)[:200])
        return None
    sitemaps = [row for row in data.get("sitemap") or [] if isinstance(row, dict)]
    indexes = [row for row in sitemaps if row.get("isSitemapsIndex")]
    chosen = indexes or sitemaps
    total = 0
    seen = False
    for row in chosen:
        for content in row.get("contents") or []:
            if not isinstance(content, dict) or str(content.get("type") or "") != "web":
                continue
            number = _whole(content.get("submitted"))
            if number is None:
                continue
            total += number
            seen = True
    return total if seen else None


def _first(rows: Any) -> dict[str, Any]:
    if isinstance(rows, list) and rows and isinstance(rows[0], dict):
        return rows[0]
    return {}


def _count(value: Any) -> int:
    number = _whole(value)
    return 0 if number is None else number


def _whole(value: Any) -> int | None:
    if isinstance(value, bool) or value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
