"""Founder gate for Facebook and Instagram publishing.

A post or a story reaches Meta from a founder decision only: the approval
itself, or the hold that approval scheduled for the slot. Levels, hold hours
and the trust ramp do not open this gate.

See docs/architecture/executive-board.md §8.1 and §10.3.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

import board_hk
import board_store
from board_tools_core import ToolContext, ToolPermissionError, allows, effective_level
from http_common import _log_event

SOCIAL_PUBLISH_OPS = frozenset({"content_publish", "meta_propose_post", "meta_propose_story"})
NEEDS_APPROVAL = "Facebook and Instagram posts go out only after the founder approves them."
MOVED_TO_APPROVALS = "needs the founder's approval; moved to Approvals"
CHANGED_AFTER_APPROVAL = "changed after the founder approved it; approve it again"
CHANGED_SINCE_PROPOSED = "changed after it was proposed; the card now shows the current version, approve it again"

# A slot this close is published on approval instead of becoming a hold.
_SLOT_GRACE = timedelta(minutes=2)
_DIGEST_KEYS = ("channel", "pillar", "copyEn", "copyZh", "hashtags", "template", "fields", "linkPath")

Run = Callable[[Any, dict[str, Any]], dict[str, Any]]


def founder_only(run: Run) -> Run:
    """Wrap a publish function so it refuses every caller but the founder."""

    def _run(ctx: Any, args: dict[str, Any]) -> dict[str, Any]:
        if getattr(ctx, "actor", "") != "owner":
            return {"error": NEEDS_APPROVAL}
        return run(ctx, args)

    return _run


def _plain(value: Any) -> Any:
    # DynamoDB returns numbers as Decimal; compare by text so a stored row and
    # the same row in memory hash alike.
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in sorted(value.items(), key=lambda kv: str(kv[0]))}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return "" if value is None else str(value)


def content_digest(doc: dict[str, Any]) -> str:
    """What the founder approved: the words, the card inputs and the channel."""
    payload = {key: _plain(doc.get(key)) for key in _DIGEST_KEYS}
    # Only when present: an item approved before slides existed keeps the digest it was approved with.
    if doc.get("slides"):
        payload["slides"] = _plain(doc.get("slides"))
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def approved_unchanged(row: dict[str, Any]) -> bool:
    digest = str(row.get("approvedDigest") or "")
    return bool(digest) and digest == content_digest(row)


def after_owner_edit(table: Any, doc: dict[str, Any]) -> dict[str, Any]:
    """The founder edited a row in the console; approvals follow the founder's own edit.

    An approved row stays approved only when nobody else changed it first.
    Pending cards are redrawn so the founder approves what the row now says.
    """
    stored = board_store.get_content(table, str(doc.get("contentId") or "")) or {}
    if approved_unchanged(stored):
        doc["approvedDigest"] = content_digest(doc)
    _redraw_cards(table, board_store.load_settings(table), doc)
    return doc


def _open_approvals(table: Any, content_id: str) -> list[dict[str, Any]]:
    """Approvals for this item that are pending or being decided right now."""
    return [
        a
        for a in board_store.list_approvals(table)
        if a.get("op") == "content_publish"
        and a.get("status") in ("pending", "approved")
        and _content_id(a.get("arguments") or {}) == content_id
    ]


def _shown_stale(table: Any, row: dict[str, Any]) -> bool:
    """True when any open card for this item shows something other than the row."""
    current = content_digest(row)
    shown = {str((a.get("preview") or {}).get("digest") or "") for a in _open_approvals(table, str(row["contentId"]))}
    return bool(shown - {"", current})


def _redraw_cards(table: Any, settings: dict[str, Any], row: dict[str, Any]) -> None:
    for approval in _open_approvals(table, str(row["contentId"])):
        if approval.get("status") != "pending":
            continue
        # Conditional, so a card the founder decides at this moment is not put back to pending.
        try:
            table.update_item(
                Key=board_store.approval_key(str(approval["approvalId"])),
                UpdateExpression="SET preview = :preview, updatedAt = :now",
                ConditionExpression="#st = :pending",
                ExpressionAttributeNames={"#st": "status"},
                ExpressionAttributeValues={
                    ":preview": _card(row, settings, approval.get("arguments") or {}),
                    ":pending": "pending",
                    ":now": board_store.now_iso(),
                },
            )
        except Exception as exc:
            _log_event("warning", tag="board_publish_gate_redraw_failed", error=str(exc)[:200])


def _content_id(args: dict[str, Any]) -> str:
    return str(args.get("contentId") or args.get("id") or "").strip()


def _parse_slot(value: Any) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        when = board_hk.parse_iso(text)
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def _save(table: Any, row: dict[str, Any], **changes: Any) -> dict[str, Any]:
    row.update(changes, updatedAt=board_store.now_iso())
    board_store.put_content(table, row)
    return row


def preview(ctx: Any, args: dict[str, Any]) -> dict[str, Any] | None:
    """Owner-facing view of a calendar item. The console loads the image by id."""
    row = board_store.get_content(ctx.table, _content_id(args))
    if not row:
        return {"error": "This calendar item no longer exists."}
    return _card(row, ctx.settings, args)


def _card(row: dict[str, Any], settings: dict[str, Any], args: dict[str, Any]) -> dict[str, Any]:
    import board_content
    import board_content_render

    fields = _g if isinstance(_g := row.get("fields"), dict) else {}
    return {
        "kind": "social",
        "contentId": str(row.get("contentId") or ""),
        "channel": str(row.get("channel") or args.get("channel") or ""),
        "slotAt": str(args.get("slotAt") or row.get("slotAt") or ""),
        "caption": board_content.caption_for(row, settings),
        "title": str(fields.get("title") or ""),
        "pillar": str(row.get("pillar") or ""),
        "template": str(row.get("template") or ""),
        "linkPath": str(row.get("linkPath") or ""),
        "creativeCount": len(row.get("creativeKeys") or []),
        # True when every picture is posted, in order. Otherwise only the first is.
        "carousel": board_content_render.is_carousel(row),
        # What the founder is shown; the decision is refused when the row no longer matches it.
        "digest": content_digest(row),
    }


def request_publish(table: Any, settings: dict[str, Any], doc: dict[str, Any]) -> dict[str, Any]:
    """Queue a rendered calendar item for the founder. Assisted channels are posted by hand."""
    import board_content
    import board_tools

    channel = str(doc.get("channel") or "")
    if channel in board_content.assisted_channels(settings) or channel.startswith(board_content.ASSISTED_PREFIX):
        return _save(table, doc, status="scheduled")
    ctx = ToolContext(
        table=table,
        settings=settings,
        persona_id="cmo",
        display_name="CMO",
        kind="task",
        actor="persona",
        seat_id="content-marketer",
    )
    arguments = {
        "contentId": doc["contentId"],
        "slotAt": doc.get("slotAt") or "",
        "channel": channel,
        "reason": "calendar slot",
    }
    try:
        outcome = board_tools.execute_call(ctx, board_tools.REGISTRY["content_publish"], arguments)
    except ToolPermissionError as exc:
        return _save(table, doc, status="creative", lastError=str(exc)[:200])
    if outcome.status == "pending_approval":
        doc.pop("lastError", None)
        return _save(table, doc, status="creative", approvalId=outcome.approval_id)
    error = str((outcome.result or {}).get("error") or outcome.status)[:200]
    return _save(table, doc, status="creative", lastError=error)


def run_content_publish(ctx: Any, args: dict[str, Any]) -> dict[str, Any]:
    """``content_publish``: the founder's yes schedules the slot; the slot publishes."""
    if getattr(ctx, "actor", "") != "owner":
        return {"error": NEEDS_APPROVAL}
    row = board_store.get_content(ctx.table, _content_id(args))
    if not row:
        return {"error": "content not found"}
    if row.get("status") == "vetoed":
        return {"error": "vetoed"}
    if ctx.kind == "hold":
        if not approved_unchanged(row):
            reopened = request_publish(ctx.table, ctx.settings, row)
            _save(ctx.table, reopened, lastError=CHANGED_AFTER_APPROVAL)
            return {"error": CHANGED_AFTER_APPROVAL}
        return _publish(ctx, row)
    if _shown_stale(ctx.table, row):
        _redraw_cards(ctx.table, ctx.settings, row)
        reopened = request_publish(ctx.table, ctx.settings, row)
        _save(ctx.table, reopened, lastError=CHANGED_SINCE_PROPOSED)
        return {"error": CHANGED_SINCE_PROPOSED}
    row = _save(
        ctx.table,
        row,
        approvedDigest=content_digest(row),
        approvedAt=board_store.now_iso(),
        approvedBy=ctx.owner_sub,
    )
    slot = _parse_slot(args.get("slotAt") or row.get("slotAt"))
    if slot and slot > datetime.now(timezone.utc) + _SLOT_GRACE:
        return _schedule(ctx, row, args, slot)
    return _publish(ctx, row)


