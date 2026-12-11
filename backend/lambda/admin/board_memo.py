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
    from mail_kit.build import build_mail
    from mail_kit.model import Delivery, Headline, Message, Section, Template
    from mail_kit.subjects import internal_subject
    from mail_outbound import deliver, environment_name

    date = str(review.get("date") or "").strip()
    memo = str(review.get("memo") or "").strip() or "No memo yet."
    message = Message(
        catalogue_id="lx.board.daily-review",
        template=Template.DIGEST,
        brand="siutindei",
        blocks=(Headline(f"Siu Tin Dei board memo {date}".strip()), Section("Memo", (memo,))),
        subject=internal_subject("Siu Tin Dei", "Board", f"memo {date}".strip()),
        job_id=date,
    )
    delivery = Delivery(
        from_address=f"board@{board_mail.mail_domain()}",
        from_name="Siu Tin Dei Board",
        to=(digest_to,),
        environment=environment_name(),
    )
    built = build_mail(message, delivery)
    result = deliver(
        message,
        delivery,
        client=board_mail._ses_client(),  # noqa: SLF001 - the mail tests stub this client
        index_table=table,
        sent_by="board_memo",
    )
    return result, built.html or ""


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
