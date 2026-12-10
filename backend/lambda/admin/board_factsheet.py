"""The shared fact sheet for one meeting.

One deterministic pass reads the pack that prepare already built and stores
the slice the later memo cycle reads. A stand-up does not look the same
facts up again.
"""

from __future__ import annotations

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
# The programme's tools cap is HKD 2,000 a month. 441.81 USD was about HKD 3,446.
USD_TO_HKD = 7.8
TOOLS_CAP_HKD = 2000.0
# One stand-up stays under this many prompt tokens. Four characters is one token.
STANDUP_TOKEN_LIMIT = 300_000


def signals(pack: dict[str, Any], settings: dict[str, Any]) -> dict[str, bool]:
    """Cost is last month's AWS bill against the monthly tools cap, not the daily model budget."""
    del settings
    raw_aws = pack.get("aws")
    aws: dict[str, Any] = raw_aws if isinstance(raw_aws, dict) else {}
    raw_security = pack.get("security")
    security: dict[str, Any] = raw_security if isinstance(raw_security, dict) else {}
    try:
        spent_usd = float(aws.get("totalUsd") or 0)
    except (TypeError, ValueError):
        spent_usd = 0.0
    try:
        high = int(security.get("openHighOrCritical") or 0)
    except (TypeError, ValueError):
        high = 0
    return {
        "costOverCap": spent_usd * USD_TO_HKD > TOOLS_CAP_HKD,
        "securityFinding": high > 0,
        "privacy": False,
    }


def freeze(pack: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
    sheet: dict[str, Any] = {key: pack.get(key) for key in _KEYS}
    sheet["signals"] = signals(pack, settings)
    sheet["text"] = render(sheet)
    return sheet


def _titles(rows: Any, limit: int = 8) -> list[str]:
    found: list[str] = []
    if not isinstance(rows, list):
        return found
    for row in rows:
        title = ""
        if isinstance(row, dict):
            title = str(row.get("title") or row.get("summary") or "")
        elif isinstance(row, str):
            title = row
        title = " ".join(title.split())
        if title:
            found.append(title[:120])
        if len(found) >= limit:
            break
    return found


def render(sheet: dict[str, Any]) -> str:
    flags = sheet.get("signals") or {}
    raw_aws = sheet.get("aws")
    aws: dict[str, Any] = raw_aws if isinstance(raw_aws, dict) else {}
    try:
        spent_usd = float(aws.get("totalUsd") or 0)
    except (TypeError, ValueError):
        spent_usd = 0.0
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
        f"AWS last month USD {spent_usd:.2f} (HKD {spent_usd * USD_TO_HKD:.0f}) against a HKD {TOOLS_CAP_HKD:.0f} tools cap.",
    ]
    actions = _titles(sheet.get("openActions"))
    lines.append("Open actions: " + ("; ".join(actions) if actions else "none") + ".")
    approvals = _titles(sheet.get("pendingApprovals"), 5)
    lines.append("Pending approvals: " + ("; ".join(approvals) if approvals else "none") + ".")
    raw_security = sheet.get("security")
    security: dict[str, Any] = raw_security if isinstance(raw_security, dict) else {}
    if security:
        try:
            high = int(security.get("openHighOrCritical") or 0)
        except (TypeError, ValueError):
            high = 0
        lines.append(f"Open high or critical findings: {high}.")
    raw_mail = sheet.get("mail")
    if isinstance(raw_mail, dict):
        lines.append(f"Mail sections on the sheet: {len(raw_mail)}.")
    elif isinstance(raw_mail, list):
        lines.append(f"Mail items on the sheet: {len(raw_mail)}.")
    raw_catalog = sheet.get("catalog")
    if isinstance(raw_catalog, dict) and raw_catalog.get("summary"):
        lines.append("Catalog: " + str(raw_catalog.get("summary"))[:200])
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


def _repo_slice(text: str) -> str:
    lines: list[str] = []
    take = False
    for line in text.splitlines():
        if line.startswith("--- Repository snapshot"):
            take = True
        if take:
            lines.append(line)
        if take and line.startswith("===== END"):
            break
    return "\n".join(lines)


def within_limit(text: str) -> str:
    """Each speaker's share of the 300,000-token stand-up budget."""
    cap = (STANDUP_TOKEN_LIMIT // 8) * 4
    if len(text) <= cap:
        return text
    return text[: cap - 1].rstrip() + "…"


def speaker_pack(doc: dict[str, Any], persona_id: str) -> str:
    """A stand-up hears the fact sheet. A deep dive keeps the pack."""
    full = str(doc.get("contextPackText") or "")
    raw = doc.get("factSheet")
    sheet = str(raw.get("text") or "") if isinstance(raw, dict) else ""
    if str(doc.get("mode") or "standup") == "deepDive":
        return for_persona(full, persona_id)
    text = sheet or "FACT SHEET\nNo facts recorded."
    if persona_id == "cto":
        snapshot = _repo_slice(full)
        if snapshot:
            text = text + "\n\n" + snapshot
    return within_limit(text)


def prompt_tokens(doc: dict[str, Any], persona_ids: list[str]) -> int:
    return sum(len(speaker_pack(doc, persona_id)) for persona_id in persona_ids) // 4


def prepare(table: Any, doc: dict[str, Any]) -> dict[str, Any]:
    settings = board_store.load_settings(table)
    board_context.refresh_repo_snapshot_if_stale(table, settings, max_age_seconds=BOARD_REPO_SNAPSHOT_STALE_SECONDS)
    charter = board_store.load_charter(table)
    roster = board_personas.effective_roster(board_store.load_member_overrides(table))
    pack = board_context.build_context_pack(table, settings, roster=roster)
    sheet = freeze(pack, settings)
    try:
        import board_founder

        board_founder.apply_due(table)
        extra = board_founder.pending_lines(board_founder.open_asks(table))
        if extra:
            sheet["text"] = (str(sheet["text"]) + "\n" + "\n".join(extra))[:4000]
    except Exception:
        import logging

        logging.getLogger(__name__).debug("suppressed", exc_info=True)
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
