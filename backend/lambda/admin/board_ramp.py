"""Promotion after ten clean approvals, and the decision-rights table.

An empty table matches today's holds. ``do`` skips the hold. ``hold`` keeps at
least the default window. ``ask`` leaves the class on its current hours.
"""

from __future__ import annotations

from typing import Any

from contract_constants import (
    BOARD_STAFF_HOLD_DEFAULT_HOURS,
    BOARD_STAFF_RAMP_MIN_ACTIONS,
    BOARD_STAFF_RAMP_PROMOTE_MAX_VETO_RATE,
)

RIGHTS = ("do", "hold", "ask")
CLASSES = (
    "cold_outreach",
    "outbound_known",
    "inbound_reply",
    "publish",
    "spend",
    "code_staging",
    "code_production",
    "code_close",
    "catalog_import",
)


def keep_rights(raw: Any) -> dict[str, str]:
    if not isinstance(raw, dict):
        return {}
    out: dict[str, str] = {}
    for key, value in raw.items():
        name = str(key)
        if name in CLASSES and value in RIGHTS:
            out[name] = str(value)
    return out


def decision_rights(settings: dict[str, Any]) -> dict[str, str]:
    block = settings.get("phase2") if isinstance(settings.get("phase2"), dict) else {}
    raw = block.get("decisionRights") if isinstance(block, dict) else {}
    return keep_rights(raw)


def _level(settings: dict[str, Any], class_key: str) -> str:
    rights = decision_rights(settings)
    if class_key in rights:
        return rights[class_key]
    base = str(class_key).split(":", 1)[0]
    return rights.get(base, "")


def hours(current: int, settings: dict[str, Any], class_key: str) -> int:
    level = _level(settings, class_key)
    if level == "do":
        return 0
    if level == "hold":
        return max(int(current), int(BOARD_STAFF_HOLD_DEFAULT_HOURS))
    return int(current)


def eligible(window_actions: int, rate: float, recent: list[Any]) -> bool:
    """Ten trailing approvals with no veto and no edit, still under the veto rate."""
    tail = list(recent or [])[-BOARD_STAFF_RAMP_MIN_ACTIONS:]
    clean = len(tail) >= BOARD_STAFF_RAMP_MIN_ACTIONS and all(item == "action" for item in tail)
    return bool(
        clean and window_actions >= BOARD_STAFF_RAMP_MIN_ACTIONS and rate <= BOARD_STAFF_RAMP_PROMOTE_MAX_VETO_RATE
    )


def promoted(settings: dict[str, Any], class_key: str) -> bool:
    overrides = (settings.get("boundaries") or {}).get("holdOverrides") or {}
    if class_key in overrides:
        try:
            if int(overrides[class_key]) == 0:
                return True
        except (TypeError, ValueError):
            pass
    return _level(settings, class_key) == "do"


def clear_right(phase2: Any, class_key: str) -> dict[str, Any]:
    block = dict(phase2) if isinstance(phase2, dict) else {}
    rights = dict(block.get("decisionRights") or {})
    rights.pop(str(class_key), None)
    rights.pop(str(class_key).split(":", 1)[0], None)
    block["decisionRights"] = keep_rights(rights)
    return block