def _publish(ctx: Any, row: dict[str, Any]) -> dict[str, Any]:
    import board_content

    content_id = str(row["contentId"])
    result = board_content.publish(ctx.table, ctx.settings, content_id)
    if result.get("error"):
        _fail_row(ctx.table, content_id, str(result["error"]))
    return result


def _fail_row(table: Any, content_id: str, error: str) -> None:
    latest = board_store.get_content(table, content_id)
    if latest and latest.get("status") not in ("published", "vetoed"):
        _save(table, latest, status="failed", lastError=error[:200])


def _schedule(ctx: Any, row: dict[str, Any], args: dict[str, Any], slot: datetime) -> dict[str, Any]:
    import board_holds
    import board_tools

    op = board_tools.REGISTRY["content_publish"]
    action_class, class_key = board_holds.classify(op, ctx, args, ctx.settings)
    hold = board_holds.create_hold(
        ctx,
        op,
        args,
        action_class=action_class,
        class_key=class_key,
        hours=0,
        summary=f"Publish the approved {row.get('channel') or 'social'} post",
        execute_at=slot,
    )
    hold["approvedBy"] = ctx.owner_sub
    hold["approvedAt"] = board_store.now_iso()
    board_store.put_hold(ctx.table, hold)
    row.pop("lastError", None)
    _save(ctx.table, row, status="scheduled", holdId=hold["holdId"])
    return {
        "ok": True,
        "scheduled": True,
        "contentId": row["contentId"],
        "holdId": hold["holdId"],
        "executeAt": hold["executeAt"],
    }


