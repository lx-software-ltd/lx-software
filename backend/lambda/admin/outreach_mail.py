"""Provider outreach through the kit."""

from __future__ import annotations

from mail_kit.model import Delivery, Greeting, Message, Paragraph, Reason, SignOff, Template
from mail_outbound import deliver, environment_name

_SIGNOFFS = frozenset(
    {
        "the siutindei team",
        "the siu tin dei team",
        "小天地團隊",
        "thank you,\npartnerships\nsiu tin dei",
        "thank you,\npartnerships\nthe siu tin dei team",
    }
)


def _customer_subject(subject: str) -> str:
    from mail_kit.textutil import clip, single_line

    text = single_line(subject).replace("[", "").replace("]", "").replace("!", "")
    return clip(text, 120) or "A note from Siu Tin Dei"


def _letter_body(text: str) -> tuple[str, str]:
    parts = [part.strip() for part in text.strip().split("\n\n") if part.strip()]
    while parts:
        last = parts[-1]
        low = last.lower()
        if low in _SIGNOFFS or low.startswith("thank you,"):
            parts.pop()
            continue
        if low.startswith("you are receiving this because") or last.startswith("你收到這封信"):
            parts.pop()
            continue
        break
    greeting = "Hello,"
    rest = "\n\n".join(parts)
    from board_letter import _is_salutation

    first, sep, remainder = rest.partition("\n")
    if sep and _is_salutation(first) and remainder.strip():
        greeting = first.strip() or greeting
        rest = remainder.strip()
    return greeting, rest or text.strip()


def sequence_message(
    *,
    subject: str,
    body: str,
    to: str,
    unsubscribe_url: str,
) -> tuple[Message, Delivery]:
    import board_mail
    import board_outreach

    greeting, rest = _letter_body(body)
    message = Message(
        catalogue_id="lx.outreach.sequence",
        template=Template.LETTER,
        brand="siutindei",
        subject=_customer_subject(subject),
        why=Reason(
            en="because this organisation looks after children in Hong Kong and is not listed yet",
            zh_hk="因為這機構照顧香港的兒童，而且尚未在小天地上架",
        ),
        blocks=(Greeting(greeting), Paragraph(rest), SignOff("The Siu Tin Dei team\n小天地團隊")),
    )
    delivery = Delivery(
        from_address=board_outreach.from_address(),
        from_name="Siu Tin Dei Partnerships",
        to=(to,),
        reply_to=board_outreach.reply_to_address(),
        questions=f"partnerships@{board_mail.mail_domain()}",
        environment=environment_name(),
        automatic=True,
        html=False,
        unsubscribe_url=unsubscribe_url,
    )
    return message, delivery


def send(subject: str, body: str, to: str, unsubscribe_url: str, prospect_id: str) -> tuple[dict[str, str], bytes]:
    import board_outreach

    message, delivery = sequence_message(subject=subject, body=body, to=to, unsubscribe_url=unsubscribe_url)
    kit = deliver(
        message,
        delivery,
        client=board_outreach._ses_client(),  # noqa: SLF001
        configuration_set=board_outreach.CONFIG_SET,
        email_tags=(("prospectId", (prospect_id or "none")[:256]),),
    )
    if not kit.ok:
        raise RuntimeError(kit.error or kit.skipped or "send_failed")
    return {"MessageId": kit.ses_message_id}, kit.raw
