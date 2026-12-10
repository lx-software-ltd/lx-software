"""Replace the live LinkedIn address on a draft or a post that is already published.

A different share or ugcPost id drops the stored counts. The next analytics
pass then reads the live post instead of the one that was deleted.
"""

from __future__ import annotations

import re
import urllib.parse
from typing import Any

import board_store
import linkedin_store
from linkedin_store import LinkedInError

SHARE_URN = re.compile(r"urn:li:(?:share|ugcPost):\d+")
_ANALYTICS_URL_ERROR = "Paste a linkedin.com URL that contains urn:li:share: or urn:li:ugcPost:."


def share_urn(text: str) -> str:
    found = SHARE_URN.search(urllib.parse.unquote(text or ""))
    return found.group(0) if found else ""


def platform_share_urn(platform: dict[str, Any]) -> str:
    stored = str(platform.get("urn") or "")
    if SHARE_URN.fullmatch(stored):
        return stored
    return share_urn(f"{stored} {platform.get('url') or ''}")


def mark_posted(table: Any, post_id: str, url: str) -> dict[str, Any]:
    doc = linkedin_store.get_post(table, post_id)
    if not doc:
        raise LinkedInError("post not found")
    if str(doc.get("status") or "") == "archived":
        raise LinkedInError("That post is archived.")
    link = str(url or "").strip()
    if not link.startswith("https://www.linkedin.com/") and not link.startswith("https://linkedin.com/"):
        raise LinkedInError("Paste the linkedin.com URL of the live post.")
    previous = _g if isinstance(_g := doc.get("platform"), dict) else {}
    manual = _g if isinstance(_g := doc.get("manual"), dict) else {}
    had_manual = isinstance(doc.get("manual"), dict)
    previous_urn = platform_share_urn(previous)
    next_urn = share_urn(link)
    was_published = str(doc.get("status") or "") == "published"
    if was_published and not next_urn:
        raise LinkedInError(_ANALYTICS_URL_ERROR)
    changed = next_urn != previous_urn
    if was_published and not changed:
        return _same_id(table, doc, previous, manual, had_manual, link, next_urn)
    now = board_store.now_iso()
    if was_published:
        return _relink(table, doc, previous, had_manual, link, next_urn, now)
    return _first_mark(table, doc, link, next_urn, now)


def _same_id(
    table: Any,
    doc: dict[str, Any],
    previous: dict[str, Any],
    manual: dict[str, Any],
    had_manual: bool,
    link: str,
    next_urn: str,
) -> dict[str, Any]:
    """Keep times, channel, and counts when the live id is unchanged."""
    url_changed = link != str(previous.get("url") or "")
    urn_missing = bool(next_urn) and next_urn != str(previous.get("urn") or "")
    if not url_changed and not urn_missing and (not had_manual or link == str(manual.get("url") or "")):
        return doc
    platform = {**previous, "url": link}
    if next_urn:
        platform["urn"] = next_urn
    doc["platform"] = platform
    if had_manual:
        doc["manual"] = {**manual, "url": link}
    return linkedin_store.put_post(table, doc)


def _relink(
    table: Any,
    doc: dict[str, Any],
    previous: dict[str, Any],
    had_manual: bool,
    link: str,
    next_urn: str,
    now: str,
) -> dict[str, Any]:
    """Replace the live id on a published row without rewriting destination from Settings."""
    channel = str(doc.get("channel") or "profile")
    if channel not in ("page", "profile"):
        channel = "profile"
    published_at = str(previous.get("publishedAt") or "") or now
    platform: dict[str, Any] = {"url": link, "publishedAt": published_at}
    if next_urn:
        platform["urn"] = next_urn
    org = str(previous.get("organizationId") or "")
    if org:
        platform["organizationId"] = org
    doc["status"] = "published"
    doc["channel"] = channel
    doc["platform"] = platform
    if had_manual:
        manual = _g if isinstance(_g := doc.get("manual"), dict) else {}
        posted_at = str(manual.get("postedAt") or "") or now
        doc["manual"] = {"postedAt": posted_at, "url": link}
    doc.pop("metrics", None)
    return linkedin_store.put_post(table, doc)


def _first_mark(table: Any, doc: dict[str, Any], link: str, next_urn: str, now: str) -> dict[str, Any]:
    """First Mark posted from a draft. Destination still follows the current connection."""
    connection = linkedin_store.load_connection(table)
    org = str(connection.get("organizationId") or "") if connection.get("channel") == "page" else ""
    doc["status"] = "published"
    doc["manual"] = {"postedAt": now, "url": link}
    doc["slotAt"] = str(doc.get("slotAt") or "") or now
    platform: dict[str, Any] = {"url": link, "publishedAt": now}
    if next_urn:
        platform["urn"] = next_urn
    if org:
        platform["organizationId"] = org
        doc["channel"] = "page"
    doc["platform"] = platform
    return linkedin_store.put_post(table, doc)
