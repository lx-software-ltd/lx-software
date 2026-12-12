"""Invoice and reminder mail through the kit."""

from __future__ import annotations

from typing import Any

from mail_kit.model import Attachment, Delivery, Facts, Greeting, Headline, Message, Paragraph, Template
from mail_outbound import deliver, environment_name


def invoice_message(
    *,
    number: str,
    amount: str,
    reference: str,
    due_on: str,
    to: str,
    reminder: bool = False,
    pdf: Attachment | None = None,
) -> tuple[Message, Delivery]:
    from mail_addresses import billing_address

    address = billing_address()
    if reminder:
        subject = f"Reminder: invoice {number} is due (FPS {reference})"
        lead = f"This is a reminder that invoice {number} for HK${amount} was due {due_on}."
        catalogue = "lx.billing.reminder"
    else:
        subject = f"Invoice {number} — HK${amount} (FPS {reference})"
        lead = f"Please pay HK${amount} by FPS quoting {reference}. Due {due_on}."
        catalogue = "lx.billing.invoice"
    message = Message(
        catalogue_id=catalogue,
        template=Template.TRANSACTIONAL,
        brand="siutindei",
        subject=subject,
        why="because this invoice is due" if reminder else "because an invoice was issued",
        blocks=(
            Headline(subject),
            Greeting("Hello,"),
            Paragraph(lead),
            Facts(rows=(("Invoice", number), ("Amount", f"HK${amount}"), ("FPS reference", reference))),
        ),
    )
    delivery = Delivery(
        from_address=address,
        from_name="Siu Tin Dei Billing",
        to=(to,),
        reply_to=address,
        environment=environment_name(),
        attachments=(pdf,) if pdf is not None else (),
    )
    return message, delivery


def send_invoice(ctx: Any, inv: dict[str, Any], *, reminder: bool) -> dict[str, Any]:
    import board_mail
    import board_receivables

    email = board_receivables.payer_email(inv)
    pdf_bytes = board_receivables._load_invoice_pdf(inv)  # noqa: SLF001
    attachment = None
    if pdf_bytes:
        attachment = Attachment(f"{inv.get('number') or 'invoice'}.pdf", pdf_bytes, "application/pdf")
    message, delivery = invoice_message(
        number=str(inv.get("number") or ""),
        amount=str(inv.get("amount_hkd") or ""),
        reference=str(inv.get("fps_reference") or ""),
        due_on=str(inv.get("due_on") or ""),
        to=email,
        reminder=reminder,
        pdf=attachment,
    )
    kit = deliver(
        message,
        delivery,
        client=board_mail._ses_client(),  # noqa: SLF001
        index_table=ctx.table,
        sent_by=getattr(ctx, "persona_id", "cfo"),
    )
    if not kit.ok:
        raise board_mail.MailError(f"SES refused to send ({kit.error or kit.skipped or 'send_failed'}).")
    result = {
        "ok": True,
        "sesMessageId": kit.ses_message_id,
        "from": delivery.from_address,
        "to": [email],
        "cc": [],
        "subject": message.subject,
    }
    if inv.get("pdf_key") and not pdf_bytes:
        result = {
            **result,
            "attachmentMissing": True,
            "warning": "The invoice PDF could not be loaded, so the email went without an attachment.",
        }
    return result
