"""Daily pipeline target check: qualify shortfall, due touches, cap raise."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from typing import Any

import board_hk
import board_outreach
import board_sequences
import board_staff
import board_store
from contract_constants import (
    BOARD_STAFF_BOUNCE_RATE_BREAKER,
    BOARD_STAFF_COMPLAINT_RATE_BREAKER,
    BOARD_STAFF_OUTREACH_CAP_STEP_DAYS,
    BOARD_STAFF_OUTREACH_DAILY_CAP_MAX,
    BOARD_STAFF_OUTREACH_DAILY_CAP_STEP,
)
from http_common import _log_event


def _week_start_hkt(now: datetime | None = None) -> datetime:
    local = board_hk.as_hkt(now or datetime.now())
    monday = local.date() - timedelta(days=local.weekday())
    return datetime(monday.year, monday.month, monday.day, tzinfo=board_hk.HKT)


def qualified_this_week(table: Any, now: datetime | None = None) -> list[dict[str, Any]]:
    start = board_hk.to_iso(_week_start_hkt(now))
    counted_stages = ("qualified", "contacted", "replied", "onboarding", "listed")
    out: list[dict[str, Any]] = []
    for stage in counted_stages:
        for row in board_store.list_prospects(table, stage, limit=400):
            marked = str(row.get("qualifiedAt") or row.get("createdAt") or "")
            if marked >= start:
                out.append(row)
    return out


QUALIFY_TASK_CAP = 8


def clamp_weekly(raw: Any) -> int:
    """0 means the qualify task stays off. A missing value stays at 15."""
    if isinstance(raw, bool) or raw in (None, ""):
        return 15
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return 15
    if value < 0:
        return 15
    return min(500, value)


def weekly_target(settings: dict[str, Any] | None) -> int:
    raw = ((((settings or {}).get("boundaries") or {}).get("outreach") or {}).get("targets") or {}).get(
        "qualifiedPerWeek"
    )
    if raw in (None, ""):
        return 15
    return clamp_weekly(raw)


def pace_bar(weekly: int, weekday: int) -> int:
    """How much of a weekly target should be in by this weekday. Monday is 0."""
    if weekly <= 0:
        return 0
    return max(1, int(round(weekly * (weekday + 1) / 7)))


def prorated_target(settings: dict[str, Any], now: datetime | None = None) -> int:
    local = board_hk.as_hkt(now or datetime.now())
    # Monday = day 1 of 7.
    return pace_bar(weekly_target(settings), local.weekday())


def qualified_marked_this_week(table: Any, now: datetime | None = None) -> int:
    """Prospects whose ``qualifiedAt`` falls in the current Hong Kong week.

    A warm prospect that was only edited this week does not count.
    """
    start = board_hk.to_iso(_week_start_hkt(now))
    count = 0
    for row in board_store.list_prospects(table, None, limit=400):
        if str(row.get("qualifiedAt") or "") >= start:
            count += 1
    return count


def _maybe_raise_cap(table: Any, settings: dict[str, Any]) -> dict[str, Any]:
    outreach = dict((settings.get("boundaries") or {}).get("outreach") or {})
    cap = int(outreach.get("dailyCap") or 20)
    raised_at = str(outreach.get("capRaisedAt") or "")
    now = board_hk.now_hkt()
    if not raised_at:
        outreach["capRaisedAt"] = board_hk.to_iso(now)

        def apply_stamp(current: dict[str, Any]) -> dict[str, Any]:
            bounds = dict(current.get("boundaries") or {})
            current_out = dict(bounds.get("outreach") or {})
            current_out.setdefault("capRaisedAt", outreach["capRaisedAt"])
            bounds["outreach"] = current_out
            current["boundaries"] = board_store.normalize_boundaries(bounds)
            return current

        return board_store.save_settings_retry(table, apply_stamp)
    try:
        last = board_hk.as_hkt(board_hk.parse_iso(raised_at))
    except ValueError:
        last = now - timedelta(days=BOARD_STAFF_OUTREACH_CAP_STEP_DAYS + 1)
    if (now - last).days < BOARD_STAFF_OUTREACH_CAP_STEP_DAYS:
        return settings
    rates = board_outreach.trailing_rates(table, days=7)
    if rates["sent"] >= 50 and (
        rates["bounceRate"] >= BOARD_STAFF_BOUNCE_RATE_BREAKER
        or rates["complaintRate"] >= BOARD_STAFF_COMPLAINT_RATE_BREAKER
    ):
        return settings
    if (
        rates["bounceRate"] >= BOARD_STAFF_BOUNCE_RATE_BREAKER
        or rates["complaintRate"] >= BOARD_STAFF_COMPLAINT_RATE_BREAKER
    ):
        return settings
    new_cap = min(BOARD_STAFF_OUTREACH_DAILY_CAP_MAX, cap + BOARD_STAFF_OUTREACH_DAILY_CAP_STEP)
    if new_cap == cap:
        return settings
    outreach["dailyCap"] = new_cap
    outreach["capRaisedAt"] = board_hk.to_iso(now)

    def apply_raise(current: dict[str, Any]) -> dict[str, Any]:
        bounds = dict(current.get("boundaries") or {})
        current_out = dict(bounds.get("outreach") or {})
        current_out["dailyCap"] = new_cap
        current_out["capRaisedAt"] = outreach["capRaisedAt"]
        bounds["outreach"] = current_out
        current["boundaries"] = board_store.normalize_boundaries(bounds)
        return current

    return board_store.save_settings_retry(table, apply_raise)


def _gaps_for_districts(payload: Any, districts: list[str]) -> list[dict[str, Any]]:
    wanted = {board_hk.canonical_district(name) for name in districts}
    wanted.discard("unknown")
    raw = payload.get("gaps") if isinstance(payload, dict) else None
    if not isinstance(raw, list):
        raw = payload if isinstance(payload, list) else []
    kept: list[dict[str, Any]] = []
    for row in raw:
        if not isinstance(row, dict):
            continue
        label = board_hk.canonical_district(str(row.get("district") or ""))
        if label in wanted:
            kept.append(row)
    return kept


_ASKED_RE = re.compile(r"this task asks for (\d+)")
# Cancelled and parked tasks did not finish a qualify run.
_QUALIFY_DONE = ("delivered", "failed")
_QUALIFY_SCAN = 1000


def _two_short_qualify_runs(table: Any) -> bool:
    """True when the last two finished qualify tasks were short, and only through the next day.

    A short run stored fewer prospects than it was asked for. The pause covers
    the day of the newer run and the day after, then a new task can open.
    """
    rows: list[dict[str, Any]] = []
    for status in _QUALIFY_DONE:
        for task in board_store.list_tasks(table, status, limit=_QUALIFY_SCAN):
            event_id = str((task.get("eventRef") or {}).get("id") or "")
            if event_id.startswith("target-qualify:"):
                rows.append(task)
    rows.sort(key=lambda task: str(task.get("createdAt") or ""), reverse=True)
    done = rows[:2]
    if len(done) < 2:
        return False
    if not all(_upserts(table, task) < _asked(str(task.get("brief") or "")) for task in done):
        return False
    try:
        opened = board_hk.as_hkt(board_hk.parse_iso(str(done[0].get("createdAt") or ""))).date()
    except ValueError:
        return False
    age = (board_hk.now_hkt().date() - opened).days
    return 0 <= age <= 1


def _asked(brief: str) -> int:
    match = _ASKED_RE.search(brief or "")
    return int(match.group(1)) if match else QUALIFY_TASK_CAP


def _upserts(table: Any, task: dict[str, Any]) -> int:
    task_id = str(task.get("taskId") or "")
    count = 0
    for call in board_store.list_tool_calls_for_task(table, task_id):
        if str(call.get("op") or "") == "outreach_upsert_prospect" and str(call.get("status") or "") == "ok":
            count += 1
    return count


def check(table: Any, settings: dict[str, Any]) -> dict[str, Any]:
    if not board_staff.enabled(settings):
        return {"ok": False, "reason": "staff disabled"}
    settings = _maybe_raise_cap(table, settings)
    created: list[str] = []
    now = datetime.now()
    have = len(qualified_this_week(table, now))
    target = prorated_target(settings, now)
    if weekly_target(settings) <= 0 or _two_short_qualify_runs(table):
        shortfall = 0
    else:
        shortfall = max(0, target - have)
    today = board_hk.today_hkt()
    outreach = (settings.get("boundaries") or {}).get("outreach") or {}
    types = ", ".join(outreach.get("typesEnabled") or [])
    districts = ", ".join(outreach.get("districtsFirst") or [])
    gaps = board_store.get_cache(table, "intel:gaps")
    gap_rows = _gaps_for_districts(
        gaps.get("payload") if gaps and isinstance(gaps.get("payload"), dict) else None,
        list(outreach.get("districtsFirst") or []),
    )
    # json.dumps, not str(): Dynamo numbers come back as Decimal and the
    # brief used to read "Decimal('2')".
    gap_clause = ""
    if gap_rows:
        gap_clause = (
            " Gaps in these districts only: " + json.dumps(gap_rows, ensure_ascii=False, default=str)[:800] + "."
        )
    import board_duty_yield

    paused = board_duty_yield.is_paused(settings, "target-qualify")
    if shortfall and not paused:
        asked = min(shortfall, QUALIFY_TASK_CAP)
        brief = (
            f"Find and qualify {asked} prospects of types {types} in districts {districts}. "
            f"The week is still short by {shortfall}; this task asks for {asked}.\n"
            f"1. Call outreach_list_prospects with district set to each named district and list what is already stored.\n"
            f"2. Find candidates whose address is in {districts}. Use open data first, Places second, search third.\n"
            f"3. Call outreach_upsert_prospect. The district argument must be the district in the address. "
            f"If the result reason is already in siutindei, that organisation is already in the product, so move on.\n"
            f"4. Call outreach_score_prospect with each returned id.\n"
            f"5. Call task_finish with a table of id, name, score and stage copied from the tool results."
            f"{gap_clause}"
        )
        try:
            from board_triage import find_open_event_task

            if find_open_event_task(table, "duty", f"target-qualify:{today}"):
                raise board_staff.StaffError("qualify task already open")
            task = board_staff.create_task(
                table,
                settings,
                assignee="prospector",
                origin="target",
                brief=brief[:4000],
                deliverable_type="prospects",
                budget_usd=3,
                sla_hours=12,
                event_ref={"kind": "duty", "id": f"target-qualify:{today}"},
                created_by="board_targets",
            )
            created.append(str(task.get("taskId") or ""))
        except board_staff.StaffError as exc:
            _log_event("info", tag="board_targets_qualify_skipped", error=str(exc)[:200])
    due_now = board_hk.to_iso(datetime.now())
    due_rows = board_sequences.due(table, due_now)
    if due_rows:
        names = ", ".join(str(r.get("name") or r.get("prospectId")) for r in due_rows[:20])
        brief = f"Send due touches ({len(due_rows)}): {names}"
        try:
            from board_triage import find_open_event_task

            if find_open_event_task(table, "duty", f"target-touches:{today}"):
                raise board_staff.StaffError("touches task already open")
            task = board_staff.create_task(
                table,
                settings,
                assignee="prospector",
                origin="target",
                brief=brief[:4000],
                deliverable_type="prospects",
                sla_hours=8,
                event_ref={"kind": "duty", "id": f"target-touches:{today}"},
                created_by="board_targets",
            )
            created.append(str(task.get("taskId") or ""))
        except board_staff.StaffError as exc:
            _log_event("info", tag="board_targets_touches_skipped", error=str(exc)[:200])
    return {
        "ok": True,
        "qualifiedThisWeek": have,
        "proratedTarget": target,
        "shortfall": shortfall,
        "dueTouches": len(due_rows) if due_rows else 0,
        "taskIds": created,
        "dailyCap": ((settings.get("boundaries") or {}).get("outreach") or {}).get("dailyCap"),
    }


def handle_check(event: dict[str, Any] | None = None) -> dict[str, Any]:
    if not board_store.event_targets_this_board(event):
        return {"ok": True, "skipped": "other board"}
    if not board_staff.env_enabled():
        return {"ok": True, "skipped": "env"}
    table = board_store.records_table()
    settings = board_store.load_settings(table)
    return check(table, settings)