def hold_context(table: Any, settings: dict[str, Any], hold: dict[str, Any]) -> tuple[ToolContext, str]:
    """Context for a due hold, and a reason when it must not run.

    A publish hold runs as the founder who approved it. One that nobody
    approved is turned into an Approval instead.
    """
    ctx = ToolContext(
        table=table,
        settings=settings,
        persona_id=str(hold.get("personaId") or ""),
        display_name=str(hold.get("displayName") or ""),
        kind="hold",
        task_id=str(hold.get("taskId") or ""),
        seat_id=str(hold.get("seatId") or ""),
        actor="hold",
        internal=bool(hold.get("internal")),
    )
    op_name = str(hold.get("op") or "")
    if op_name not in SOCIAL_PUBLISH_OPS:
        return ctx, ""
    approved_by = str(hold.get("approvedBy") or "")
    if not approved_by:
        return ctx, _move_to_approvals(ctx, hold)
    refusal = _switched_off(ctx, op_name)
    if refusal:
        if op_name == "content_publish":
            _fail_row(table, _content_id(hold.get("arguments") or {}), refusal)
        return ctx, refusal
    ctx.actor = "owner"
    ctx.owner_sub = approved_by
    return ctx, ""


def _switched_off(ctx: ToolContext, op_name: str) -> str:
    """An approval does not outlive a kill switch, a lowered tool or a breaker."""
    import board_breakers
    import board_staff
    import board_tools

    op = board_tools.REGISTRY[op_name]
    seats = board_staff.seats_by_id(ctx.table, ctx.settings) if ctx.seat_id else None
    level = effective_level(ctx.settings, op.tool_id, ctx.persona_id, seat_id=ctx.seat_id, seats_by_id=seats)
    if not allows(level, "propose"):
        return f"{op.tool_id} is switched off or read-only for {ctx.seat_id or ctx.persona_id}"
    try:
        blocked = board_breakers.write_blocked(ctx.table, op)
    except Exception as exc:  # a breaker bug must fail closed
        _log_event("error", tag="board_publish_gate_breaker_failed", op=op_name, error=str(exc)[:200])
        return "the safety check could not be completed"
    if blocked:
        return f"{blocked.get('error') or 'breaker tripped'} ({blocked.get('breaker') or 'breaker'})"
    return ""


