"""Read reach for one published post.

Facebook ``post_impressions`` was removed on 15 November 2025; the
replacement is ``post_media_view``. Instagram ``impressions`` was removed
on 21 April 2025; media insights use ``views`` and ``reach``. ``saved``
is valid on feed and reels and rejects the whole call on a story, so
stories omit it. A failed read is a configuration gap and is not scored
as zero reach.
"""

from __future__ import annotations

from typing import Any

import board_store

FB_METRIC = "post_media_view"
IG_FEED_METRICS = "views,reach,saved"
IG_STORY_METRICS = "views,reach"
_GAP_ID = "content:insights"
_REACH_KEYS = ("reach", "post_total_media_view_unique", "post_media_view", "views")


def write_performance(table: Any, settings: dict[str, Any]) -> dict[str, Any]:
    """Page, Instagram, web sessions, and one reach score per published post."""
    import board_content as content
    import board_meta
    import board_store
    import board_tools

    ctx = board_tools.ToolContext(
        table=table,
        settings=settings,
        persona_id="cmo",
        display_name="CMO",
        kind="task",
        actor="persona",
        seat_id="growth-specialist",
    )
    try:
        page = board_meta.op_page_insights(ctx, {})
    except Exception as exc:
        page = {"error": str(exc)[:200]}
        content._log_event("warning", tag="board_content_page_insights_failed", error=str(exc)[:200])
    try:
        ig = board_meta.op_ig_insights(ctx, {})
    except Exception as exc:
        ig = {"error": str(exc)[:200]}
        content._log_event("warning", tag="board_content_ig_insights_failed", error=str(exc)[:200])
    campaigns: dict[str, Any] = {}
    try:
        import board_hk
        import board_web

        wanted: set[str] = set()
        for row in board_store.list_content(table, "published", limit=80):
            when = None
            try:
                if row.get("slotAt"):
                    when = board_hk.parse_iso(str(row.get("slotAt") or ""))
            except ValueError:
                when = None
            pillar = str(row.get("pillar") or "content")
            wanted.add(f"{pillar}-{content.iso_week_label(when)}")
        sessions = board_web.op_sessions(ctx, {})
        campaigns = board_web.campaign_sessions(wanted) if wanted else sessions
    except Exception as exc:
        campaigns = {"error": str(exc)[:200]}
        content._log_event("warning", tag="board_content_web_sessions_failed", error=str(exc)[:200])
    updated = 0
    best: tuple[float, dict[str, Any]] | None = None
    for row in board_store.list_content(table, "published", limit=80):
        pid = str(row.get("platformPostId") or "")
        if not pid or pid == "manual":
            continue
        score = record(table, row)
        updated += 1
        if score is None:
            continue
        if best is None or score > best[0]:
            best = (score, row)
    boost_out: dict[str, Any] | None = None
    if best and best[1].get("platformPostId") and best[1].get("platformPostId") != "manual":
        try:
            outcome = board_tools.execute_call(
                ctx,
                board_tools.REGISTRY["meta_boost_post"],
                {"postId": best[1]["platformPostId"], "reason": "weekly readout best post"},
            )
            boost_out = {"status": outcome.status, "result": outcome.result}
        except Exception as exc:
            boost_out = {"error": str(exc)[:200]}
    return {"page": page, "ig": ig, "web": campaigns, "updated": updated, "boost": boost_out}


def record(table: Any, row: dict[str, Any]) -> float | None:
    """Write ``performance`` on ``row`` and return a reach score, or None when the read failed."""
    import board_meta

    channel = str(row.get("channel") or "")
    pid = str(row.get("platformPostId") or "")
    try:
        metrics = _read(board_meta.graph, channel, pid)
    except Exception as exc:
        _note_gap(table, channel, exc)
        _store(table, row, {"unavailable": True, "error": str(exc)[:200]})
        return None
    if "reach" not in metrics:
        _note_gap(table, channel, "Graph returned no reach")
        _store(table, row, {"unavailable": True, "error": "Graph returned no reach"})
        return None
    _clear_gap(table)
    _store(table, row, metrics)
    return float(metrics["reach"])


def _read(graph: Any, channel: str, pid: str) -> dict[str, float]:
    if channel == "facebook":
        data = graph("GET", pid, params={"fields": f"insights.metric({FB_METRIC})"})
    elif channel == "instagram_story":
        data = graph("GET", f"{pid}/insights", params={"metric": IG_STORY_METRICS})
    elif channel.startswith("instagram"):
        data = graph("GET", f"{pid}/insights", params={"metric": IG_FEED_METRICS})
    else:
        return {}
    return _flatten(data if isinstance(data, dict) else {})


def _flatten(payload: dict[str, Any]) -> dict[str, float]:
    out: dict[str, float] = {}
    blocks: list[Any] = []
    insights = payload.get("insights")
    if isinstance(insights, dict):
        data = insights.get("data")
        if isinstance(data, list):
            blocks.extend(data)
        else:
            for key, value in insights.items():
                number = _number(value)
                if number is not None:
                    out[str(key)] = number
    data = payload.get("data")
    if isinstance(data, list):
        blocks.extend(data)
    for block in blocks:
        if not isinstance(block, dict):
            continue
        name = str(block.get("name") or "")
        values = block.get("values")
        if not name or not isinstance(values, list) or not values:
            continue
        raw = values[0].get("value") if isinstance(values[0], dict) else values[0]
        number = _number(raw)
        if number is not None:
            out[name] = number
    if "reach" not in out:
        for key in _REACH_KEYS:
            if key in out:
                out["reach"] = out[key]
                break
    return out


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return None
    return None


def _store(table: Any, row: dict[str, Any], metrics: dict[str, Any]) -> None:
    row["performance"] = {"metrics": metrics, "recordedAt": board_store.now_iso()}
    row["updatedAt"] = row["performance"]["recordedAt"]
    board_store.put_content(table, row)


def _note_gap(table: Any, channel: str, exc: BaseException | str) -> None:
    import board_config_gaps

    reason = f"{channel or 'post'} insights failed: {exc}"[:400]
    board_config_gaps.note_config_gap(table, gap_id=_GAP_ID, reason=reason)


def _clear_gap(table: Any) -> None:
    import board_config_gaps

    board_config_gaps.clear_config_gap(table, _GAP_ID)
