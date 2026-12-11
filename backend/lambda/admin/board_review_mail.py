"""Daily review as a digest. The admin page stores this same HTML."""

from __future__ import annotations

from typing import Any

from mail_kit.build import build_mail
from mail_kit.model import Delivery, Headline, Message, Section, Template
from mail_kit.send import SendResult
from mail_kit.subjects import internal_subject
from mail_outbound import environment_name


def render_html(review: dict[str, Any]) -> str:
    return _built(review).html or ""


def render_text(review: dict[str, Any]) -> str:
    return _built(review).text


def send(table: Any, review: dict[str, Any], digest_to: str) -> tuple[SendResult, str]:
    import board_mail
    from mail_outbound import deliver

    message, delivery = _pair(review, digest_to)
    built = build_mail(message, delivery)
    result = deliver(
        message,
        delivery,
        client=board_mail._ses_client(),  # noqa: SLF001 - the mail tests stub this client
        index_table=table,
        sent_by="board_review",
    )
    return result, built.html or ""


def _built(review: dict[str, Any]):
    message, delivery = _pair(review, "operator@example.com")
    return build_mail(message, delivery)


def _pair(review: dict[str, Any], digest_to: str) -> tuple[Message, Delivery]:
    import board_mail
    import board_review

    date = str(review.get("date") or "").strip()
    happened = f"daily review {date}".strip()
    blocks: list[Headline | Section] = [Headline(f"Siu Tin Dei daily review {date}".strip())]
    for _sid, title, lines in board_review.digest_section_lines(review):
        blocks.append(Section(str(title), tuple(str(line) for line in lines)))
    message = Message(
        catalogue_id="lx.board.daily-review",
        template=Template.DIGEST,
        brand="siutindei",
        blocks=tuple(blocks),
        subject=internal_subject("Siu Tin Dei", "Board", happened),
        job_id=date,
    )
    delivery = Delivery(
        from_address=f"board@{board_mail.mail_domain()}",
        from_name="Siu Tin Dei Board",
        to=(digest_to,),
        environment=environment_name(),
    )
    return message, delivery
