"""Phase 2 settings: founder minutes, the headline switch, and paused duties.

The staff-tool upgrade runs once, and only when the stored version is still
below 2. It fills an empty ``staff`` cell. A level the founder stored,
including ``propose``, stays. The catalog-import hold is written only by
the version 1 step, and that step does not run again.
"""

from __future__ import annotations

from typing import Any

import board_ramp

MINUTES_DEFAULT = 600
PAUSED_DEFAULT = ("target-qualify",)
TOOLS_CAP_HKD = 2000.0
USD_TO_HKD = 7.8
_MANAGERS_AT_ACT = "act"


def defaults() -> dict[str, Any]:
    return {
        "minutesPerWeek": MINUTES_DEFAULT,
        "headlineFromTemplate": False,
        "pausedDuties": list(PAUSED_DEFAULT),
        "toolsCapHkd": TOOLS_CAP_HKD,
        "usdToHkd": USD_TO_HKD,
        "memoMail": False,
        "memoModel": False,
        "decisionRights": {},
    }


def tools_rate(settings: dict[str, Any]) -> tuple[float, float]:
    """Monthly tools cap in HKD, and the USD to HKD rate. Absent keys stay at today's figures."""
    block = settings.get("phase2") if isinstance(settings.get("phase2"), dict) else {}
    cap = TOOLS_CAP_HKD
    rate = USD_TO_HKD
    if isinstance(block, dict) and "toolsCapHkd" in block:
        cap = _money(block.get("toolsCapHkd"), TOOLS_CAP_HKD)
    if isinstance(block, dict) and "usdToHkd" in block:
        rate = _money(block.get("usdToHkd"), USD_TO_HKD)
    return cap, rate


def _money(value: Any, fallback: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return fallback
    return number if number > 0 else fallback


def normalize(raw: Any) -> dict[str, Any]:
    out = defaults()
    if not isinstance(raw, dict):
        return out
    if "minutesPerWeek" in raw:
        value = raw.get("minutesPerWeek")
        if value in (None, "", 0, "0"):
            out["minutesPerWeek"] = 0
        else:
            try:
                out["minutesPerWeek"] = max(0, min(10080, int(str(value))))
            except (TypeError, ValueError):
                out["minutesPerWeek"] = MINUTES_DEFAULT
    if "headlineFromTemplate" in raw:
        out["headlineFromTemplate"] = bool(raw.get("headlineFromTemplate"))
    if "pausedDuties" in raw and isinstance(raw.get("pausedDuties"), list):
        out["pausedDuties"] = [str(item) for item in raw["pausedDuties"] if isinstance(item, str)][:40]
    if "toolsCapHkd" in raw:
        out["toolsCapHkd"] = _money(raw.get("toolsCapHkd"), TOOLS_CAP_HKD)
    if "usdToHkd" in raw:
        out["usdToHkd"] = _money(raw.get("usdToHkd"), USD_TO_HKD)
    if "memoMail" in raw:
        out["memoMail"] = bool(raw.get("memoMail"))
    if "memoModel" in raw:
        out["memoModel"] = bool(raw.get("memoModel"))
    if "decisionRights" in raw:
        out["decisionRights"] = board_ramp.keep_rights(raw.get("decisionRights"))
    return out


def minutes_cap(settings: dict[str, Any]) -> int | None:
    """``None`` means the founder cleared the cap and nothing is cut."""
    block = settings.get("phase2")
    if not isinstance(block, dict) or "minutesPerWeek" not in block:
        return MINUTES_DEFAULT
    try:
        value = int(block.get("minutesPerWeek") or 0)
    except (TypeError, ValueError):
        return MINUTES_DEFAULT
    return value or None


def duty_paused(settings: dict[str, Any], duty_id: str) -> bool:
    block = settings.get("phase2")
    paused = list(PAUSED_DEFAULT) if not isinstance(block, dict) else list(block.get("pausedDuties") or [])
    if isinstance(block, dict) and "pausedDuties" in block:
        paused = [str(item) for item in block.get("pausedDuties") or []]
    token = str(duty_id or "")
    base = token.split(":", 1)[0]
    return token in paused or base in paused


def apply_patch(current: Any, incoming: Any) -> dict[str, Any]:
    if not isinstance(incoming, dict):
        raise ValueError("phase2 must be an object")
    base = current if isinstance(current, dict) else {}
    return normalize({**base, **incoming})


def headline_from_template(settings: dict[str, Any]) -> bool:
    block = settings.get("phase2")
    return bool(isinstance(block, dict) and block.get("headlineFromTemplate"))


def memo_mail(settings: dict[str, Any]) -> bool:
    block = settings.get("phase2")
    return bool(isinstance(block, dict) and block.get("memoMail"))


def memo_model(settings: dict[str, Any]) -> bool:
    block = settings.get("phase2")
    return bool(isinstance(block, dict) and block.get("memoModel"))


def upgrade_staff_matrix(current: dict[str, Any]) -> None:
    """Fill an empty manager ``staff`` cell with ``act``. A stored level stays."""
    from contract_constants import BOARD_PERSONA_IDS

    tools = dict(current.get("tools") or {})
    matrix = dict(tools.get("matrix") or {})
    staff = dict(matrix.get("staff") or {})
    for persona_id in BOARD_PERSONA_IDS:
        if staff.get(persona_id) in (None, ""):
            staff[str(persona_id)] = _MANAGERS_AT_ACT
    matrix["staff"] = staff
    tools["matrix"] = matrix
    current["tools"] = tools


def migrate(current: dict[str, Any], applied: int) -> dict[str, Any]:
    """Run each autonomy step once. A later step does not repeat an earlier one."""
    if applied < 1:
        from board_store import (
            BOARD_CATALOG_IMPORT_HOLD_HOURS,
            BOARD_STAFF_DEFAULT_MODEL_BY_SEAT,
            normalize_boundaries,
            normalize_staff_config,
        )

        staff = dict(current.get("staff") or {})
        models = dict(staff.get("modelBySeat") or {})
        for seat, model in BOARD_STAFF_DEFAULT_MODEL_BY_SEAT.items():
            models.setdefault(seat, model)
        staff["modelBySeat"] = models
        current["staff"] = normalize_staff_config(staff)
        bounds = dict(current.get("boundaries") or {})
        overrides = dict(bounds.get("holdOverrides") or {})
        holds = dict(bounds.get("holds") or {})
        if "catalog_import" not in overrides:
            holds["catalog_import"] = BOARD_CATALOG_IMPORT_HOLD_HOURS
        bounds["holds"] = holds
        current["boundaries"] = normalize_boundaries(bounds)
    if applied < 2:
        upgrade_staff_matrix(current)
    return current
