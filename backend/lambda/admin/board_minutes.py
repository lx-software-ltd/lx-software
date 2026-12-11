"""The minutes request: fact sheet, agenda, discussion, open actions.

The stand-up system message says there are no tools. A deep dive does not
get that sentence, because a deep dive still uses tools.
"""

from __future__ import annotations

import time
from typing import Any

import board_personas

NO_TOOLS = "This meeting has no tools, and the reply is the JSON object and nothing else."

_SCHEMA = (
    '{"headline": "one sentence", '
    '"discussion": [{"agendaIndex": 1, "summary": "<= 80 words", "consensus": "agree|split|deferred"}], '
    '"decisions": [{"text": "<= 200 chars", "proposedBy": "persona id", "rationale": "<= 200 chars"}], '
    '"risks": [{"text": "<= 200 chars", "owner": "persona id", "severity": "high|medium|low"}], '
    '"actions": [{"title": "imperative, <= 100 chars", "detail": "what done looks like", '
    '"persona": "persona id who sponsors it", "assignee": "active seat id | persona id | founder", '
    '"priority": "now|next|later", "effort": "S|M|L", "dueInDays": 7, "dependsOn": ["titles"], '
    '"metric": "how we know it worked", "sameAs": "id of the open action this continues", '
    '"outcome": "task|close", "reason": "why it is closed"}], '
    '"founderAsks": [{"ask": "one yes or no, or one fact", "kind": "decision|fact", '
    '"actionClass": "draft|internal|catalog|issue|send|publish|spend|remove|production|fact|other", '
    '"recommendation": "what the board would do", "assumption": "what a fact ask assumes on silence", '
    '"minutes": 15, "replaces": "id of the open ask this one replaces", "actionId": "optional"}], '
    '"boundarySuggestions": [{"classKey": "publish:facebook", "change": "promote to 0 hours", "evidence": "why"}]}'
)


def synthesis_messages(
    doc: dict[str, Any],
    *,
    chair: dict[str, Any],
    charter: dict[str, Any],
    discussion: str,
    open_actions: list[dict[str, Any]],
    roster_text: str,
    open_task_text: str,
) -> list[dict[str, str]]:
    """Minutes prompt. A stand-up omits the context pack. A deep dive keeps it."""
    mode = str(doc.get("mode") or "standup")
    raw_sheet = doc.get("factSheet")
    sheet = raw_sheet if isinstance(raw_sheet, dict) else {}
    sheet_text = str(sheet.get("text") or "FACT SHEET\nNo facts recorded.")
    import board_meeting

    agenda = board_meeting._agenda_text(doc)  # noqa: SLF001
    open_text = _open_text(open_actions)
    asks = _open_ask_text(doc)
    system = board_personas.render_system_prompt(
        chair, charter, meeting_role=board_meeting.MEETING_ROLE_CHAIR, meeting_mode=mode
    )
    user = (
        "Fact sheet:\n"
        + sheet_text
        + "\n\nAgenda:\n"
        + agenda
        + "\n\nDiscussion transcript:\n"
        + discussion
        + "\n\nOpen actions, with ids. A carried item must set sameAs to the id it continues:\n"
        + open_text
        + "\n\nOpen asks already in front of the founder (update one with replaces, do not add a fourth):\n"
        + asks
        + "\n\nWho can take an action:\n"
        + roster_text
        + "\n\nOpen staff tasks (do not create an action for work already in that list):\n"
        + open_task_text
        + "\n\nWrite the minutes as compact JSON with no indentation. Rules: at most 7 actions, "
        'at most 3 with priority "now"; each action is one concrete thing its assignee can start '
        "this week; every action has an assignee. An ask states kind decision or fact, and an action "
        "class. A fact ask states the assumption the board uses if the founder is silent. "
        "A stuck action, carried with no change of state through three meetings, needs an ask that names its "
        "actionId and still fits in the three open asks, outcome task with an assignee and dueInDays, or outcome "
        "close with a reason. Repeating the title does not clear it. A task clears it only when the staff task "
        "is created. "
        "Return the JSON object and nothing else, matching: " + _SCHEMA
    )
    if mode != "standup":
        pack = str(doc.get("contextPackText") or "").strip()
        if pack:
            user = "Context pack:\n" + pack + "\n\n" + user
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def _open_text(actions: list[dict[str, Any]]) -> str:
    lines = []
    for action in actions[:40]:
        try:
            carried = int(action.get("carriedUnchanged") or 0)
        except (TypeError, ValueError):
            carried = 0
        mark = f", carried unchanged {carried} meetings" if carried else ""
        lines.append(
            f"- id {action.get('actionId')}: [{action.get('priority')}] "
            f"({action.get('persona')}; assignee {action.get('assignee') or 'founder'}) "
            f"{action.get('title')}{mark}"
        )
    return "\n".join(lines) or "(none)"


def phase_usage(
    doc: dict[str, Any],
    *,
    phase: str,
    started: float | None,
    usage: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Stamp how long a phase took, and keep the provider usage when a call failed."""
    seconds = dict(doc.get("phaseSeconds") or {})
    if phase and started is not None:
        seconds[phase] = round(time.monotonic() - started, 1)
    stored = dict(doc)
    if usage:
        from openrouter_client import add_usage

        stored["usage"] = add_usage(doc.get("usage"), usage)
    stored["phaseSeconds"] = seconds
    return stored


def _open_ask_text(doc: dict[str, Any]) -> str:
    raw_sheet = doc.get("factSheet")
    sheet = raw_sheet if isinstance(raw_sheet, dict) else {}
    raw_asks = sheet.get("openAsks")
    rows = raw_asks if isinstance(raw_asks, list) else []
    lines = [f"- id {row.get('id')}: {row.get('line') or row.get('ask')}" for row in rows if isinstance(row, dict)]
    return "\n".join(lines) or "(none)"


def ensure_stuck(
    table: Any,
    doc: dict[str, Any],
    minutes: dict[str, Any],
    messages: list[dict[str, str]],
    profiles: dict[str, Any],
    chair_id: str,
    seat_ids: set[str],
    call: Any,
) -> dict[str, Any]:
    """One more minutes reply when a stuck item is uncovered, then the phase fails."""
    import board_meeting
    import board_meeting_json
    import board_stuck

    if board_stuck.covered(table, minutes):
        return minutes
    follow = [*messages, {"role": "user", "content": board_stuck.retry_text(table)}]
    raw, _completion = board_meeting_json.chair_object(
        call,
        doc,
        follow,
        list_key=None,
        tag="board_meeting_synthesis_stuck",
        tokens=4000,
        phase="synthesis",
    )
    second = board_meeting.normalize_minutes(
        raw,
        agenda=doc.get("agenda") or [],
        persona_ids=set(profiles),
        default_persona=chair_id,
        active_seat_ids=seat_ids,
    )
    if not board_stuck.covered(table, second):
        raise board_meeting.MeetingError("A stuck item needs an ask, a task, or a close")
    return second
