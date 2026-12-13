"""Board replies and other seat-written mail through the kit."""

from __future__ import annotations

from typing import Any

from mail_kit.model import Attachment, Delivery, Greeting, Message, Paragraph, SignOff, Template
from mail_outbound import environment_name

_OLD_SIGNOFF = ("the siutindei team", "the siu tin dei team", "小天地團隊")


def from_name(address: str) -> tuple[str, str | None]:
    from contract_constants import PARTNER_KEY_FROM
    from mail_addresses import mail_domain

    local = address.split("@", 1)[0].lower()
    domain = mail_domain()
    if address.lower() == PARTNER_KEY_FROM.lower():
        return "LX Software Security", None
    if local == "board":
        return "Siu Tin Dei Board", None
    if local == "billing":
        return "Siu Tin Dei Billing", address
    if local == "news":
        return "Siu Tin Dei", f"hello@{domain}"
    return "Siu Tin Dei", address


def _is_salutation(line: str) -> bool:
    low = line.strip().lower()
    if low in {"hi", "hi,", "hello", "hello,"}:
        return True
    return low.startswith(("dear ", "hi ", "hello "))


def _split_body(text: str) -> tuple[str, str]:
    lines = text.strip().splitlines()
    while lines and not lines[-1].strip():
        lines.pop()
    if lines and lines[-1].strip().lower() in _OLD_SIGNOFF:
        lines = lines[:-1]
        while lines and not lines[-1].strip():
            lines.pop()
    return "\n".join(lines).strip(), "The Siu Tin Dei team"


def letter_for(plan: dict[str, Any], *, sent_by: str) -> tuple[Message, Delivery]:
    from contract_constants import PARTNER_KEY_FROM
    from mail_addresses import normalize_email, resolve_mailbox

    try:
        address = resolve_mailbox(plan.get("fromMailbox"), partner=sent_by == "partner-key")
    except ValueError as exc:
        import board_mail

        raise board_mail.MailError(str(exc)) from exc
    to = tuple(normalize_email(a) for a in (plan.get("to") or []) if a)
    cc = tuple(normalize_email(a) for a in (plan.get("cc") or []) if a)
    body, sign = _split_body(str(plan.get("text") or plan.get("body") or ""))
    name, reply_to = from_name(address)
    in_reply_to = _msgid(plan.get("inReplyTo"))
    refs = tuple(mid for mid in (_msgid(x) for x in (plan.get("references") or [])) if mid)
    partner = address.lower() == PARTNER_KEY_FROM.lower()
    why = "because you wrote to the board" if in_reply_to else "because the board sent you this message"
    attachments: list[Attachment] = []
    for att in plan.get("attachments") or []:
        if not isinstance(att, dict):
            continue
        payload = att.get("content")
        if not isinstance(payload, (bytes, bytearray)):
            continue
        attachments.append(
            Attachment(
                str(att.get("filename") or "attachment.bin")[:180],
                bytes(payload),
                str(att.get("contentType") or "application/octet-stream"),
            )
        )
    greeting = ""
    rest = body
    first, sep, remainder = body.partition("\n")
    if sep and _is_salutation(first) and remainder.strip():
        greeting = first.strip()
        rest = remainder.strip()
    blocks: list[Any] = []
    if greeting:
        blocks.append(Greeting(greeting))
    if rest:
        blocks.append(Paragraph(rest))
    elif not greeting:
        blocks.append(Paragraph(body or "(no body)"))
    blocks.append(SignOff(sign))
    message = Message(
        catalogue_id="lx.board.reply",
        template=Template.LETTER,
        brand="lx-software" if partner else "siutindei",
        subject=str(plan.get("subject") or "(no subject)").replace("[", "").replace("]", "").replace("!", "")
        or "(no subject)",
        why=why,
        blocks=tuple(blocks),
    )
    delivery = Delivery(
        from_address=address,
        from_name=name,
        to=to,
        cc=cc,
        reply_to=reply_to,
        questions=address if partner else None,
        environment=environment_name(),
        in_reply_to=in_reply_to,
        references=refs,
        board_seat=None if partner else (sent_by[:80] or None),
        automatic=False,
        attachments=tuple(attachments),
    )
    return message, delivery


def preview_card(
    ctx: Any,
    args: dict[str, Any],
    *,
    op: str,
    plan_for: Any,
    enabled: Any,
    mail_error: type[BaseException],
) -> dict[str, Any]:
    """The subject and text the seat approves are the ones the kit sends."""
    try:
        plan = plan_for(ctx.table, op, args)
    except mail_error as exc:
        return {"error": str(exc)}
    message, delivery = letter_for(plan, sent_by="preview")
    from mail_kit.build import build_mail
    from mail_kit.model import MailKitError

    try:
        built = build_mail(message, delivery)
    except MailKitError as exc:
        return {"error": str(exc)}
    return {
        "kind": "email",
        "from": plan.get("fromMailbox"),
        "to": plan.get("to") or [],
        "cc": plan.get("cc") or [],
        "subject": built.subject,
        "text": built.text,
        "threadId": plan.get("threadId"),
        "sendEnabled": enabled(),
    }


def _msgid(value: Any) -> str | None:
    from mail_addresses import clean_msgid

    text = clean_msgid(value)
    if text.startswith("<") and ">" in text:
        return text[: text.index(">") + 1]
    return None