def _move_to_approvals(ctx: ToolContext, hold: dict[str, Any]) -> str:
    import board_tools

    op_name = str(hold.get("op") or "")
    arguments = dict(hold.get("arguments") or {})
    try:
        if op_name == "content_publish":
            row = board_store.get_content(ctx.table, _content_id(arguments))
            if row and row.get("status") not in ("published", "vetoed"):
                request_publish(ctx.table, ctx.settings, row)
        else:
            persona = ToolContext(
                table=ctx.table,
                settings=ctx.settings,
                persona_id=ctx.persona_id,
                display_name=ctx.display_name,
                kind="chat",
                task_id=ctx.task_id,
                seat_id=ctx.seat_id,
                actor="persona",
            )
            board_tools.execute_call(persona, board_tools.REGISTRY[op_name], arguments)
    except Exception as exc:
        _log_event("warning", tag="board_publish_gate_move_failed", op=op_name, error=str(exc)[:200])
    return MOVED_TO_APPROVALS


def after_decision(table: Any, settings: dict[str, Any], approval: dict[str, Any]) -> None:
    """Bring the calendar row in line with the decision, then resume a parked task."""
    if str(approval.get("op") or "") == "content_publish":
        try:
            _sync_calendar(table, approval)
        except Exception as exc:
            _log_event("warning", tag="board_publish_gate_sync_failed", error=str(exc)[:200])
    import board_staff

    board_staff.resume_after_approval(table, settings, approval)


def _sync_calendar(table: Any, approval: dict[str, Any]) -> None:
    approval_id = str(approval.get("approvalId") or "")
    status = str(approval.get("status") or "")
    row = board_store.get_content(table, _content_id(approval.get("arguments") or {}))
    if not row or row.get("status") == "published":
        return
    if status == "executed":
        hold_id = str((approval.get("result") or {}).get("holdId") or "")
        hold = board_store.get_hold(table, hold_id) if hold_id else None
        if hold:
            hold["approvalId"] = approval_id
            board_store.put_hold(table, hold)
        _save(table, row, approvalId=approval_id)
    elif status == "failed" and str(row.get("approvalId") or approval_id) == approval_id:
        # A newer approval for the same item means the failure is already being handled.
        _save(
            table,
            row,
            status="failed",
            approvalId=approval_id,
            lastError=str(approval.get("errorMessage") or "failed")[:200],
        )
    elif status == "rejected":
        note = str(approval.get("note") or "").strip()
        by_founder = not str(approval.get("decidedBySub") or "").startswith("system:")
        reason = (f"rejected: {note}" if note else "rejected") if by_founder else "approval expired"
        _save(table, row, status="vetoed", approvalId=approval_id, lastError=reason[:200])
        if by_founder and note:
            import board_lessons

            board_lessons.create_from_rejection(
                table,
                approval,
                subject=str((approval.get("context") or {}).get("seatId") or approval.get("personaId") or ""),
                class_key=f"publish:{row.get('channel') or 'content'}",
            )
