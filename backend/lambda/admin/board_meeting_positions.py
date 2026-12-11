"""Parse one member's position reply.

``parse_json_object_text`` stays an object parser for every other caller.
A stand-up reply is often a top-level array, or an object whose list is
named ``positions``. Either shape is accepted here. A reply that still
does not parse is asked once, then stored as "No position." The raw JSON
is never kept as the position text.
"""

from __future__ import annotations

import json
from typing import Any, Callable

from openrouter_client import OpenRouterError, parse_json_object_text
from openrouter_message import strip_code_fences

NO_POSITION = "No position."


def _speak(
    meeting: Any, table: Any, doc: dict[str, Any], *, profile: dict[str, Any], messages: list[dict[str, Any]]
) -> Any:
    """A stand-up speaks from the fact sheet. A deep dive keeps its tools."""
    from types import SimpleNamespace

    if str(doc.get("mode") or "standup") == "deepDive":
        return meeting._member_call(
            table,
            doc,
            profile=profile,
            phase="positions",
            messages=messages,
            json_mode=True,
            max_tokens=1400,
            tag="board_meeting_position",
        )
    completion = meeting._call(
        table,
        doc,
        messages=messages,
        json_mode=True,
        max_tokens=1400,
        tag="board_meeting_position",
    )
    return SimpleNamespace(text=completion.text, usage=completion.usage, model=completion.model, calls=[])


def followup(messages: list[dict[str, Any]], bad: str, error: str) -> list[dict[str, Any]]:
    """One completion: the bad reply is shown, and no tools are offered."""
    return [
        *messages,
        {"role": "assistant", "content": (bad or "")[:8000]},
        {"role": "user", "content": retry_prompt(error)},
    ]


def retry_prompt(error: str) -> str:
    detail = str(error or "invalid JSON")[:300]
    return (
        "Your previous reply could not be read as positions (" + detail + "). "
        'Return one JSON object only: {"items":[{"agendaIndex":1,"position":"",'
        '"risks":[],"proposedActions":[]}]}. No markdown and no prose outside the JSON.'
    )


def settle(text: str, *, agenda_len: int, again: Callable[[str], str] | None = None) -> dict[str, Any]:
    """Normalised positions, or one "No position." item per agenda row."""
    data, error = _try(text, agenda_len)
    if data is not None:
        return data
    if again is not None:
        try:
            second = again(error)
        except OpenRouterError:
            second = ""
        data, _second_error = _try(second, agenda_len)
        if data is not None:
            return data
    return _none(agenda_len)


def normalize_positions(raw: dict[str, Any], *, agenda_len: int) -> dict[str, Any]:
    import board_meeting as meeting

    items_out: list[dict[str, Any]] = []
    raw_items = raw.get("items")
    if isinstance(raw_items, list):
        for it in raw_items:
            if not isinstance(it, dict):
                continue
            idx = it.get("agendaIndex")
            try:
                idx_int = meeting._whole(idx)
            except (TypeError, ValueError):
                idx_int = len(items_out) + 1
            idx_int = min(max(1, idx_int), max(1, agenda_len))
            actions = []
            proposed = it.get("proposedActions")
            for action in (proposed or [])[:2] if isinstance(proposed, list) else []:
                norm = meeting.normalize_action_proposal(action)
                if norm:
                    actions.append(norm)
            items_out.append(
                {
                    "agendaIndex": idx_int,
                    "position": meeting._clean(it.get("position"), 1500),
                    "risks": [meeting._clean(r, 200) for r in (it.get("risks") or []) if meeting._clean(r, 200)][:3]
                    if isinstance(it.get("risks"), list)
                    else [],
                    "proposedActions": actions,
                }
            )
            if len(items_out) >= meeting.MAX_AGENDA_ITEMS:
                break
    return {"items": items_out}


def _try(text: str, agenda_len: int) -> tuple[dict[str, Any] | None, str]:
    parsed, error = _load(text)
    coerced = _coerce(parsed)
    if coerced is None:
        return None, error or "Model response is not a positions object"
    data = normalize_positions(coerced, agenda_len=agenda_len)
    if not any(str(item.get("position") or "").strip() for item in data["items"]):
        return None, "The reply had no position text"
    return data, ""


def _load(text: str) -> tuple[Any, str]:
    cleaned = strip_code_fences(text or "").lstrip()
    if cleaned.startswith("["):
        end = cleaned.rfind("]")
        if end > 0:
            try:
                parsed = json.loads(cleaned[: end + 1])
            except json.JSONDecodeError as exc:
                return None, str(exc)
            if isinstance(parsed, list):
                return parsed, ""
    try:
        return parse_json_object_text(text), ""
    except OpenRouterError as exc:
        return None, str(exc)


