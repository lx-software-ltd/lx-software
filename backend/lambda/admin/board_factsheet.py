"""The shared fact sheet for one meeting.

One deterministic pass reads the pack that prepare already built and stores
the slice the later memo cycle reads. A stand-up does not look the same
facts up again.
"""

from __future__ import annotations

import json
import re
from typing import Any

import board_budget
import board_context
import board_personas
import board_store
from contract_constants import BOARD_REPO_SNAPSHOT_STALE_SECONDS

_KEYS = (
    "openActions",
    "pendingApprovals",
    "mail",
    "aws",
    "security",
    "staffDelivered",
    "staffInFlight",
    "finance",
    "web",
    "meta",
    "catalog",
    "founderCalendar",
)
_PRIVACY = re.compile(r"\b(privacy|pdpo|personal data)\b", re.I)


def signals(pack: dict[str, Any], settings: dict[str, Any]) -> dict[str, bool]:
    raw_aws = pack.get("aws")
    aws: dict[str, Any] = raw_aws if isinstance(raw_aws, dict) else {}
    raw_security = pack.get("security")
    security: dict[str, Any] = raw_security if isinstance(raw_security, dict) else {}
    try:
        spent = float(aws.get("totalUsd") or 0)
    except (TypeError, ValueError):
        spent = 0.0
    try:
        cap = float(settings.get("dailyBudgetUsd") or 0)
    except (TypeError, ValueError):
        cap = 0.0
    try:
        high = int(security.get("openHighOrCritical") or 0)
    except (TypeError, ValueError):
        high = 0
    blob = json.dumps({"mail": pack.get("mail"), "security": security}, default=str)
    return {
        "costOverCap": cap > 0 and spent > cap,
        "securityFinding": high > 0,
        "privacy": bool(_PRIVACY.search(blob)),
    }


def freeze(pack: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
    sheet: dict[str, Any] = {key: pack.get(key) for key in _KEYS}
    sheet["signals"] = signals(pack, settings)
    sheet["text"] = render(sheet)
    return sheet


def render(sheet: dict[str, Any]) -> str:
    flags = sheet.get("signals") or {}
    lines = [
        "FACT SHEET",
        (
            "Cost over cap: "
            + ("yes" if flags.get("costOverCap") else "no")
            + ". Security finding: "
            + ("yes" if flags.get("securityFinding") else "no")
            + ". Privacy question: "
            + ("yes" if flags.get("privacy") else "no")
            + "."
        ),
    ]
    actions = sheet.get("openActions") or []
    if isinstance(actions, list) and actions:
        lines.append(f"Open actions: {len(actions)}.")
    approvals = sheet.get("pendingApprovals") or []
    if isinstance(approvals, list):
        lines.append(f"Pending approvals: {len(approvals)}.")
    return "\n".join(lines)[:4000]


def for_persona(text: str, persona_id: str) -> str:
    """The repository snapshot goes only to the technology lens."""
    if persona_id == "cto" or "Repository snapshot" not in text:
        return text
    kept: list[str] = []
    skip = False
    for line in text.splitlines():
        if line.startswith("--- Repository snapshot"):
            skip = True
            continue
        if skip and (line.startswith("--- ") or line.startswith("===== END")):
            skip = False
        if not skip:
            kept.append(line)
    return "\n".join(kept)


def prepare(table: Any, doc: dict[str, Any]) -> dict[str, Any]:
    settings = board_store.load_settings(table)
    board_context.refresh_repo_snapshot_if_stale(table, settings, max_age_seconds=BOARD_REPO_SNAPSHOT_STALE_SECONDS)
    charter = board_store.load_charter(table)
    roster = board_personas.effective_roster(board_store.load_member_overrides(table))
    pack = board_context.build_context_pack(table, settings, roster=roster)
    sheet = freeze(pack, settings)
    text = sheet["text"] + "\n\n" + str(pack["text"])
    out = {
        **doc,
        "contextPackText": text,
        "contextPackHash": pack["hash"],
        "contextPackChars": len(text),
        "factSheet": sheet,
        "charter": charter,
        "roster": [
            {
                "id": profile["id"],
                "displayName": profile["displayName"],
                "title": profile["title"],
                "shortName": profile["shortName"],
                "profileHash": profile["profileHash"],
            }
            for profile in roster
        ],
        "memberProfileHashes": board_personas.roster_hashes(roster),
        "models": {
            "standup": board_budget.model_for("standup", settings),
            "deepDive": board_budget.model_for("deepDive", settings),
        },
        "updatedAt": board_store.now_iso(),
    }
    board_store.put_meeting(table, out)
    return out
