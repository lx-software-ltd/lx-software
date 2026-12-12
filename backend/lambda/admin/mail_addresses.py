"""Mailbox helpers the customer builders can use without opening AWS."""

from __future__ import annotations

import os
import re
from typing import Any

from contract_constants import PARTNER_KEY_FROM

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")


def normalize_email(value: str) -> str:
    return " ".join(str(value or "").split()).strip().strip("<>").lower()


def clean_msgid(value: Any) -> str:
    return " ".join(str(value or "").split()).strip()


def mail_domain() -> str:
    return (os.environ.get("BOARD_MAIL_DOMAIN") or "siutindei.com").strip().lower()


def newsletter_from() -> str:
    local = (os.environ.get("NEWSLETTER_FROM_LOCAL_PART") or "news").strip() or "news"
    return f"{local}@{mail_domain()}"


def hello_address() -> str:
    return f"hello@{mail_domain()}"


def billing_address() -> str:
    return f"billing@{mail_domain()}"


def outreach_local_part() -> str:
    return (os.environ.get("OUTREACH_FROM_LOCAL_PART") or "partnerships").strip()


def outreach_sending_domain() -> str:
    return (os.environ.get("OUTREACH_SENDING_DOMAIN") or "partners.siutindei.com").strip()


def outreach_from() -> str:
    return f"{outreach_local_part()}@{outreach_sending_domain()}"


def outreach_reply() -> str:
    return f"partnerships@{mail_domain()}"


def resolve_mailbox(value: Any, *, partner: bool = False) -> str:
    """The same rule as ``board_mail.resolve_mailbox``, without importing it."""
    text = normalize_email(str(value or ""))
    if not text:
        raise ValueError("fromMailbox is required (e.g. hello@" + mail_domain() + ").")
    if "@" not in text:
        text = f"{text}@{mail_domain()}"
    if text == PARTNER_KEY_FROM and not partner:
        raise ValueError("Only partner-key mail may use this mailbox.")
    if text != PARTNER_KEY_FROM and (not text.endswith("@" + mail_domain()) or text.startswith("unknown@")):
        raise ValueError(f"Mail can only be sent from a {mail_domain()} mailbox.")
    if not EMAIL_RE.fullmatch(text):
        raise ValueError(f"'{value}' is not a valid mailbox.")
    return text
