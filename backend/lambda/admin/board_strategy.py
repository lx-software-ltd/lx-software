"""Strategy memory the board owns. D2. Bet read-back is D9."""

from __future__ import annotations

from typing import Any

import board_store
from board_tools_core import ToolContext, ToolPermissionError
from http_common import _audit, _json_response, _parse_json_body

THESIS_MAX = 800
BETS_MAX = 5
COMPACT_MAX = 1500
HYPOTHESIS_MAX = 240
FIELD_MAX = 120
_BET_KEYS = ("id", "hypothesis", "metric", "target", "readOn", "kill", "owner", "next")


def empty() -> dict[str, Any]:
    return {"thesis": "", "bets": [], "stopped": [], "learned": [], "compact": ""}


def load(table: Any) -> dict[str, Any]:
    stored = board_store._get_state(table, "strategy")
    return normalize(stored) if stored else empty()


def public(table: Any) -> dict[str, Any]:
    return load(table)


def for_pack(table: Any) -> str:
    return str(load(table).get("compact") or "")


def compact_text(doc: dict[str, Any]) -> str:
    parts = [str(doc.get("thesis") or "").strip()]
    for bet in doc.get("bets") or []:
        if not isinstance(bet, dict):
            continue
        line = str(bet.get("hypothesis") or "").strip()
        metric = str(bet.get("metric") or "").strip()
        if metric:
            line = f"{line} [{metric}]".strip()
        if line:
            parts.append(line)
    for label, key in (("Stopped", "stopped"), ("Learned", "learned")):
        items = [str(item).strip() for item in (doc.get(key) or []) if str(item).strip()]
        if items:
            parts.append(f"{label}: " + "; ".join(items[:8]))
    text = " ".join(part for part in parts if part)
    return text[:COMPACT_MAX]


def _clip(value: Any, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def _bet(raw: Any) -> dict[str, str]:
    if not isinstance(raw, dict):
        raise ValueError("each bet must be an object")
    bet: dict[str, str] = {}
    for key in _BET_KEYS:
        limit = HYPOTHESIS_MAX if key == "hypothesis" else FIELD_MAX
        bet[key] = _clip(raw.get(key), limit)
    if not bet["hypothesis"]:
        raise ValueError("each bet needs a hypothesis")
    if not bet["id"]:
        bet["id"] = board_store.new_id()[:12]
    result = _clip(raw.get("result"), FIELD_MAX)
    if result:
        bet["result"] = result
    return bet


def normalize(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("strategy must be an object")
    bets_raw = raw.get("bets") or []
    if not isinstance(bets_raw, list):
        raise ValueError("bets must be a list")
    if len(bets_raw) > BETS_MAX:
        raise ValueError(f"at most {BETS_MAX} bets")
    stopped = [_clip(item, FIELD_MAX) for item in (raw.get("stopped") or []) if str(item or "").strip()][:20]
    learned = [_clip(item, FIELD_MAX) for item in (raw.get("learned") or []) if str(item or "").strip()][:20]
    doc = {
        "thesis": _clip(raw.get("thesis"), THESIS_MAX),
        "bets": [_bet(row) for row in bets_raw],
        "stopped": [item for item in stopped if item],
        "learned": [item for item in learned if item],
    }
    doc["compact"] = compact_text(doc)
    return doc


def save(table: Any, raw: Any, *, actor: str = "owner") -> dict[str, Any]:
    doc = normalize(raw)
    doc["updatedAt"] = board_store.now_iso()
    doc["updatedBy"] = actor
    board_store._put_state(table, "strategy", doc)
    return doc


def _chair_weekly(ctx: ToolContext, args: dict[str, Any]) -> None:
    if ctx.actor == "owner":
        return
    source = str(args.get("source") or "")
    if ctx.persona_id == "ceo" and source == "weekly-review":
        return
    raise ToolPermissionError("Only the chair in the weekly review may rewrite strategy.")


def update_from_tool(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    _chair_weekly(ctx, args)
    return save(ctx.table, args, actor=ctx.persona_id or ctx.actor)


def maybe_schedule_reads(table: Any, settings: dict[str, Any]) -> list[str]:
    """D9: one duty per bet whose read date has arrived and has no result."""
    import board_hk
    import board_staff

    created: list[str] = []
    if not board_staff.enabled(settings):
        return created
    today = board_hk.today_hkt()
    doc = load(table)
    for bet in doc.get("bets") or []:
        read_on = str(bet.get("readOn") or "")
        if not read_on or read_on > today or bet.get("result"):
            continue
        cache_name = f"bet-read:{bet['id']}:{read_on}"
        if board_store.get_cache(table, cache_name):
            continue
        brief = (
            f"Read bet {bet['id']}: {bet.get('hypothesis')}. Metric {bet.get('metric')}. "
            f"Target {bet.get('target')}. Write the result into strategy."
        )
        try:
            task = board_staff.create_task(
                table,
                settings,
                assignee="data-analyst",
                origin="duty",
                brief=brief[:4000],
                deliverable_type="json",
                event_ref={"kind": "bet-read", "id": bet["id"]},
                created_by="board_strategy",
            )
        except board_staff.StaffError:
            continue
        board_store.put_cache(table, cache_name, {"taskId": task.get("taskId")}, ttl_seconds=40 * 86400)
        created.append(str(task.get("taskId") or ""))
    return created


def put_settings(event: dict[str, Any], user_sub: str | None) -> dict[str, Any]:
    """Settings PUT, plus an optional strategy document. No new HTTP path."""
    from board_routes import validate_settings

    table = board_store.records_table()
    current = board_store.load_settings(table)
    body = _parse_json_body(event)
    incoming = dict(body) if isinstance(body, dict) else {}
    strategy_raw = incoming.pop("strategy", None)
    try:
        merged = validate_settings(incoming, current)
        if strategy_raw is not None:
            normalize(strategy_raw)
    except ValueError as exc:
        return _json_response(400, {"message": str(exc)})
    try:
        saved = board_store.save_settings(table, merged)
    except board_store.SettingsConflict:
        return _json_response(409, {"message": "settings were updated by someone else"})
    if strategy_raw is not None:
        save(table, strategy_raw, actor="owner")
    _audit(user_sub, "BOARD_SETTINGS_PUT", "settings", event)
    return _json_response(200, {"settings": saved, "strategy": public(table)})
