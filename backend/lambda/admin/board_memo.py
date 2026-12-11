"""A stored daily memo of at most 250 words. D4, without the model cycle."""

from __future__ import annotations

from typing import Any

import board_mail
import board_phase2
import board_store
import board_voice
from http_common import _log_event


def _clip_words(text: str, limit: int) -> str:
    words = str(text or "").split()
    if len(words) <= limit:
        return " ".join(words)
    return " ".join(words[:limit])


def render(review: dict[str, Any], compact: str = "", stop: str = "") -> str:
    scoreboard = str(review.get("scoreboard") or "").strip()
    asks: list[str] = []
    for row in review.get("openAsks") or []:
        if isinstance(row, dict):
            line = str(row.get("ask") or row.get("line") or "").strip()
            if line:
                asks.append(line)
        elif str(row).strip():
            asks.append(str(row).strip())
    stop_line = str(stop or "Stop carrying items with no owner.").strip()
    parts = [scoreboard, str(compact or "").strip()]
    if asks:
        parts.append("Asks: " + " ".join(asks[:3]))
    parts.append(stop_line)
    return _clip_words(" ".join(part for part in parts if part), board_voice.MEMO_MAX_WORDS)


def attach(review: dict[str, Any], table: Any) -> str:
    import board_strategy

    text = render(review, compact=board_strategy.for_pack(table))
    review["memo"] = text
    return text


def send_mail(table: Any, review: dict[str, Any], digest_to: str) -> tuple[Any, str]:
    """Send the stored memo instead of the long digest."""
    import board_review_mail

    return board_review_mail.send_memo(table, review, digest_to)


def deliver_review(table: Any, settings: dict[str, Any], review: dict[str, Any]) -> dict[str, Any]:
    import board_review
    import board_review_mail

    digest_to = str((settings.get("review") or {}).get("digestTo") or "").strip()
    if not digest_to:
        _log_event("info", tag="board_review_digest_skipped", reason="empty digestTo")
        return {"ok": True, "skipped": "empty digestTo"}
    if not board_mail.sending_enabled():
        _log_event("info", tag="board_review_digest_skipped", reason="sending disabled")
        return {"ok": True, "skipped": "sending disabled"}
    if board_phase2.memo_mail(settings):
        result, html_body = send_mail(table, review, digest_to)
    else:
        review = {**review, "promotion": board_review._promotion_section()}
        result, html_body = board_review_mail.send(table, review, digest_to)
    if not result.ok:
        raise board_mail.MailError(f"Daily review was not sent ({result.error or result.skipped or 'send_failed'}).")
    review = {**review, "digestHtml": html_body, "digestSentAt": board_store.now_iso()}
    if review.get("date"):
        board_store.put_review_snapshot(table, str(review["date"]), review)
    return {"ok": True, "sent": {"ok": True, "sesMessageId": result.ses_message_id}}
