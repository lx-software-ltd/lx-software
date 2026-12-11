"""Validate a message and render its text, HTML and MIME."""

from __future__ import annotations

import re
from dataclasses import replace
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import formataddr, make_msgid

from mail_kit.brands import get_brand
from mail_kit.layout import check_action_url, layout
from mail_kit.model import CUSTOMER, BuiltMail, Delivery, MailKitError, Message, Template
from mail_kit.render import render_html, render_text
from mail_kit.subjects import check_subject
from mail_kit.textutil import single_line

_ADDRESS = re.compile(r"^[^@\s<>\",;]+@[^@\s<>]+\.[^@\s<>]+$")
_MSGID = re.compile(r"^<[^<>\s]+>$")


def build_mail(message: Message, delivery: Delivery) -> BuiltMail:
    brand = get_brand(message.brand)
    subject = check_subject(message.subject, internal=message.template not in CUSTOMER)
    message = replace(message, subject=subject)
    reply_to, automatic, include_html = _delivery_rules(message, delivery)
    pieces = layout(message, delivery, brand)
    text = render_text(pieces)
    html = render_html(pieces, brand, message.locale) if include_html else None
    return BuiltMail(
        message=message,
        delivery=delivery,
        subject=subject,
        text=text,
        html=html,
        message_id=_message_id(delivery, delivery.from_address),
        reply_to=reply_to,
        automatic=automatic,
    )


def mime_bytes(built: BuiltMail, *, subject: str | None = None, to: tuple[str, ...] | None = None) -> bytes:
    recipients = to if to is not None else built.delivery.to
    chosen = single_line(subject if subject is not None else built.subject)
    # 998 is the SMTP limit. The default of 78 folds X-LX-Mail and splits the catalogue id.
    msg = EmailMessage(policy=SMTP.clone(max_line_length=998))
    msg["From"] = formataddr((single_line(built.delivery.from_name), built.delivery.from_address))
    msg["To"] = ", ".join(recipients)
    if built.reply_to:
        msg["Reply-To"] = built.reply_to
    msg["Subject"] = chosen
    msg["Message-ID"] = built.message_id
    env = single_line(built.delivery.environment)
    msg["X-LX-Mail"] = f"{built.message.catalogue_id}; env={env}; id={built.message_id}"
    if built.automatic:
        msg["Auto-Submitted"] = "auto-generated"
    if built.delivery.unsubscribe_url:
        msg["List-Unsubscribe"] = f"<{built.delivery.unsubscribe_url}>"
        msg["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
    if built.delivery.in_reply_to:
        msg["In-Reply-To"] = built.delivery.in_reply_to
    if built.delivery.references:
        msg["References"] = " ".join(built.delivery.references)
    if built.delivery.board_seat and built.message.brand == "siutindei" and built.message.template is Template.LETTER:
        msg["X-Siutindei-Board"] = single_line(built.delivery.board_seat)[:80]
    msg.set_content(built.text)
    if built.html:
        msg.add_alternative(built.html, subtype="html")
    return msg.as_bytes()


def _delivery_rules(message: Message, delivery: Delivery) -> tuple[str | None, bool, bool]:
    check_address(delivery.from_address, "From")
    if not single_line(delivery.from_name):
        raise MailKitError("The display name is empty.")
    if not delivery.to:
        raise MailKitError("A message needs a recipient.")
    for address in delivery.to:
        check_address(address, "To")
    environment = single_line(delivery.environment)
    if not environment or ";" in environment:
        raise MailKitError("The environment is missing or contains a semicolon.")
    if delivery.unsubscribe_url:
        if message.template not in {Template.LETTER, Template.NEWSLETTER}:
            raise MailKitError("Only a letter or a newsletter carries an unsubscribe link.")
        check_action_url(delivery.unsubscribe_url)
    if delivery.reply_to:
        check_address(delivery.reply_to, "Reply-To")
    if message.template not in CUSTOMER and delivery.reply_to:
        raise MailKitError("Internal mail has no Reply-To.")
    reply_to = delivery.reply_to
    if message.template is Template.LETTER and reply_to is None:
        local = delivery.from_address.split("@", 1)[0]
        if local.lower() != "board":
            reply_to = delivery.from_address
    if message.template in CUSTOMER and message.template is not Template.LETTER and not reply_to:
        raise MailKitError("Customer mail needs a Reply-To a person reads.")
    if delivery.automatic is False and message.template is not Template.LETTER:
        raise MailKitError("Only a letter can be written by a person.")
    automatic = delivery.automatic if message.template is Template.LETTER else True
    if delivery.automatic is None and message.template is Template.LETTER:
        automatic = False
    include_html = True if delivery.html is None else delivery.html
    if not include_html and message.template is not Template.LETTER:
        raise MailKitError("Only a letter can omit the HTML part.")
    if delivery.board_seat and message.template is not Template.LETTER:
        raise MailKitError("Only a letter carries the board seat.")
    if delivery.board_seat and message.brand != "siutindei":
        raise MailKitError("Only a Siu Tin Dei letter carries the board seat.")
    _msgid(delivery.in_reply_to, "In-Reply-To")
    for reference in delivery.references:
        _msgid(reference, "References")
    return reply_to, bool(automatic), include_html


def _message_id(delivery: Delivery, from_address: str) -> str:
    if delivery.message_id:
        _msgid(delivery.message_id, "Message-ID")
        return single_line(delivery.message_id)
    domain = from_address.split("@", 1)[1]
    return make_msgid(domain=domain)


def check_address(value: str, label: str) -> str:
    cleaned = single_line(value)
    if not _ADDRESS.fullmatch(cleaned):
        raise MailKitError(f"{label} is not an email address.")
    return cleaned


def _msgid(value: str | None, label: str) -> None:
    if value is None:
        return
    if not _MSGID.fullmatch(single_line(value)):
        raise MailKitError(f"{label} is not a message id.")
