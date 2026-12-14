"""Strategy memory the board owns. D2. Bet read-back is D9."""

from __future__ import annotations

from datetime import date
from typing import Any

import board_store
from board_tools_core import ToolContext, ToolPermissionError
from http_common import _audit, _json_response, _log_event, _parse_json_body

THESIS_MAX = 800
BETS_MAX = 5
COMPACT_MAX = 1500
HYPOTHESIS_MAX = 240
FIELD_MAX = 120
_BET_KEYS = ("id", "hypothesis", "metric", "target", "readOn", "kill", "owner", "next")


class StrategyConflict(RuntimeError):
    """The strategy document was written since the caller loaded it."""


def empty() -> dict[str, Any]:
    return {
        "thesis": "",
        "bets": [],
        "stopped": [],
        "learned": [],
        "compact": "",
        "version": 0,
        "updatedAt": "",
        "updatedBy": "",
    }


def load(table: Any) -> dict[str, Any]:
    stored = board_store._get_state(table, "strategy")
    if not stored:
        return empty()
    doc = normalize(stored)
    doc["version"] = _version(stored.get("version"))
    doc["updatedAt"] = str(stored.get("updatedAt") or "")
    doc["updatedBy"] = str(stored.get("updatedBy") or "")
    return doc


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
    if bet["readOn"] and not _iso_day(bet["readOn"]):
        raise ValueError("readOn must be a YYYY-MM-DD date")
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
    bets = [_bet(row) for row in bets_raw]
    seen: set[str] = set()
    for bet in bets:
        if bet["id"] in seen:
            raise ValueError("bet ids must be unique")
        seen.add(bet["id"])
    doc = {
        "thesis": _clip(raw.get("thesis"), THESIS_MAX),
        "bets": bets,
        "stopped": [item for item in stopped if item],
        "learned": [item for item in learned if item],
    }
    doc["compact"] = compact_text(doc)
    return doc


def save(table: Any, raw: Any, *, actor: str = "owner", bump: bool = True) -> dict[str, Any]:
    previous = board_store._get_state(table, "strategy") or {}
    doc = normalize(raw)
    version = _version(previous.get("version"))
    doc["version"] = version + 1 if bump else version
    doc["updatedAt"] = board_store.now_iso()
    doc["updatedBy"] = actor
    board_store._put_state(table, "strategy", doc)
    return doc


def _in_strategy_meeting(ctx: ToolContext) -> None:
    """The chair may rewrite strategy only inside a meeting stored as a strategy review.

    The model cannot satisfy this by passing an argument. The Monday morning
    slot stores ``purpose`` on the meeting. The founder can still write it from the console.
    """
    meeting = board_store.get_meeting(ctx.table, ctx.meeting_id) if ctx.meeting_id else None
    purpose = str(meeting.get("purpose") or "") if isinstance(meeting, dict) else ""
    if ctx.persona_id == "ceo" and ctx.kind == "meeting" and purpose == "strategy":
        return
    raise ToolPermissionError("Only the chair in the weekly strategy meeting may rewrite strategy.")


