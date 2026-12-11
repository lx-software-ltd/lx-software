"""One notice from hello@ to the signed-in owner.

Not indexed, so a test never appears in the company mail list. A SES
refusal is returned to the owner. The kit log still omits the address.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from mail_kit.model import Delivery, Headline, Message, Paragraph, Severity, Template
from mail_kit.subjects import internal_subject
from mail_outbound import deliver, environment_name

SUBJECT = internal_subject("Siu Tin Dei", "Mail", "self-test")


def send(table: Any, to_address: str, *, sent_by: str) -> dict[str, Any]:
    import board_mail
    import board_pii

    del table
    if not board_mail.sending_enabled():
        raise board_mail.MailError(
            "Email sending is switched off for this deployment (SiutindeiBoardMailSendingEnabled). "
            "The founder can send it manually from their mail client."
        )
    to = board_pii.normalize_email(to_address)
    if not to or not board_pii.EMAIL_RE.fullmatch(to):
        raise board_mail.MailError("Your sign-in has no usable email address to send the test to.")
    domain = board_mail.mail_domain()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    message = Message(
        catalogue_id="lx.mail.self-test",
        template=Template.NOTICE,
        brand="siutindei",
        blocks=(
            Headline("This is a test message from the Siu Tin Dei Executive Board mail sender."),
            Paragraph(
                f"Sent {now} from hello@{domain} through Amazon SES. "
                "If you can read this, DKIM, SPF and the sending policy are working."
            ),
        ),
        subject=SUBJECT,
        severity=Severity.INFO,
        area="Mail",
        job_id=sent_by[:80],
    )
    delivery = Delivery(
        from_address=f"hello@{domain}",
        from_name="Siu Tin Dei",
        to=(to,),
        environment=environment_name(),
    )
    result = deliver(message, delivery, client=board_mail._ses_client())  # noqa: SLF001 - tests stub this client
    if not result.ok:
        raise board_mail.MailError(result.detail or "The test message was not sent.")
    return {
        "ok": True,
        "sesMessageId": result.ses_message_id,
        "threadId": None,
        "messageId": None,
        "from": delivery.from_address,
        "to": [to],
        "cc": [],
        "subject": SUBJECT,
    }
