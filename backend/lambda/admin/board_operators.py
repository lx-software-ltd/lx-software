"""Six operators over the fifteen seats. Seat ids stay so stored tasks still resolve.

An operator task uses one active member: the seat whose id matches the
operator when that seat is active, otherwise the first active member.
Tools and the brief come from that member. A colliding inactive seat does
not block the other member.
"""

from __future__ import annotations

from typing import Any

from contract_constants import BOARD_STAFF_OPERATORS, BOARD_STAFF_SEATS


def operator_ids() -> tuple[str, ...]:
    return tuple(str(row["id"]) for row in BOARD_STAFF_OPERATORS)


def operator_title(operator: str) -> str:
    for row in BOARD_STAFF_OPERATORS:
        if str(row.get("id") or "") == operator:
            return str(row.get("title") or operator)
    return operator[:1].upper() + operator[1:]


def is_operator(value: Any) -> bool:
    return isinstance(value, str) and value in operator_ids()


def operator_of(seat_id: str) -> str:
    for seat in BOARD_STAFF_SEATS:
        if seat.get("id") == seat_id:
            return str(seat.get("operator") or "")
    return ""


def _copy(operator: str, member: dict[str, Any]) -> dict[str, Any]:
    return {
        **member,
        "id": operator,
        "operator": operator,
        "title": operator_title(operator),
        "tools": dict(member.get("tools") or {}),
        "brief": str(member.get("brief") or ""),
        "isActive": True,
    }


def index(roster: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Seat ids, plus one row per operator that has an active member."""
    by_id = {str(seat["id"]): seat for seat in roster}
    grouped: dict[str, list[dict[str, Any]]] = {}
    for seat in roster:
        operator = str(seat.get("operator") or "")
        if operator:
            grouped.setdefault(operator, []).append(seat)
    for operator, members in grouped.items():
        active = [seat for seat in members if seat.get("isActive")]
        if not active:
            continue
        chosen = next((seat for seat in active if str(seat.get("id")) == operator), active[0])
        existing = by_id.get(operator)
        if existing is not None and existing.get("isActive") and str(existing.get("id")) == operator:
            continue
        by_id[operator] = _copy(operator, chosen)
    return by_id
