"""A stored daily memo of at most 250 words. The model draft stays off by default."""

from __future__ import annotations

from typing import Any

import board_mail
import board_phase2
import board_store
import board_voice
from http_common import _log_event


def _asks(review: dict[str, Any]) -> list[str]:
    asks: list[str] = []
    for row in review.get("openAsks") or []:
        if isinstance(row, dict):
            line = str(row.get("ask") or row.get("line") or "").strip()
        else:
            line = str(row).strip()
        if line:
            asks.append(line)
    return asks


def _lines(text: str) -> list[str]:
    return [line.strip() for line in str(text or "").splitlines() if line.strip()]


def _sentences(text: str) -> list[str]:
    out: list[str] = []
    for line in _lines(text):
        pieces = [piece.strip() for piece in line.split(". ") if piece.strip()]
        if len(pieces) <= 1:
            out.append(line)
            continue
        for piece in pieces:
            out.append(piece if piece.endswith(".") else f"{piece}.")
    return out


def _clip_words(text: str, limit: int) -> str:
    words = str(text or "").split()
    if len(words) <= limit:
        return " ".join(words)
    return " ".join(words[:limit])


def render(review: dict[str, Any], compact: str = "", stop: str = "") -> str:
    """Keep whole lines. The stop line and the asks are kept ahead of the scoreboard."""
    stop_line = str(stop or "Stop carrying items with no owner.").strip() or "Stop."
    asks = _asks(review)[:3]
    kept_asks: list[str] = []
    for ask in asks:
        if board_voice.word_count(" ".join([*kept_asks, ask, stop_line])) <= board_voice.MEMO_MAX_WORDS:
            kept_asks.append(ask)
    if board_voice.word_count(stop_line) > board_voice.MEMO_MAX_WORDS:
        return _clip_words(stop_line, board_voice.MEMO_MAX_WORDS)
    budget = board_voice.MEMO_MAX_WORDS - board_voice.word_count(" ".join([*kept_asks, stop_line]))
    body: list[str] = []
    for line in _lines(str(review.get("scoreboard") or "")) + _sentences(compact):
        cost = board_voice.word_count(line)
        if cost <= budget:
            body.append(line)
            budget -= cost
    return " ".join([*body, *kept_asks, stop_line])


def attach(review: dict[str, Any], table: Any, settings: dict[str, Any] | None = None) -> str:
    import board_cycle
    import board_strategy

    stored = settings if isinstance(settings, dict) else board_store.load_settings(table)
    drafted = "" if stored.get("_skipMemoModel") else board_cycle.model_memo(review, table, stored)
    text = drafted or render(review, compact=board_strategy.for_pack(table))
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
