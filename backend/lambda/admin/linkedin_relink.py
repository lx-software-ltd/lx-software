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

_SHARE_URN = re.compile(r"urn:li:(?:share|ugcPost):\d+")


def share_urn(text: str) -> str:
    found = _SHARE_URN.search(urllib.parse.unquote(text or ""))
    return found.group(0) if found else ""


def mark_posted(table: Any, post_id: str, url: str) -> dict[str, Any]:
    doc = linkedin_store.get_post(table, post_id)
    if not doc:
        raise LinkedInError("post not found")
    if str(doc.get("status") or "") == "archived":
        raise LinkedInError("That post is archived.")
    link = str(url or "").strip()
    if not link.startswith("https://www.linkedin.com/") and not link.startswith("https://linkedin.com/"):
        raise LinkedInError("Paste the linkedin.com URL of the live post.")
    previous = doc.get("platform") if isinstance(doc.get("platform"), dict) else {}
    manual = doc.get("manual") if isinstance(doc.get("manual"), dict) else {}
    previous_urn = share_urn(f"{previous.get('urn') or ''} {previous.get('url') or ''}")
    next_urn = share_urn(link)
    changed = next_urn != previous_urn
    now = board_store.now_iso()
    published_at = str(previous.get("publishedAt") or "")
    posted_at = str(manual.get("postedAt") or "")
    if changed or not published_at:
        published_at = now
    if changed or not posted_at:
        posted_at = now
    connection = linkedin_store.load_connection(table)
    org = str(connection.get("organizationId") or "") if connection.get("channel") == "page" else ""
    doc["status"] = "published"
    doc["manual"] = {"postedAt": posted_at, "url": link}
    doc["slotAt"] = str(doc.get("slotAt") or "") or now
    platform: dict[str, Any] = {"url": link, "publishedAt": published_at}
    if next_urn:
        platform["urn"] = next_urn
    if org:
        platform["organizationId"] = org
        doc["channel"] = "page"
    doc["platform"] = platform
    if changed:
        doc.pop("metrics", None)
    return linkedin_store.put_post(table, doc)
