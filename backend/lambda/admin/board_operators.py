"""Six operators over the fifteen seats. Seat ids stay so stored tasks still resolve."""

from __future__ import annotations

from typing import Any

from contract_constants import BOARD_STAFF_SEATS, BOARD_TOOL_LEVELS

_RANK = {level: index for index, level in enumerate(BOARD_TOOL_LEVELS)}


def operator_ids() -> tuple[str, ...]:
    found: list[str] = []
    for seat in BOARD_STAFF_SEATS:
        operator = str(seat.get("operator") or "")
        if operator and operator not in found:
            found.append(operator)
    return tuple(found)


def is_operator(value: Any) -> bool:
    return isinstance(value, str) and value in operator_ids()


def operator_of(seat_id: str) -> str:
    for seat in BOARD_STAFF_SEATS:
        if seat.get("id") == seat_id:
            return str(seat.get("operator") or "")
    return ""


def _union_tools(members: list[dict[str, Any]]) -> dict[str, str]:
    names: set[str] = set()
    for seat in members:
        names.update(str(name) for name in (seat.get("tools") or {}))
    tools: dict[str, str] = {}
    for name in sorted(names):
        best = "off"
        for seat in members:
            level = str((seat.get("tools") or {}).get(name) or "off")
            if _RANK.get(level, 0) > _RANK.get(best, 0):
                best = level
        if best != "off":
            tools[name] = best
    return tools


def index(roster: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Seat ids, plus one row per operator that has an active member."""
    by_id = {str(seat["id"]): seat for seat in roster}
    grouped: dict[str, list[dict[str, Any]]] = {}
    for seat in roster:
        operator = str(seat.get("operator") or "")
        if operator:
            grouped.setdefault(operator, []).append(seat)
    for operator, members in grouped.items():
        if operator in by_id:
            continue
        active = [seat for seat in members if seat.get("isActive")]
        if not active:
            continue
        by_id[operator] = {
            **active[0],
            "id": operator,
            "title": operator[:1].upper() + operator[1:],
            "tools": _union_tools(active),
            "isActive": True,
        }
    return by_id
