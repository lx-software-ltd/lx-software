"""Promotion after ten clean approvals, and the decision-rights table.

An empty table matches today's holds. ``ask`` waits for the founder.
``hold`` keeps at least that class's own window. ``do`` runs immediately
only after that class key is eligible. Publish has no ``do``.
"""

from __future__ import annotations

from typing import Any

import board_store
from contract_constants import (
    BOARD_STAFF_DECISION_CLASSES,
    BOARD_STAFF_HOLD_DEFAULT_HOURS,
)

RIGHTS = ("do", "hold", "ask")
_SPECS = {str(row["id"]): row for row in BOARD_STAFF_DECISION_CLASSES}
CLASSES = tuple(_SPECS)


def keep_rights(raw: Any) -> dict[str, str]:
    if not isinstance(raw, dict):
        return {}
    out: dict[str, str] = {}
    for key, value in raw.items():
        name = str(key)
        spec = _SPECS.get(name)
        if spec is None or value not in RIGHTS:
            continue
        if value == "do" and spec.get("immediate") is False:
            continue
        out[name] = str(value)
    return out


def decision_rights(settings: dict[str, Any]) -> dict[str, str]:
    block = settings.get("phase2") if isinstance(settings.get("phase2"), dict) else {}
    raw = block.get("decisionRights") if isinstance(block, dict) else {}
    return keep_rights(raw)


def level(settings: dict[str, Any], class_key: str) -> str:
    rights = decision_rights(settings)
    if class_key in rights:
        return rights[class_key]
    base = str(class_key).split(":", 1)[0]
    return rights.get(base, "")


def asks(settings: dict[str, Any], class_key: str) -> bool:
    return level(settings, class_key) == "ask"


def hours(
    current: int,
    settings: dict[str, Any],
    class_key: str,
    *,
    class_default: int,
    eligible: bool,
) -> int:
    chosen = level(settings, class_key)
    if chosen == "do" and eligible:
        return 0
    if chosen == "hold":
        return max(int(current), int(class_default))
    return int(current)


def hold_hours(
    table: Any,
    settings: dict[str, Any],
    action_class: str,
    class_key: str,
    ramp_state: Any,
) -> int:
    holds = (settings.get("boundaries") or {}).get("holds") or {}
    overrides = (settings.get("boundaries") or {}).get("holdOverrides") or {}
    default = int(holds.get(action_class, BOARD_STAFF_HOLD_DEFAULT_HOURS) or 0)
    breaker = (
        board_store.get_breaker(table, f"class:{class_key}")
        or board_store.get_breaker(table, f"class:{action_class}")
        or board_store.get_breaker(table, action_class)
        or board_store.get_breaker(table, class_key)
    )
    if breaker and breaker.get("tripped"):
        return default
    current = default
    if class_key in overrides:
        try:
            current = max(0, min(168, int(overrides[class_key])))
        except (TypeError, ValueError):
            return default
    ready = bool(ramp_state(table, class_key).get("eligibleForPromotion"))
    return hours(current, settings, class_key, class_default=default, eligible=ready)


def eligible(window_actions: int, rate: float, recent: list[Any]) -> bool:
    """Ten trailing unedited approvals and a veto rate at or under 2%."""
    from contract_constants import BOARD_STAFF_RAMP_MIN_ACTIONS, BOARD_STAFF_RAMP_PROMOTE_MAX_VETO_RATE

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
    return level(settings, class_key) == "do"


def clear_right(phase2: Any, class_key: str) -> dict[str, Any]:
    """Drop the right stored on this exact key. A right on the wider class stays."""
    block = dict(phase2) if isinstance(phase2, dict) else {}
    rights = dict(block.get("decisionRights") or {})
    rights.pop(str(class_key), None)
    block["decisionRights"] = keep_rights(rights)
    return block


def apply_demotion(current: dict[str, Any], class_key: str) -> dict[str, Any]:
    boundaries = dict(current.get("boundaries") or {})
    overrides = dict(boundaries.get("holdOverrides") or {})
    if class_key in overrides:
        overrides.pop(class_key, None)
        boundaries["holdOverrides"] = overrides
        current["boundaries"] = board_store.normalize_boundaries(boundaries)
    phase2 = clear_right(current.get("phase2"), class_key)
    before = current.get("phase2") if isinstance(current.get("phase2"), dict) else {}
    if phase2.get("decisionRights") != (before or {}).get("decisionRights"):
        current["phase2"] = phase2
    return current
