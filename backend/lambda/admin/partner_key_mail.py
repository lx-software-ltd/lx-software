"""Partner-key use mail.

One sender for every product. Board replies stay on the company domain.
"""

from __future__ import annotations

from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from typing import Any

import board_mail
import board_pii

PARTNER_KEY_FROM = "security@lx-software.com"
_FROM_NAME = "LX Software Security"


def send(table: Any, plan: dict[str, Any], *, sent_by: str, index: bool = False) -> dict[str, Any]:
    """Send one partner-key notice through SES. The message is not indexed."""
    del table, index
    if sent_by != "partner-key":
        raise board_mail.MailError(f"Mail can only be sent from a {board_mail.mail_domain()} mailbox.")
    if not board_mail.sending_enabled():
        raise board_mail.MailError(
            "Email sending is switched off for this deployment (SiutindeiBoardMailSendingEnabled). "
            "The founder can send it manually from their mail client."
        )
    to = [board_pii.normalize_email(a) for a in (plan.get("to") or []) if a]
    if not to:
        raise board_mail.MailError("At least one recipient is required.")
    text = str(plan.get("text") or "").strip()
    if not text:
        raise board_mail.MailError("The message body is empty.")
    subject = " ".join(str(plan.get("subject") or "").split())[:200] or "(no subject)"
    msg = EmailMessage()
    msg["From"] = formataddr((_FROM_NAME, PARTNER_KEY_FROM))
    msg["To"] = ", ".join(to)
    msg["Subject"] = subject
    msg["Message-ID"] = make_msgid(domain="lx-software.com")
    msg.set_content(text)
    try:
        response = board_mail._ses_client().send_email(  # noqa: SLF001
            FromEmailAddress=PARTNER_KEY_FROM,
            Destination={"ToAddresses": to, "CcAddresses": []},
            Content={"Raw": {"Data": msg.as_bytes()}},
        )
    except Exception as exc:
        code, detail, _resource = board_mail.describe_ses_error(exc)
        raise board_mail.MailError(f"SES refused to send ({code}): {detail}") from exc
    return {
        "ok": True,
        "from": PARTNER_KEY_FROM,
        "sesMessageId": str((response or {}).get("MessageId") or ""),
    }
