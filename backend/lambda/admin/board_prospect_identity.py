"""Prospect identity: one pipeline row per organisation, and a skip when siutindei already has it."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import board_catalog_candidates
import board_data_api
import board_hk
import board_product
import board_store
from botocore.exceptions import ClientError
from http_common import _log_event

ALREADY_IN_SIUTINDEI = "already in siutindei"
MULTI_LABEL_TLDS = frozenset({"com.hk", "org.hk", "net.hk", "edu.hk", "gov.hk", "idv.hk", "co.uk"})
PUBLIC_MAILBOX_DOMAINS = frozenset(
    {
        "gmail.com",
        "googlemail.com",
        "yahoo.com",
        "hotmail.com",
        "outlook.com",
        "live.com",
        "icloud.com",
        "me.com",
        "qq.com",
        "163.com",
        "126.com",
        "ymail.com",
        "protonmail.com",
    }
)
_LISTED_STATUSES = frozenset({"operational", "closed_temporarily"})


@dataclass(frozen=True)
class UpsertOutcome:
    """Result of a prospect upsert.

    ``row`` is the stored prospect, or None when the organisation was skipped.
    A skip carries ``reason`` and, when the view supplied one, ``organization_id``.
    Iterating yields ``(row, created)`` so existing callers can unpack a write.
    """

    row: dict[str, Any] | None
    created: bool
    reason: str = ""
    organization_id: str = ""

    def __iter__(self) -> Any:
        yield self.row
        yield self.created


def registrable_domain(website: str) -> str:
    raw = str(website or "").strip()
    if not raw:
        return ""
    if "://" not in raw:
        raw = "https://" + raw
    host = (urlparse(raw).hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    if not host or "." not in host:
        return host
    parts = host.split(".")
    if len(parts) >= 3 and ".".join(parts[-2:]) in MULTI_LABEL_TLDS:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def e164_phone(phone: str) -> str:
    digits = re.sub(r"[^\d+]", "", str(phone or ""))
    if not digits:
        return ""
    if digits.startswith("+"):
        return "+" + re.sub(r"\D", "", digits)
    local = re.sub(r"\D", "", digits)
    if len(local) == 8:
        return f"+852{local}"
    if local.startswith("852") and len(local) == 11:
        return f"+{local}"
    return f"+{local}" if local else ""


def dedupe_key(website: str = "", phone: str = "", place_id: str = "") -> str:
    domain = registrable_domain(website)
    if domain:
        return domain
    phone_key = e164_phone(phone)
    if phone_key:
        return phone_key
    pid = str(place_id or "").strip()
    if pid:
        return pid
    return ""


def is_public_mailbox_domain(domain: str) -> bool:
    return str(domain or "").strip().lower() in PUBLIC_MAILBOX_DOMAINS


def _usable_listing_key(key: str) -> str:
    """A name with no real district is not a dedupe key.

    ``name|`` and ``name|unknown`` would otherwise collapse every same-name
    prospect whose district was not mapped.
    """
    text = str(key or "")
    name, sep, district = text.partition("|")
    if not sep or not name or not district or district == "unknown":
        return ""
    return text


def listing_key_for(name: str, district: str) -> str:
    return _usable_listing_key(board_catalog_candidates.listing_key(name, district))


def existing_prospect_id(
    table: Any,
    *,
    website: str,
    phone: str,
    place_id: str,
    email: str,
    name: str,
    district: str,
) -> str | None:
    key = dedupe_key(website, phone, place_id)
    existing = board_store.get_prospect_by_dedupe(table, key) if key else None
    if not existing and email:
        existing = board_store.get_prospect_by_dedupe(table, email)
    if not existing:
        listing = listing_key_for(name, district)
        if listing:
            existing = board_store.get_prospect_by_dedupe(table, listing)
    return existing


def fold_website(stored: str, incoming: str, raw: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Replace the stored website when a new one arrives.

    The previous address is kept under ``otherWebsites`` when the domain
    changes. The returned website is the one the caller indexes.
    """
    stored = str(stored or "").strip()
    incoming = str(incoming or "").strip()
    if not incoming:
        return stored, raw
    stored_domain = registrable_domain(stored)
    incoming_domain = registrable_domain(incoming)
    if stored and stored_domain and incoming_domain and incoming_domain != stored_domain:
        others = [str(item) for item in (raw.get("otherWebsites") or []) if str(item).strip()]
        if stored not in others:
            others.append(stored)
        raw = {**raw, "otherWebsites": others}
    return incoming, raw