def update_from_tool(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    _in_strategy_meeting(ctx)
    current = load(ctx.table)
    merged = {
        "thesis": args.get("thesis", current["thesis"]),
        "bets": args["bets"] if "bets" in args else current["bets"],
        "stopped": args["stopped"] if "stopped" in args else current["stopped"],
        "learned": args["learned"] if "learned" in args else current["learned"],
    }
    return save(ctx.table, merged, actor=ctx.persona_id or ctx.actor)


def record_result(table: Any, bet_id: str, result: str, *, actor: str) -> dict[str, Any] | None:
    """Write one bet's result. The rest of the strategy stays."""
    current = load(table)
    text = _clip(result, FIELD_MAX)
    if not bet_id or not text:
        return None
    found = False
    bets: list[dict[str, Any]] = []
    for bet in current["bets"]:
        if str(bet.get("id") or "") == bet_id:
            found = True
            bets.append({**bet, "result": text})
        else:
            bets.append(bet)
    if not found:
        return None
    return save(
        table,
        {
            "thesis": current["thesis"],
            "bets": bets,
            "stopped": current["stopped"],
            "learned": current["learned"],
        },
        actor=actor,
        bump=False,
    )


def accept_deliverable(table: Any, task: dict[str, Any], deliverable: str) -> None:
    """A finished bet-read task stores its JSON result. The seat has no strategy tool."""
    raw_ref = task.get("eventRef")
    ref = raw_ref if isinstance(raw_ref, dict) else {}
    if str(ref.get("kind") or "") != "bet-read":
        return
    result = _result_text(deliverable)
    if not result:
        return
    try:
        record_result(table, str(ref.get("id") or ""), result, actor=str(task.get("assignee") or "data-analyst"))
    except Exception as exc:
        _log_event("warning", tag="board_bet_result_failed", error=str(exc)[:200])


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
            "Target "
            f"{bet.get('target')}. Finish with JSON "
            '{"result": "what the metric did"}. Do not call a strategy tool.'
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
    if strategy_raw is not None and not incoming:
        try:
            saved = apply_http(table, strategy_raw, actor="owner")
        except StrategyConflict as exc:
            return _json_response(409, {"message": str(exc)})
        except ValueError as exc:
            return _json_response(400, {"message": str(exc)})
        _audit(user_sub, "BOARD_STRATEGY_PUT", "strategy", event)
        return _json_response(200, {"settings": current, "strategy": saved})
    try:
        merged = validate_settings(incoming, current)
        if strategy_raw is not None:
            _merged_http(table, strategy_raw)
    except StrategyConflict as exc:
        return _json_response(409, {"message": str(exc)})
    except ValueError as exc:
        return _json_response(400, {"message": str(exc)})
    try:
        saved = board_store.save_settings(table, merged)
    except board_store.SettingsConflict:
        return _json_response(409, {"message": "settings were updated by someone else"})
    if strategy_raw is not None:
        try:
            apply_http(table, strategy_raw, actor="owner")
        except (StrategyConflict, ValueError) as exc:
            return _json_response(409 if isinstance(exc, StrategyConflict) else 400, {"message": str(exc)})
    _audit(user_sub, "BOARD_SETTINGS_PUT", "settings", event)
    return _json_response(200, {"settings": saved, "strategy": public(table)})


def apply_http(table: Any, raw: Any, *, actor: str) -> dict[str, Any]:
    """Merge a console patch into the stored strategy. A stale version is refused."""
    return save(table, _merged_http(table, raw), actor=actor)


def _merged_http(table: Any, raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("strategy must be an object")
    if "version" not in raw:
        raise ValueError("strategy version is required")
    current = load(table)
    if _version(raw.get("version")) != current["version"]:
        raise StrategyConflict("strategy was updated by someone else")
    merged: dict[str, Any] = {
        "thesis": current["thesis"],
        "bets": list(current["bets"]),
        "stopped": list(current["stopped"]),
        "learned": list(current["learned"]),
    }
    if "thesis" in raw:
        merged["thesis"] = raw.get("thesis")
    if "bets" in raw:
        merged["bets"] = raw.get("bets")
    if "addBet" in raw:
        merged["bets"] = [*merged["bets"], raw.get("addBet")]
    if "stopped" in raw:
        merged["stopped"] = raw.get("stopped")
    if "learned" in raw:
        merged["learned"] = raw.get("learned")
    return merged


def _version(value: Any) -> int:
    try:
        number = int(value or 0)
    except (TypeError, ValueError):
        return 0
    return number if number >= 0 else 0


def _iso_day(value: str) -> bool:
    if len(value) != 10:
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _result_text(deliverable: str) -> str:
    import json

    start = str(deliverable or "").find("{")
    if start < 0:
        return ""
    try:
        parsed, _end = json.JSONDecoder().raw_decode(deliverable[start:])
    except json.JSONDecodeError:
        return ""
    if not isinstance(parsed, dict):
        return ""
    return _clip(parsed.get("result"), FIELD_MAX)
