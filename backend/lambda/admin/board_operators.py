"""Six operators over the fifteen seats. Seat ids stay so stored tasks still resolve.

An operator task uses one active member: the seat whose id matches the
operator when that seat is active, otherwise the first active member.
Tools and the brief come from that member. The seat row itself is never
replaced, so an inactive seat stays inactive for duties.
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


def lookup(roster: list[dict[str, Any]], assignee: str) -> dict[str, Any] | None:
    """The active seat, or the operator's chosen member. An inactive seat is not swapped out."""
    by_id = {str(seat["id"]): seat for seat in roster}
    seat = by_id.get(assignee)
    if seat and seat.get("isActive"):
        return seat
    if not is_operator(assignee):
        return seat
    active = [row for row in roster if row.get("isActive") and str(row.get("operator") or "") == assignee]
    if not active:
        return seat
    chosen = next((row for row in active if str(row.get("id")) == assignee), active[0])
    if str(chosen.get("id")) == assignee:
        return chosen
    return _copy(assignee, chosen)


def index(roster: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Seat ids, plus an operator id only when no seat already uses it."""
    by_id = {str(seat["id"]): seat for seat in roster}
    for operator in operator_ids():
        if operator in by_id:
            continue
        chosen = lookup(roster, operator)
        if chosen and chosen.get("isActive"):
            by_id[operator] = chosen
    return by_id
