"""Parent confirmation and provider lead through the kit."""

from __future__ import annotations

from typing import Any

from mail_kit.model import Delivery, Greeting, Headline, Message, Paragraph, Template
from mail_outbound import deliver, environment_name


def _hello() -> str:
    from mail_addresses import hello_address

    return hello_address()


def parent_message(to: str, provider_name: str = "") -> tuple[Message, Delivery]:
    who = provider_name.strip() or "the provider"
    message = Message(
        catalogue_id="lx.leads.parent-confirm",
        template=Template.TRANSACTIONAL,
        brand="siutindei",
        subject="We have passed your request to the provider",
        why="because you asked us to contact a provider",
        blocks=(
            Headline("We have passed your request to the provider"),
            Greeting("Hello,"),
            Paragraph(f"Thanks — we have introduced you to {who}. They will contact you shortly."),
        ),
    )
    address = _hello()
    delivery = Delivery(
        from_address=address,
        from_name="Siu Tin Dei",
        to=(to,),
        reply_to=address,
        environment=environment_name(),
    )
    return message, delivery


def provider_message(to: str, summary: str) -> tuple[Message, Delivery]:
    body = summary.strip() or "A parent asked to be introduced. Please reply within one working day."
    message = Message(
        catalogue_id="lx.leads.provider-handoff",
        template=Template.LETTER,
        brand="siutindei",
        subject="New parent lead from Siu Tin Dei",
        why="because a parent asked to be introduced",
        blocks=(Greeting("Hello,"), Paragraph(body)),
    )
    address = _hello()
    delivery = Delivery(
        from_address=address,
        from_name="Siu Tin Dei",
        to=(to,),
        reply_to=address,
        environment=environment_name(),
        automatic=False,
    )
    return message, delivery


def _sent(kit: Any, to: str) -> dict[str, Any]:
    import board_mail

    if not kit.ok:
        raise board_mail.MailError(f"SES refused to send ({kit.error or kit.skipped or 'send_failed'}).")
    return {"ok": True, "sesMessageId": kit.ses_message_id, "to": [to]}


def finish_relay(
    ctx: Any, out: dict[str, Any], provider: str, parent: str, summary: str, provider_name: str = ""
) -> dict[str, Any]:
    import board_mail

    if not board_mail.sending_enabled():
        out["sent"] = False
        out["note"] = "Mail sending is off; the hand-off is recorded as a board action" + (
            " and sent to the provider on WhatsApp." if out.get("providerPhone") else " only."
        )
        return out
    sent_by = getattr(ctx, "persona_id", "coo")
    client = board_mail._ses_client()  # noqa: SLF001
    if provider:
        message, delivery = provider_message(provider, summary)
        out["provider"] = _sent(
            deliver(message, delivery, client=client, index_table=ctx.table, sent_by=sent_by), provider
        )
    message, delivery = parent_message(parent, provider_name)
    out["parent"] = _sent(deliver(message, delivery, client=client, index_table=ctx.table, sent_by=sent_by), parent)
    out["sent"] = True
    return out
