"""Shared sample builder. Every address except the product mailboxes is example.com."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from mail_kit.model import Block, Delivery, Message, Reason, Severity, Template
from mail_kit.subjects import customer_subject, internal_subject

SENT = datetime(2026, 12, 11, 0, 43, tzinfo=timezone.utc)


@dataclass(frozen=True)
class Sample:
    title: str
    message: Message
    delivery: Delivery
    snapshot: bool = True


def notice(
    *,
    title: str,
    catalogue_id: str,
    brand: str,
    product: str,
    area: str,
    happened: str,
    sender: str,
    name: str,
    blocks: tuple[Block, ...],
    reference: str = "",
    severity: Severity,
    job_id: str,
    recipient: str = "owner@example.com",
) -> Sample:
    return Sample(
        title=title,
        message=Message(
            catalogue_id=catalogue_id,
            template=Template.NOTICE,
            brand=brand,
            severity=severity,
            area=area,
            subject=internal_subject(product, area, happened, reference),
            job_id=job_id,
            sent_at=SENT,
            blocks=blocks,
        ),
        delivery=_delivery(catalogue_id, sender, name, recipient),
    )


def customer(
    *,
    title: str,
    catalogue_id: str,
    template: Template,
    brand: str,
    subject: str,
    sender: str,
    name: str,
    why: str | Reason,
    blocks: tuple[Block, ...],
    recipient: str = "patron@example.com",
    reply_to: str | None = None,
    locale: str = "en",
    snapshot: bool = True,
    reference: str = "",
    automatic: bool | None = None,
    unsubscribe_url: str | None = None,
    in_reply_to: str | None = None,
    references: tuple[str, ...] = (),
    board_seat: str | None = None,
    html: bool | None = None,
    questions: str | None = None,
) -> Sample:
    return Sample(
        title=title,
        snapshot=snapshot,
        message=Message(
            catalogue_id=catalogue_id,
            template=template,
            brand=brand,
            locale=locale,
            subject=customer_subject(subject, reference),
            why=why,
            sent_at=SENT,
            blocks=blocks,
        ),
        delivery=_delivery(
            catalogue_id,
            sender,
            name,
            recipient,
            reply_to=reply_to,
            automatic=automatic,
            unsubscribe_url=unsubscribe_url,
            in_reply_to=in_reply_to,
            references=references,
            board_seat=board_seat,
            html=html,
            questions=questions,
        ),
    )


def _delivery(
    catalogue_id: str,
    sender: str,
    name: str,
    recipient: str,
    reply_to: str | None = None,
    *,
    automatic: bool | None = None,
    unsubscribe_url: str | None = None,
    in_reply_to: str | None = None,
    references: tuple[str, ...] = (),
    board_seat: str | None = None,
    html: bool | None = None,
    questions: str | None = None,
) -> Delivery:
    return Delivery(
        from_address=sender,
        from_name=name,
        to=(recipient,),
        environment="production",
        message_id=f"<{catalogue_id}@example.com>",
        reply_to=reply_to,
        automatic=automatic,
        unsubscribe_url=unsubscribe_url,
        in_reply_to=in_reply_to,
        references=references,
        board_seat=board_seat,
        html=html,
        questions=questions,
    )