def _coerce(parsed: Any) -> dict[str, Any] | None:
    if isinstance(parsed, list):
        return {"items": parsed}
    if not isinstance(parsed, dict):
        return None
    if isinstance(parsed.get("items"), list):
        return parsed
    if isinstance(parsed.get("positions"), list):
        return {"items": parsed["positions"]}
    return None


def member_user_prompt(agenda_text: str) -> str:
    """What each stand-up voice is asked. A missing fact is an assumption, not a question."""
    return (
        "Today's agenda:\n"
        f"{agenda_text}\n\n"
        "For EACH agenda item, give your position from your mandate. Return strict JSON only:\n"
        '{"items": [{"agendaIndex": 1, "position": "<= 120 words, first person", '
        '"risks": ["<= 3 short items"], "proposedActions": [{"title": "imperative, <= 100 chars", '
        '"detail": "what done looks like, <= 60 words", "priority": "now|next|later", '
        '"effort": "S|M|L", "dueInDays": 7, "metric": "how we know it worked"}]}]}\n'
        "At most 2 proposed actions per agenda item. If an open action already covers it, say so in the "
        "position and do not propose a duplicate. The fact sheet is the shared read. "
        "When a fact is not on the sheet, state the assumption and what follows from it. "
        "Do not ask for the fact. No markdown, no prose outside the JSON."
    )


def run_phase(table: Any, doc: dict[str, Any]) -> dict[str, Any]:
    """Ask every member for positions. One slow call does not fail the meeting."""
    import board_meeting as meeting

    profiles, charter = meeting._profiles(table)
    agenda_text = meeting._agenda_text(doc)
    import board_factsheet

    failures: list[tuple[str, OpenRouterError]] = []

    def _one(persona_id: str) -> list[dict[str, Any]]:
        profile = profiles[persona_id]
        prompt = member_user_prompt(agenda_text)
        messages = [
            {
                "role": "system",
                "content": meeting.board_personas.render_system_prompt(
                    profile,
                    charter,
                    meeting_role=meeting.MEETING_ROLE_MEMBER,
                    meeting_mode=str(doc.get("mode") or "standup"),
                ),
            },
            {"role": "system", "content": board_factsheet.speaker_pack(doc, persona_id)},
            {"role": "user", "content": prompt},
        ]
        try:
            result = _speak(meeting, table, doc, profile=profile, messages=messages)
        except OpenRouterError as exc:
            meeting._log_event(
                "warning",
                tag="board_meeting_position_skipped",
                meeting_id=str(doc["meetingId"]),
                persona=persona_id,
                error=str(exc)[:200],
            )
            failures.append((persona_id, exc))
            return [
                {
                    "phase": "positions",
                    "personaId": persona_id,
                    "displayName": profile["displayName"],
                    "title": profile["title"],
                    "text": meeting.POSITION_SKIPPED_TEXT,
                    "data": {"items": [], "skipped": str(exc)[:200]},
                    "usage": meeting.add_usage(None, None),
                    "model": meeting._meeting_model(doc),
                }
            ]

        def again(error: str) -> str:
            second = meeting._call(
                table,
                doc,
                messages=followup(messages, result.text, error),
                json_mode=True,
                max_tokens=1400,
                tag="board_meeting_position_retry",
            )
            result.usage = meeting.add_usage(result.usage, second.usage)
            return second.text

        data = settle(result.text, agenda_len=len(doc.get("agenda") or []), again=again)
        turns: list[dict[str, Any]] = []
        tool_turn = meeting._tool_turn(profile, "positions", result.calls)
        if tool_turn:
            turns.append(tool_turn)
        turns.append(
            {
                "phase": "positions",
                "personaId": persona_id,
                "displayName": profile["displayName"],
                "title": profile["title"],
                "text": meeting.render_position_text(data, doc.get("agenda") or []),
                "data": data,
                "usage": result.usage,
                "model": result.model,
            }
        )
        return turns

    import board_meeting_room

    present, absent = board_meeting_room.speakers(doc, table=table)
    order = present or ([str(p["id"]) for p in doc.get("roster") or []] or list(profiles))
    workers = max(1, meeting.BOARD_MAX_PARALLEL_PERSONA_CALLS)
    with meeting.ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(_one, order))
    if failures and len(failures) >= len(order):
        raise failures[0][1]
    out = {
        **doc,
        "attendees": order,
        "absent": absent,
        "promptTokenEstimate": board_factsheet.prompt_tokens(doc, order),
    }
    for turns in results:
        for turn in turns:
            out = meeting._append_turn(table, out, turn)
    return out


def _none(agenda_len: int) -> dict[str, Any]:
    count = max(1, agenda_len)
    return {
        "items": [
            {"agendaIndex": index, "position": NO_POSITION, "risks": [], "proposedActions": []}
            for index in range(1, count + 1)
        ]
    }
