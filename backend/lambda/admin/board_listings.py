"""Refuse a listing flag when the activity id is not in the catalog.

``board_api`` can read ``v_board_activities`` and cannot read ``activities``.
A query error fails closed: an unknown or unreachable id is not approved.
"""

from __future__ import annotations

from typing import Any

_ACTIVITY_SQL = "SELECT activity_id FROM v_board_activities WHERE activity_id = :id LIMIT 1"


def listing_exists(listing_id: str) -> bool:
    import board_product

    try:
        rows = board_product._q(_ACTIVITY_SQL, id=listing_id)
    except Exception:
        return False
    return any(str(row.get("activity_id") or "") == listing_id for row in rows)


def flag_ops() -> list[Any]:
    import board_product
    from board_tools_core import REASON_PARAM, ToolOp, _obj, _str_param, _summ

    return [
        ToolOp(
            name="product_flag_listing",
            tool_id="product",
            kind="write",
            description="Flag a listing for the founder to review. Does not change the catalog.",
            parameters=_obj(
                {
                    "listingId": _str_param("Listing or activity id.", max_len=64),
                    "reason": REASON_PARAM,
                },
                ["listingId", "reason"],
            ),
            run=board_product.op_flag_listing,
            validate=reject_missing,
            summarize=_summ("Flag listing {listingId}"),
        )
    ]


def reject_missing(_ctx: Any, args: dict[str, Any]) -> str | None:
    listing_id = str((args or {}).get("listingId") or "").strip()
    if not listing_id:
        return "listingId is required"
    if listing_exists(listing_id):
        return None
    return f"listingId {listing_id} does not exist"
