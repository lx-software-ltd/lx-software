"""Who speaks in a stand-up, and the line the minutes use for everyone else.

Daily voices are three: the chair, growth, and product and operations.
Product and operations is the operating officer. The product officer is
called when an agenda item is about the catalog or the product. Finance,
security and information speak only when a line is crossed. Technology
speaks only when an agenda item is about code. A deep dive keeps the
whole roster.
"""

from __future__ import annotations

import re
from typing import Any

STANDING = ("ceo", "cmo", "coo")
_CODE = re.compile(r"\b(code|deploy|bug|repository|pull request|staging|github)\b", re.I)
_PRIVACY = re.compile(r"\b(privacy|pdpo|personal data)\b", re.I)
_PRODUCT = re.compile(r"\b(catalog|product|listing|roadmap)\b", re.I)


def about_code(agenda: list[dict[str, Any]]) -> bool:
    blob = " ".join(f"{item.get('title') or ''} {item.get('question') or ''}" for item in agenda)
    return bool(_CODE.search(blob))


def about_product(agenda: list[dict[str, Any]]) -> bool:
    blob = " ".join(f"{item.get('title') or ''} {item.get('question') or ''}" for item in agenda)
    return bool(_PRODUCT.search(blob))


def about_privacy(agenda: list[dict[str, Any]], sheet: dict[str, Any]) -> bool:
    if (sheet.get("signals") or {}).get("privacy"):
        return True
    blob = " ".join(f"{item.get('title') or ''} {item.get('question') or ''}" for item in agenda)
    return bool(_PRIVACY.search(blob))


def speakers(doc: dict[str, Any]) -> tuple[list[str], list[dict[str, str]]]:
    """Return ``(present ids in roster order, absent rows with a reason)``."""
    roster = [str(row.get("id") or "") for row in doc.get("roster") or [] if row.get("id")]
    if str(doc.get("mode") or "standup") == "deepDive":
        return roster, []
    raw_sheet = doc.get("factSheet")
    sheet: dict[str, Any] = raw_sheet if isinstance(raw_sheet, dict) else {}
    raw_signals = sheet.get("signals")
    signals: dict[str, Any] = raw_signals if isinstance(raw_signals, dict) else {}
    agenda = [item for item in doc.get("agenda") or [] if isinstance(item, dict)]
    wanted = set(STANDING)
    reasons: dict[str, str] = {}
    if signals.get("costOverCap"):
        wanted.add("cfo")
    else:
        reasons["cfo"] = "Cost is inside the cap."
    if signals.get("securityFinding"):
        wanted.add("ciso")
    else:
        reasons["ciso"] = "No security finding."
    if about_privacy(agenda, sheet):
        wanted.add("cio")
    else:
        reasons["cio"] = "No privacy question."
    if about_code(agenda):
        wanted.add("cto")
    else:
        reasons["cto"] = "No agenda item is about code."
    if about_product(agenda):
        wanted.add("cpo")
    else:
        reasons["cpo"] = "Product and operations is one voice."
    chair = str(doc.get("chair") or "")
    if chair:
        wanted.add(chair)
        reasons.pop(chair, None)
    present = [persona_id for persona_id in roster if persona_id in wanted]
    names = {
        str(row.get("id")): str(row.get("displayName") or row.get("shortName") or row.get("id"))
        for row in doc.get("roster") or []
    }
    absent = [
        {
            "id": persona_id,
            "displayName": names.get(persona_id, persona_id),
            "reason": reasons.get(persona_id, "Not called."),
        }
        for persona_id in roster
        if persona_id not in wanted
    ]
    return present, absent
