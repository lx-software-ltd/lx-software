"""Three headline sentences from the review JSON.

The template is stored beside today's seat-written narrative. It becomes
the narrative only when ``phase2.headlineFromTemplate`` is on, so nothing
the founder reads changes until that switch is set.
"""

from __future__ import annotations

from typing import Any

import board_phase2


def three(pack: dict[str, Any]) -> str:
    tasks = pack.get("tasks") or {}
    holds = pack.get("holds") or {}
    spend = pack.get("spend") or {}
    sentences = [
        (
            f"Delivered {int(tasks.get('delivered') or 0)}, "
            f"{int(tasks.get('running') or 0)} still running, "
            f"{int(tasks.get('blocked') or 0)} blocked."
        ),
        f"Holds executed {int(holds.get('executed') or 0)} and vetoed {int(holds.get('vetoed') or 0)}.",
        (
            f"Staff spend was {float(spend.get('staffUsd') or 0):.2f} USD "
            f"of a {float(spend.get('budgetUsd') or 0):.2f} USD budget."
        ),
    ]
    return " ".join(sentences)


def attach(table: Any, doc: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
    template = three(doc.get("headline") or {})
    doc["headlineTemplate"] = template
    if board_phase2.headline_from_template(settings):
        doc["narrative"] = template
    try:
        import board_duty_yield

        doc["dutyYield"] = board_duty_yield.recount(table)
    except Exception:
        import logging

        logging.getLogger(__name__).debug("suppressed", exc_info=True)
    try:
        import board_lessons

        board_lessons.tick(table)
        doc["lessonLines"] = board_lessons.memo_lines(table)
    except Exception:
        import logging

        logging.getLogger(__name__).debug("suppressed", exc_info=True)
        doc["lessonLines"] = []
    return doc


def maybe_create(table: Any, settings: dict[str, Any]) -> dict[str, Any] | None:
    if board_phase2.headline_from_template(settings):
        return None
    import json

    import board_hk
    import board_staff
    import board_store
    from http_common import _log_event

    date_hkt = board_hk.today_hkt()
    duty_id = f"review-headline:{date_hkt}"
    try:
        import board_triage

        if board_triage.find_open_event_task(table, "duty", duty_id):
            return None
    except Exception:
        import logging

        logging.getLogger(__name__).debug("suppressed", exc_info=True)
    for status in ("delivered", "failed", "cancelled"):
        for row in board_store.list_tasks(table, status, limit=50):
            ref = row.get("eventRef") or {}
            if ref.get("kind") == "duty" and str(ref.get("id") or "") == duty_id:
                return None
    import board_review

    pack = board_review.headline_pack(table, settings, date_hkt)
    brief = (
        "Write the three-sentence headline for today's review from this JSON. "
        "When staleDutiesClosed is not zero, mention that count and the tasks in staleDutyBriefs.\n\n"
        + json.dumps(pack, ensure_ascii=False)[:3500]
    )
    try:
        return board_staff.create_task(
            table,
            settings,
            assignee="business-analyst",
            origin="duty",
            brief=brief,
            deliverable_type="markdown",
            sla_hours=1,
            event_ref={"kind": "duty", "id": duty_id},
            created_by="board_review",
        )
    except board_staff.StaffError as exc:
        _log_event("info", tag="board_review_headline_duty_skipped", error=str(exc)[:200])
        return None
