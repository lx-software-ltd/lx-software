"""Who speaks in a stand-up, and the line the minutes use for everyone else.

Daily voices are three: the chair, growth, and product and operations.
Product and operations is the operating officer. The product officer is
called when an agenda item is about the roadmap, a feature, or pricing.
Finance and security speak the day a signal turns true, and again only
when the figure moves. At most four people speak. A deep dive keeps the
whole roster.
"""

from __future__ import annotations

import re
from typing import Any

STANDING = ("ceo", "cmo", "coo")
_CODE = re.compile(r"\b(code|deploy|bug|repository|pull request|staging|github)\b", re.I)
_PRIVACY = re.compile(r"\b(privacy|pdpo|personal data)\b", re.I)
_PRODUCT = re.compile(r"\b(roadmap|feature|pricing)\b", re.I)
_EXTRA = ("cfo", "ciso", "cto", "cio", "cpo")
_SPEAKER_CAP = 4


def about_code(agenda: list[dict[str, Any]]) -> bool:
    blob = " ".join(f"{item.get('title') or ''} {item.get('question') or ''}" for item in agenda)
    return bool(_CODE.search(blob))


def about_product(agenda: list[dict[str, Any]]) -> bool:
    blob = " ".join(f"{item.get('title') or ''} {item.get('question') or ''}" for item in agenda)
    return bool(_PRODUCT.search(blob))


def about_privacy(agenda: list[dict[str, Any]], sheet: dict[str, Any]) -> bool:
    del sheet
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
    called: dict[str, str] = {}
    figure = _aws_figure(sheet, bool(signals.get("costOverCap")))
    if _call_lens(
        doc, "cfo", figure, bool(signals.get("costOverCap")), _founder_asked(agenda, ("aws", "cost", "finance"))
    ):
        wanted.add("cfo")
        called["cfo"] = "Cost crossed the cap, or the figure moved, or the founder asked."
    else:
        reasons["cfo"] = (
            "Cost is inside the cap." if not signals.get("costOverCap") else "Cost is unchanged since yesterday."
        )
    finding = bool(signals.get("securityFinding"))
    if _call_lens(doc, "ciso", 1.0 if finding else 0.0, finding, False):
        wanted.add("ciso")
        called["ciso"] = "A security finding is open."
    elif finding:
        reasons["ciso"] = "The finding is unchanged since yesterday."
    else:
        reasons["ciso"] = "No security finding."
    if about_privacy(agenda, sheet):
        wanted.add("cio")
        called["cio"] = "The agenda asks a privacy question."
    else:
        reasons["cio"] = "No privacy question."
    if about_code(agenda):
        wanted.add("cto")
        called["cto"] = "An agenda item is about code."
    else:
        reasons["cto"] = "No agenda item is about code."
    if about_product(agenda):
        wanted.add("cpo")
        called["cpo"] = "An agenda item is about the roadmap, a feature, or pricing."
    else:
        reasons["cpo"] = "Product and operations is one voice."
    chair = str(doc.get("chair") or "")
    if chair:
        wanted.add(chair)
        reasons.pop(chair, None)
    standing = {persona_id for persona_id in wanted if persona_id in STANDING or persona_id == chair}
    extras = [persona_id for persona_id in _EXTRA if persona_id in wanted and persona_id not in standing]
    for persona_id in extras[max(0, _SPEAKER_CAP - len(standing)) :]:
        wanted.discard(persona_id)
        called.pop(persona_id, None)
        reasons[persona_id] = "Four speakers are already in the room."
    present = [persona_id for persona_id in roster if persona_id in wanted]
    names = {
        str(row.get("id")): str(row.get("displayName") or row.get("shortName") or row.get("id"))
        for row in doc.get("roster") or []
    }
    doc["lensCalled"] = [
        {"id": persona_id, "displayName": names.get(persona_id, persona_id), "reason": called[persona_id]}
        for persona_id in present
        if persona_id in called
    ]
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


def _aws_figure(sheet: dict[str, Any], over: bool) -> float:
    raw_aws = sheet.get("aws")
    aws = raw_aws if isinstance(raw_aws, dict) else {}
    figure = aws.get("totalUsd")
    if figure is None:
        return 1.0 if over else 0.0
    try:
        return float(figure)
    except (TypeError, ValueError):
        return 1.0 if over else 0.0


def _founder_asked(agenda: list[dict[str, Any]], words: tuple[str, ...]) -> bool:
    blob = " ".join(f"{item.get('title') or ''} {item.get('question') or ''}" for item in agenda).lower()
    return any(word in blob for word in words)


def _call_lens(doc: dict[str, Any], key: str, figure: float, active: bool, founder_asked: bool) -> bool:
    """True the day a signal turns on, when its figure moves by more than 10 percent, or the founder asks."""
    memory = doc.get("lensMemory")
    if not isinstance(memory, dict):
        memory = {}
        doc["lensMemory"] = memory
    prev = memory.get(key) if isinstance(memory.get(key), dict) else None
    memory[key] = {"figure": figure, "active": bool(active)}
    if founder_asked and active:
        return True
    if not active:
        return False
    if prev is None or not prev.get("active"):
        return True
    try:
        old = float(prev.get("figure"))
    except (TypeError, ValueError):
        return True
    if old == 0:
        return figure != 0
    return abs(figure - old) / abs(old) > 0.10
