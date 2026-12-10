from __future__ import annotations

import board_listings
import board_product
from board_tools_core import (
    ToolOp,
    _obj,
    _str_param,
    _summ,
)


def ops() -> list[ToolOp]:
    return [
        ToolOp(
            name="product_catalog_health",
            tool_id="product",
            kind="read",
            description="Catalog counts by district/category with completeness (photos, price, schedule, geocode).",
            parameters=_obj(
                {
                    "district": _str_param("Optional Hong Kong district.", max_len=40),
                    "category": _str_param("Optional activity category.", max_len=40),
                }
            ),
            run=board_product.op_catalog_health,
            summarize=_summ("Read catalog health"),
        ),
        ToolOp(
            name="product_funnel",
            tool_id="product",
            kind="read",
            description="Daily searches, listing views, CTA taps, leads and bookings from v_funnel_daily.",
            parameters=_obj(
                {
                    "from": _str_param("Start date YYYY-MM-DD.", max_len=10),
                    "to": _str_param("End date YYYY-MM-DD.", max_len=10),
                    "district": _str_param("Optional district.", max_len=40),
                }
            ),
            run=board_product.op_funnel,
            summarize=_summ("Read product funnel"),
        ),
        ToolOp(
            name="product_provider_pipeline",
            tool_id="product",
            kind="read",
            description="Provider sign-ups, onboarding step, days since last edit, subscription status.",
            parameters=_obj({"status": _str_param("Status.", enum=["trial", "active", "past_due", "cancelled"])}),
            run=board_product.op_provider_pipeline,
            summarize=_summ("Read provider pipeline"),
        ),
        *board_listings.flag_ops(),
    ]
