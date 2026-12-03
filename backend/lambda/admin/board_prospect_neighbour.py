"""Neighbourhood label for a pipeline prospect (Stanley inside Southern)."""

from __future__ import annotations

from typing import Any

import board_catalog_focus
import board_hk


def neighbour_label(row: dict[str, Any]) -> str:
    """Neighbourhood display name, such as Stanley, else empty.

    A stored ``neighbour`` is shown when it still belongs to the row's
    district. Otherwise the catalog area named by the address, an area id,
    coordinates, or a district argument that is itself a neighbourhood.
    Stanley maps to Southern; the word Southern is not a neighbourhood.
    Stanley Street in Central is not Stanley.
    """
    district_text = str(row.get("district") or "").strip()
    stored = str(row.get("neighbour") or "").strip()
    if stored and _fits_district(stored, district_text):
        return stored
    raw = _g if isinstance(_g := row.get("raw"), dict) else {}
    hinted: dict[str, Any] = {}
    for key in ("address", "addressEn", "addressZh", "area", "lat", "lng", "latitude", "longitude"):
        value = row.get(key)
        if value in (None, ""):
            value = raw.get(key)
        if value not in (None, ""):
            hinted[key] = value
    canonical = board_hk.canonical_district(district_text) if district_text else "unknown"
    if canonical != "unknown":
        hinted["district"] = canonical
    elif district_text:
        hinted["district"] = district_text
    if district_text and district_text.lower() != str(hinted.get("district") or "").lower():
        hinted["address"] = f"{hinted.get('address') or ''} {district_text}".strip()
    area = board_catalog_focus.area_by_id(board_catalog_focus.area_for(hinted))
    if not area:
        return ""
    claimed = str(hinted.get("district") or "")
    if claimed and claimed != "unknown" and str(area.get("district") or "") != claimed:
        return ""
    return str(area.get("name") or "")


def _fits_district(name: str, district: str) -> bool:
    """True when a stored neighbourhood still sits in the row's district.

    An unknown district, or a name that is not a catalog area, is left as stored.
    Stanley in Sha Tin is not shown.
    """
    area = board_catalog_focus.area_by_id(board_catalog_focus.area_from_text(name))
    if not area:
        return True
    claimed = board_hk.canonical_district(district) if str(district or "").strip() else "unknown"
    if claimed in {"", "unknown"}:
        return True
    return str(area.get("district") or "") == claimed


def neighbour_for_upsert(district: str, raw: dict[str, Any] | None) -> str:
    """Neighbourhood implied by the district argument and the raw address."""
    body = raw if isinstance(raw, dict) else {}
    return neighbour_label({"district": district, "address": body.get("address") or "", "raw": body})


def stored_neighbour(district_input: str, district: str, raw: dict[str, Any] | None, previous: str) -> str:
    """Neighbourhood to keep on upsert.

    A new neighbourhood replaces the stored one. A place that names none
    keeps the stored name when it still sits in the canonical district.
    An update with no district and no address leaves the stored name.
    """
    body = raw if isinstance(raw, dict) else {}
    fresh = neighbour_for_upsert(district_input, body)
    if fresh:
        return fresh
    kept = str(previous or "").strip()
    named = (
        str(district_input or "").strip()
        or str(body.get("address") or "").strip()
        or str(body.get("area") or "").strip()
    )
    if not named:
        return kept
    area = board_catalog_focus.area_by_id(board_catalog_focus.area_from_text(kept)) if kept else None
    if area and str(area.get("district") or "") == district:
        return kept
    return ""
