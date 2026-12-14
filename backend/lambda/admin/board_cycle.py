"""Monday strategy review, and the optional model draft of the daily memo.

The memo model stays off until ``phase2.memoModel`` is on. A failed call keeps
the deterministic memo. The phase timeout is the existing 100 seconds.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

import board_budget
import board_hk
import board_phase2
import board_store
import board_voice
from contract_constants import (
    BOARD_CHAIR_DEFAULT,
    BOARD_MEETING_MODES,
    BOARD_PHASE_OPENROUTER_TIMEOUT_SECONDS,
)
from http_common import _log_event

STRATEGY_TOPIC = "Weekly strategy review"


def clock() -> datetime:
    return board_hk.now_hkt()


def scheduled_shape(slot: str, settings: dict[str, Any], now: datetime) -> tuple[str, str, str]:
    """Monday morning is the strategy deep dive. Every other slot stays as stored."""
    if slot == "morning" and now.weekday() == 0:
        return "deepDive", STRATEGY_TOPIC, "strategy"
    mode = str(settings.get("defaultMode") or "standup")
    if mode not in BOARD_MEETING_MODES:
        mode = "standup"
    return mode, "", ""


def start_scheduled(event: dict[str, Any], start_meeting: Callable[..., dict[str, Any]]) -> None:
    """EventBridge entry point: start the slot when settings enable it."""
    import board_meeting

    slot = str(event.get("slot") or "morning")
    if not board_store.event_targets_this_board(event):
        _log_event("info", tag="board_schedule_skipped", slot=slot, reason="other_board")
        return
    table = board_store.records_table()
    settings = board_store.load_settings(table)
    enabled = bool((settings.get("schedule") or {}).get(f"{slot}Enabled"))
    if not enabled:
        _log_event("info", tag="board_schedule_skipped", slot=slot, reason="disabled")
        return
    mode, topic, purpose = scheduled_shape(slot, settings, clock())
    try:
        doc = start_meeting(
            table,
            settings=settings,
            mode=mode,
            chair=str(settings.get("defaultChair") or BOARD_CHAIR_DEFAULT),
            topic=topic,
            owner_sub="schedule",
            trigger=f"schedule:{slot}",
            purpose=purpose,
        )
    except (board_budget.BudgetExceeded, board_meeting.MeetingError) as exc:
        _log_event("warning", tag="board_schedule_skipped", slot=slot, reason=str(exc)[:200])
        return
    _log_event("info", tag="board_schedule_started", slot=slot, meeting_id=doc["meetingId"])


def _memo_prompt(review: dict[str, Any], compact: str) -> str:
    asks: list[str] = []
    for row in review.get("openAsks") or []:
        if isinstance(row, dict):
            line = str(row.get("ask") or row.get("line") or "").strip()
        else:
            line = str(row).strip()
        if line:
            asks.append(line)
    return "\n".join(
        [
            "Write the daily memo in at most 250 words.",
            "Keep the stop line as the last sentence.",
            f"Stop line: {review.get('stop') or 'Stop carrying items with no owner.'}",
            "Scoreboard:",
            str(review.get("scoreboard") or ""),
            "Strategy:",
            compact,
            "Asks:",
            "\n".join(asks[:3]),
        ]
    )


def _keeps_stop(text: str, stop: str) -> bool:
    """The stop line may pick up one trailing period or quote."""

    def bare(value: str) -> str:
        return value.strip().rstrip(" .\"'”’。")

    return bool(bare(stop)) and bare(text).endswith(bare(stop))


def model_memo(review: dict[str, Any], table: Any, settings: dict[str, Any]) -> str:
    """One thinking draft. Empty means the caller keeps the deterministic memo."""
    if not board_phase2.memo_model(settings):
        return ""
    try:
        import board_strategy

        board_budget.check_budget(table, settings)
        completion = board_budget.board_completion(
            table=table,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You write the daily memo for the Siu Tin Dei directory. "
                        "At most 250 words. End with the stop line you are given. No preamble."
                    ),
                },
                {"role": "user", "content": _memo_prompt(review, board_strategy.for_pack(table))},
            ],
            model=board_budget.model_for("memo", settings),
            timeout=int(BOARD_PHASE_OPENROUTER_TIMEOUT_SECONDS),
            temperature=0.3,
            max_tokens=board_budget.completion_limit(True, 900),
            think=True,
            settings=settings,
            tag="board_memo",
        )
    except Exception as exc:
        _log_event("warning", tag="board_memo_model_failed", error=str(exc)[:200])
        return ""
    text = " ".join(str(completion.text or "").split())
    stop = str(review.get("stop") or "Stop carrying items with no owner.").strip() or "Stop."
    if len(text.split()) > board_voice.MEMO_MAX_WORDS or not _keeps_stop(text, stop):
        return ""
    return text