def _canon_district(value: str) -> str:
    text = str(value or "").strip()
    if not text or text.lower() == "unknown":
        return ""
    mapped = board_hk.district_from_address(text)
    if mapped and mapped != "unknown":
        return mapped
    labels = {label for _, label in board_hk.HK_DISTRICTS}
    if text in labels:
        return text
    return ""


def _known_row(row: dict[str, Any]) -> bool:
    """True for a listed, approved organisation.

    A missing flag means the view already applied the filter. An explicit
    ``has_listing`` false, or a review status other than approved, is an
    abandoned or unlisted sign-up and must not block prospecting.
    """
    if row.get("has_listing") is False:
        return False
    review = str(row.get("review_status") or "")
    if review and review != "approved":
        return False
    status = str(row.get("status") or "")
    if status and status not in _LISTED_STATUSES:
        return False
    return True


def match_organisation(rows: list[dict[str, Any]], name: str, district: str) -> list[str] | None:
    """Organisation ids already in siutindei for this name, or None when it is not a skip.

    Every activity district counts, so a second branch is a skip too.
    A district on both sides must match. An unknown prospect district skips
    only when exactly one organisation has that name.
    """
    want = board_catalog_candidates.norm_name(board_hk.brand(name))
    if not want:
        return None
    prospect_district = _canon_district(district)
    order: list[str] = []
    districts: dict[str, set[str]] = {}
    for row in rows:
        if not _known_row(row):
            continue
        if board_catalog_candidates.norm_name(board_hk.brand(str(row.get("name") or ""))) != want:
            continue
        org_id = str(row.get("organization_id") or row.get("organizationId") or "")
        if org_id not in districts:
            districts[org_id] = set()
            order.append(org_id)
        area = _canon_district(str(row.get("district") or ""))
        if area:
            districts[org_id].add(area)
    if not order:
        return None
    if not prospect_district:
        if len(order) == 1:
            return [order[0]]
        return None
    matched = [org_id for org_id in order if prospect_district in districts[org_id]]
    return matched or None


def tool_raw(args: dict[str, Any]) -> dict[str, Any] | None:
    raw: dict[str, Any] = {}
    for key in ("lat", "lng", "latitude", "longitude", "address"):
        if args.get(key) not in (None, ""):
            raw[key] = args[key]
    return raw or None


def _coords(raw: dict[str, Any]) -> tuple[Any, Any]:
    return raw.get("lat", raw.get("latitude")), raw.get("lng", raw.get("longitude"))


def known_organisation(table: Any, *, name: str, district: str, raw: dict[str, Any] | None) -> dict[str, Any] | None:
    """Skip payload when the listing mirror or the organisation view already has this name.

    A Data API or cache-write failure is logged and returns None so the caller
    still creates the row. The mirror check has already run.
    """
    body = raw or {}
    listing = listing_key_for(name, district)
    if listing and board_store.get_listing_mirror(table, listing):
        return {"reason": ALREADY_IN_SIUTINDEI, "created": False}
    lat, lng = _coords(body)
    geo = board_catalog_candidates.geohash_approx(lat, lng)
    if geo and board_store.get_listing_mirror(table, f"geo|{geo}"):
        return {"reason": ALREADY_IN_SIUTINDEI, "created": False}
    try:
        rows = board_product.load_organisations(table)
    except (board_product.ProductError, board_data_api.DataApiError, ClientError) as exc:
        _log_event("warning", tag="board_prospect_org_lookup_failed", error=str(exc)[:200])
        return None
    matched = match_organisation(rows, name, district)
    if not matched:
        return None
    payload: dict[str, Any] = {"reason": ALREADY_IN_SIUTINDEI, "created": False}
    if matched[0]:
        payload["organizationId"] = matched[0]
    return payload


def upsert_from_tool(table: Any, args: dict[str, Any]) -> dict[str, Any]:
    """Staff-tool payload. A skip has no prospect object."""
    import board_prospects

    try:
        outcome = board_prospects.upsert(
            table,
            name=str(args.get("name") or ""),
            type=str(args.get("type") or "provider"),
            district=str(args.get("district") or ""),
            source=str(args.get("source") or "staff"),
            website=str(args.get("website") or ""),
            phone=str(args.get("phone") or ""),
            email=str(args.get("email") or ""),
            place_id=str(args.get("placeId") or args.get("place_id") or ""),
            raw=tool_raw(args),
        )
    except board_prospects.ProspectError as exc:
        return {"error": str(exc)}
    if outcome.reason == ALREADY_IN_SIUTINDEI:
        result: dict[str, Any] = {"created": False, "reason": ALREADY_IN_SIUTINDEI}
        if outcome.organization_id:
            result["organizationId"] = outcome.organization_id
        return result
    return {"prospect": board_prospects.mask_row(table, outcome.row or {}), "created": outcome.created}
