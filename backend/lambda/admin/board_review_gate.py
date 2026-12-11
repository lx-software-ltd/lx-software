"""Review lines the digest lists before the headline.

Open asks come first. Drops, blocks and duty figures follow, from the
snapshot ``compile`` already stores.
"""

from __future__ import annotations

from typing import Any


def gate_fields(table: Any) -> dict[str, Any]:
    import board_actions
    import board_founder
    import board_lessons

    return {
        "openAsks": board_founder.open_asks(table),
        "actionDrops": board_actions.recent_drops(table),
        "lessonBlocks": board_lessons.recent_blocks(table),
    }


def front(review: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    for row in review.get("openAsks") or []:
        if isinstance(row, dict):
            text = str(row.get("line") or row.get("ask") or "").strip()
            if text:
                lines.append(text)
    scoreboard = review.get("scoreboard")
    if isinstance(scoreboard, str) and scoreboard.strip():
        lines.append("Scoreboard")
        lines.extend(line for line in scoreboard.splitlines() if line.strip())
    raw_duties = review.get("dutyYield")
    duties = raw_duties if isinstance(raw_duties, dict) else {}
    for duty, row in list(duties.items())[:8]:
        if not isinstance(row, dict):
            continue
        lines.append(
            f"{duty}: delivered {row.get('delivered', 0)}, returned {row.get('returned', 0)}, "
            f"blocked {row.get('blocked', 0)}, spend USD {row.get('spendUsd', 0)}"
        )
    drops = [row for row in review.get("actionDrops") or [] if isinstance(row, dict)]
    if drops:
        titles = [str(row.get("title") or "") for row in drops if str(row.get("title") or "")]
        lines.append("Dropped repeats in the last 14 days: " + "; ".join(titles))
    for row in review.get("lessonBlocks") or []:
        if isinstance(row, dict):
            lines.append(f"Blocked: {row.get('sentence')} stopped {row.get('proposal')}")
    return lines
