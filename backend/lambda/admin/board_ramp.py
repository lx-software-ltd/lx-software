"""Promotion after ten clean actions, and the decision-rights table.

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
# These stay founder approvals until Hold (when the window is above 0) or an eligible Do.
EXEMPT_CLASSES = ("code_production", "code_close", "catalog_import")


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
    chosen = level(settings, class_key)
    tripped = bool(breaker and breaker.get("tripped"))
    ready = False
    if chosen == "do" or tripped:
        ready = bool(ramp_state(table, class_key).get("eligibleForPromotion"))
    if tripped and not (chosen == "do" and ready):
        return default
    current = default
    if class_key in overrides:
        try:
            current = max(0, min(168, int(overrides[class_key])))
        except (TypeError, ValueError):
            return default
    return hours(current, settings, class_key, class_default=default, eligible=ready)


def eligible(window_actions: int, rate: float, recent: list[Any]) -> bool:
    """Ten trailing clean actions and a 14-day veto rate at or under 2%."""
    from contract_constants import BOARD_STAFF_RAMP_MIN_ACTIONS, BOARD_STAFF_RAMP_PROMOTE_MAX_VETO_RATE

    tail = list(recent or [])[-BOARD_STAFF_RAMP_MIN_ACTIONS:]
    clean = len(tail) >= BOARD_STAFF_RAMP_MIN_ACTIONS and all(item == "action" for item in tail)
    return bool(
        clean and window_actions >= BOARD_STAFF_RAMP_MIN_ACTIONS and rate <= BOARD_STAFF_RAMP_PROMOTE_MAX_VETO_RATE
    )


def promoted(settings: dict[str, Any], class_key: str, *, was_eligible: bool) -> bool:
    """True when this key was already running with no wait."""
    overrides = (settings.get("boundaries") or {}).get("holdOverrides") or {}
    if class_key in overrides:
        try:
            if int(overrides[class_key]) == 0:
                return True
        except (TypeError, ValueError):
            pass
    return level(settings, class_key) == "do" and was_eligible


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
    raw_phase2 = current.get("phase2")
    phase2 = raw_phase2 if isinstance(raw_phase2, dict) else {}
    if str((phase2.get("decisionRights") or {}).get(class_key) or "") == "do":
        current["phase2"] = clear_right(phase2, class_key)
    return current


def hold_gate(ctx: Any, op: Any, action_class: str, class_key: str, ramp_state: Any) -> str:
    """``ask``, ``approval`` (leave the write for the founder), or ``continue``."""
    import board_publish_gate

    if op.name in board_publish_gate.SOCIAL_PUBLISH_OPS:
        return "approval"
    chosen = level(ctx.settings, class_key)
    if chosen == "ask":
        return "ask"
    if action_class not in EXEMPT_CLASSES:
        return "continue"
    if chosen == "hold":
        return "continue"
    if chosen == "do" and bool(ramp_state(ctx.table, class_key).get("eligibleForPromotion")):
        return "continue"
    return "approval"


def runs_now(ctx: Any, op: Any, arguments: dict[str, Any]) -> bool:
    """An eligible Do executes, including a write that is otherwise always a proposal."""
    import board_holds
    import board_publish_gate

    if op.name in board_publish_gate.SOCIAL_PUBLISH_OPS:
        return False
    _action_class, class_key = board_holds.classify(op, ctx, arguments, ctx.settings)
    if level(ctx.settings, class_key) != "do":
        return False
    return bool(board_holds.ramp_state(ctx.table, class_key).get("eligibleForPromotion"))


def trim_recent(recent: list[Any]) -> list[Any]:
    """Keep the newest demote window of actions and vetoes, plus edits inside it."""
    from contract_constants import BOARD_STAFF_RAMP_DEMOTE_WINDOW_ACTIONS

    start = 0
    seen = 0
    for index in range(len(recent) - 1, -1, -1):
        if recent[index] == "edit":
            continue
        seen += 1
        if seen >= BOARD_STAFF_RAMP_DEMOTE_WINDOW_ACTIONS:
            start = index
            break
    return list(recent[start:])


def should_demote(recent: list[Any]) -> bool:
    """Veto rate over the last 20 actions and vetoes. Edits are not entries."""
    from contract_constants import BOARD_STAFF_RAMP_DEMOTE_VETO_RATE, BOARD_STAFF_RAMP_DEMOTE_WINDOW_ACTIONS

    counted = [item for item in recent if item != "edit"]
    if len(counted) < BOARD_STAFF_RAMP_DEMOTE_WINDOW_ACTIONS:
        return False
    tail = counted[-BOARD_STAFF_RAMP_DEMOTE_WINDOW_ACTIONS:]
    rate = sum(item == "veto" for item in tail) / len(tail)
    return rate > BOARD_STAFF_RAMP_DEMOTE_VETO_RATE


def finish_ramp(
    table: Any,
    settings: dict[str, Any],
    class_key: str,
    was_eligible: bool,
    vetoed: bool,
    demote: Any,
) -> dict[str, Any]:
    """Demote a key that was already immediate. Release a class breaker once Do is eligible again."""
    import board_holds

    state = board_holds.ramp_state(table, class_key)
    if state.get("shouldDemote") or (vetoed and promoted(settings, class_key, was_eligible=was_eligible)):
        demote(table, settings, class_key)
        return state
    if state.get("eligibleForPromotion") and level(settings, class_key) == "do":
        _release_class_breaker(table, class_key)
    return state


def _release_class_breaker(table: Any, class_key: str) -> None:
    import board_breakers

    name = f"class:{class_key}"
    if board_breakers.is_tripped(table, name):
        board_breakers.reset(table, name, "ramp")


def _sweep_context(table: Any, settings: dict[str, Any], task_id: str = "") -> Any:
    import board_tools

    return board_tools.ToolContext(
        table=table,
        settings=settings,
        persona_id="",
        display_name="catalog sweep",
        kind="internal",
        actor="internal",
        task_id=task_id,
        internal=True,
    )


def schedule_sheets(
    table: Any, settings: dict[str, Any], tasks: list[dict[str, Any]], open_hold: Any
) -> dict[str, int]:
    """Schedule validated sheets. Ask mode reads approvals once, and only if it asks."""
    import board_catalog_import
    import board_store
    from http_common import _log_event

    shared: list[list[dict[str, Any]]] = []

    def approvals() -> list[dict[str, Any]]:
        if not shared:
            shared.append(board_store.list_approvals(table))
        return shared[0]

    scheduled = 0
    for task in tasks:
        latest = board_store.get_task(table, str(task.get("taskId") or "")) or task
        if str(latest.get("importPhase") or "") != "validated":
            continue
        try:
            action = schedule_sheet(table, settings, latest, open_hold, approvals=approvals)
        except board_catalog_import.CatalogImportError as exc:
            _log_event("warning", tag="board_catalog_import_sweep_failed", error=str(exc)[:200])
            continue
        if action in ("scheduled", "ask"):
            scheduled += 1
    return {"scheduled": scheduled, "imported": 0}


def schedule_sheet(
    table: Any, settings: dict[str, Any], task: dict[str, Any], open_hold: Any, approvals: Any = None
) -> str:
    """Schedule one sheet import, or open an approval when the class is Ask."""
    import board_holds
    import board_tools

    task_id = str(task.get("taskId") or "")
    if not task_id:
        return "skip"
    if open_hold(table, task_id):
        return "held"
    op = board_tools.REGISTRY.get("catalog_import")
    if op is None:
        return "skip"
    if asks(settings, "catalog_import"):
        return _open_sheet_ask(table, settings, task, op, approvals=approvals)
    hours = board_holds.hold_hours(table, settings, "catalog_import", "catalog_import")
    district = str((task.get("eventRef") or {}).get("district") or "")
    board_holds.create_hold(
        _sweep_context(table, settings, task_id),
        op,
        {"taskId": task_id, "reason": "auto-import sweep"},
        action_class="catalog_import",
        class_key="catalog_import",
        hours=max(0, int(hours)),
        summary=f"Import catalog sheet{f' ({district})' if district else ''}",
    )
    return "scheduled"


def _founder_rejected(row: dict[str, Any]) -> bool:
    """A founder rejection sticks. A system decision, including expiry, asks again."""
    decided = str(row.get("decidedBySub") or "")
    return str(row.get("status") or "") == "rejected" and not decided.startswith("system:")


def _latest_approval(
    table: Any, op_name: str, argument: str, value: str, approvals: Any = None
) -> dict[str, Any] | None:
    import board_store

    rows = approvals() if callable(approvals) else approvals
    if rows is None:
        rows = board_store.list_approvals(table)
    best: dict[str, Any] | None = None
    best_rank: tuple[str, int, int] = ("", 0, 0)
    for row in rows:
        if str(row.get("op") or "") != op_name:
            continue
        if str((row.get("arguments") or {}).get(argument) or "") != value:
            continue
        stamp = max(str(row.get("createdAt") or ""), str(row.get("decidedAt") or ""), str(row.get("updatedAt") or ""))
        rank = (stamp, int(str(row.get("status") or "") == "pending"), int(_founder_rejected(row)))
        if best is None or rank > best_rank:
            best, best_rank = row, rank
    return best


def _open_sheet_ask(table: Any, settings: dict[str, Any], task: dict[str, Any], op: Any, approvals: Any = None) -> str:
    import board_tools
    from http_common import _log_event

    task_id = str(task.get("taskId") or "")
    latest = _latest_approval(table, "catalog_import", "taskId", task_id, approvals)
    if latest is not None and str(latest.get("status") or "") == "pending":
        return "ask"
    if latest is not None and _founder_rejected(latest):
        validated = str(task.get("lastValidatedAt") or "")
        decided = str(latest.get("decidedAt") or latest.get("updatedAt") or "")
        if not validated or validated <= decided:
            return "skip"
    district = str((task.get("eventRef") or {}).get("district") or "")
    try:
        approval = board_tools.create_approval(
            _sweep_context(table, settings, task_id),
            op,
            {"taskId": task_id, "reason": "auto-import sweep"},
            summary=f"Import catalog sheet{f' ({district})' if district else ''}",
        )
        if approvals is not None:
            rows = approvals() if callable(approvals) else approvals
            rows.insert(0, approval)
    except board_tools.ToolPermissionError as exc:
        _log_event("warning", tag="board_catalog_import_ask_blocked", taskId=task_id, error=str(exc)[:200])
        return "skip"
    return "ask"


def schedule_bulk(
    table: Any,
    settings: dict[str, Any],
    source: str,
    *,
    approved: int,
    limit: int | None,
    queue_action: Any,
) -> dict[str, Any]:
    """Run, hold, or ask for one bulk catalog import."""
    import board_holds
    import board_tools
    from http_common import _log_event

    if asks(settings, "catalog_import"):
        return _open_bulk_ask(table, settings, source, approved=approved, limit=limit)
    hours = board_holds.hold_hours(table, settings, "catalog_import", "catalog_import")
    if hours <= 0:
        job = queue_action(table, "import", source, requested_by="auto", limit=limit)
        _log_event("info", tag="board_catalog_auto_bulk_queued", source=source, approved=approved, limit=limit)
        return {"job": job, "held": False}
    op = board_tools.REGISTRY.get("catalog_bulk_import")
    if op is None:
        return {"held": False}
    hold = board_holds.create_hold(
        _sweep_context(table, settings),
        op,
        {"source": source, "reason": "auto bulk-import", "limit": int(limit or approved)},
        action_class="catalog_import",
        class_key="catalog_import",
        hours=hours,
        summary=f"Import catalog source {source} ({approved} approved)",
    )
    _log_event(
        "info",
        tag="board_catalog_auto_bulk_held",
        source=source,
        approved=approved,
        holdId=hold.get("holdId"),
        executeAt=hold.get("executeAt"),
    )
    return {"hold": hold, "held": True}


def _raise_bulk_limit(
    table: Any, settings: dict[str, Any], latest: dict[str, Any], source: str, *, approved: int, limit: int | None
) -> None:
    """Raise a still-pending bulk ask to the count the founder sees now."""
    import board_store
    import board_tools

    args = dict(latest.get("arguments") or {})
    try:
        current_limit = int(args.get("limit") or 0)
    except (TypeError, ValueError):
        current_limit = 0
    approval_id = str(latest.get("approvalId") or "")
    if approved <= current_limit or not approval_id:
        return
    args["limit"] = int(limit or approved)
    summary = f"Import catalog source {source} ({approved} approved)"
    updated_at = board_store.now_iso()
    op = board_tools.REGISTRY.get("catalog_bulk_import")
    fingerprint = board_tools.approval_fingerprint(_sweep_context(table, settings), op, args) if op is not None else ""
    try:
        table.update_item(
            Key=board_store.approval_key(approval_id),
            UpdateExpression="SET arguments = :args, summary = :summary, updatedAt = :now, fingerprint = :fp",
            ConditionExpression="#st = :pending",
            ExpressionAttributeNames={"#st": "status"},
            ExpressionAttributeValues={
                ":args": args,
                ":summary": summary,
                ":now": updated_at,
                ":fp": fingerprint,
                ":pending": "pending",
            },
        )
    except Exception as exc:
        # Wire tests swap botocore.exceptions, so match the response code, not the class.
        response = getattr(exc, "response", None)
        code = str((response or {}).get("Error", {}).get("Code") or "") if isinstance(response, dict) else ""
        if code != "ConditionalCheckFailedException":
            raise
        return
    latest.update(arguments=args, summary=summary, updatedAt=updated_at, fingerprint=fingerprint)


def _open_bulk_ask(
    table: Any, settings: dict[str, Any], source: str, *, approved: int, limit: int | None
) -> dict[str, Any]:
    import board_tools
    from http_common import _log_event

    latest = _latest_approval(table, "catalog_bulk_import", "source", source)
    if latest and latest.get("status") == "pending":
        _raise_bulk_limit(table, settings, latest, source, approved=approved, limit=limit)
        return {"held": False, "ask": True, "approvalId": latest.get("approvalId")}
    if latest is not None and _founder_rejected(latest):
        try:
            seen = int((latest.get("arguments") or {}).get("limit") or 0)
        except (TypeError, ValueError):
            seen = 0
        if approved <= seen:
            return {"held": False, "ask": False}
    op = board_tools.REGISTRY.get("catalog_bulk_import")
    if op is None:
        return {"held": False, "ask": True}
    try:
        approval = board_tools.create_approval(
            _sweep_context(table, settings),
            op,
            {"source": source, "reason": "auto bulk-import", "limit": int(limit or approved)},
            summary=f"Import catalog source {source} ({approved} approved)",
        )
    except board_tools.ToolPermissionError as exc:
        _log_event("warning", tag="board_catalog_bulk_ask_blocked", source=source, error=str(exc)[:200])
        return {"held": False, "ask": False}
    return {"held": False, "ask": True, "approvalId": approval.get("approvalId")}
