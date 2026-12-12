"""Customer mail previews. Each entry calls the builder production uses.

The input is fictional. Nothing here writes a table, calls SES, or
issues a code.
"""

from __future__ import annotations

from mail_kit.model import Attachment, Delivery, Message
from mail_kit.preview import Preview

PATRON = "patron@example.com"
_CONFIRM = "https://example.com/newsletter/confirm"
_UNSUB = "https://example.com/unsub/preview"
_LONG_NAME = "Example Harbour Tutors of the Northwind Children's Saturday Clay Studio"
_CJK = "小天地星期六陶藝班仍有名額，歡迎新同學加入。"
_ISSUE = (
    "## This week\n\n"
    "Three Saturday classes have space.\n\n"
    "- Example Harbour, ages 4 to 6\n"
    "- Example Peak, ages 7 to 9\n"
)


def previews() -> list[Preview]:
    """One file per variant. The catalogue ids are the customer list."""
    return [
        *_confirm(),
        *_issues(),
        *_billing(reminder=False),
        *_billing(reminder=True),
        *_parent(),
        *_handoff(),
        *_outreach(),
        *_reply(),
    ]


def _confirm() -> list[Preview]:
    from newsletter_mail import confirm_message

    rows: list[Preview] = []
    for variant, lang in (("en", "en"), ("zh-HK", "zh-HK")):
        message, delivery = confirm_message(_CONFIRM, lang, to=PATRON)
        rows.append(Preview(variant, message, delivery))
    long_url = "https://example.com/newsletter/confirm/" + ("example-harbour-saturday-clay-" * 4)
    message, delivery = confirm_message(long_url, "zh-HK", to=PATRON)
    rows.append(Preview("long", message, delivery))
    return rows


def _issues() -> list[Preview]:
    from newsletter_mail import issue_message

    short, short_delivery = issue_message(
        subject="Saturday classes",
        body=_ISSUE,
        list_name="parents",
        unsubscribe_url=_UNSUB,
        to=PATRON,
    )
    long_body = (
        "## Saturday classes at Example Harbour with a title long enough to wrap\n\n"
        "小天地本週六仍有名額。Example Harbour Tutors has space for a new Saturday class.\n"
    )
    long, delivery = issue_message(
        subject=_long_subject(),
        body=long_body,
        list_name="parents",
        unsubscribe_url=_UNSUB,
        to=PATRON,
    )
    return [Preview("en", short, short_delivery), Preview("long", long, delivery)]


def _billing(*, reminder: bool) -> list[Preview]:
    short = _invoice(reminder=reminder, number="INV-1042", reference="884422", payer="Example Patron")
    long = _invoice(
        reminder=reminder,
        number="INV-1042-Example-Harbour-Saturday-Clay-Studio",
        reference="小天地884422",
        payer=_LONG_NAME + " " + _CJK,
    )
    return [Preview("en", *short), Preview("long", *long)]


def _invoice(*, reminder: bool, number: str, reference: str, payer: str) -> tuple[Message, Delivery]:
    from billing_mail import invoice_message
    from board_invoice_pdf import render_invoice

    rendered = render_invoice(
        number=number,
        amount_hkd=480,
        fps_reference=reference,
        issued_on="2026-12-01",
        due_on="2026-12-15",
        payer_contact=payer,
    )
    return invoice_message(
        number=number,
        amount="480",
        reference=reference,
        due_on="2026-12-15",
        to=PATRON,
        reminder=reminder,
        pdf=Attachment(f"{number}.pdf", rendered.data, "application/pdf"),
    )


def _parent() -> list[Preview]:
    from leads_mail import parent_message

    short, short_delivery = parent_message(PATRON, "Northwind Tutors")
    long, long_delivery = parent_message(PATRON, _LONG_NAME + " " + _CJK)
    return [Preview("en", short, short_delivery), Preview("long", long, long_delivery)]


def _handoff() -> list[Preview]:
    from leads_mail import provider_message

    short, short_delivery = provider_message(
        PATRON,
        "A parent asked to be introduced to Northwind Tutors. Please reply within one working day.",
    )
    long, long_delivery = provider_message(
        PATRON,
        _LONG_NAME + " asked for a Saturday clay class. " + _CJK + " Please reply within one working day.",
    )
    return [Preview("en", short, short_delivery), Preview("long", long, long_delivery)]


def _outreach() -> list[Preview]:
    from outreach_mail import sequence_message

    short, short_delivery = sequence_message(
        subject="A free listing for Northwind Tutors",
        body=(
            "Hello,\n\n"
            "Siu Tin Dei is a free directory of children's classes in Hong Kong. "
            "I can add Northwind Tutors with the details already on your site.\n\n"
            "小天地是香港兒童活動的免費目錄。我可以用貴機構網站上已有的資料，免費加上 Northwind Tutors。"
        ),
        to=PATRON,
        unsubscribe_url=_UNSUB,
    )
    long, long_delivery = sequence_message(
        subject=_long_subject(),
        body=(
            "Hello,\n\n"
            f"{_LONG_NAME} looks after children in Hong Kong and is not listed yet. "
            "I can add the Saturday clay studio with the details already on the site.\n\n"
            f"{_CJK}"
        ),
        to=PATRON,
        unsubscribe_url=_UNSUB,
    )
    return [Preview("en", short, short_delivery), Preview("long", long, long_delivery)]


def _reply() -> list[Preview]:
    from board_letter import letter_for

    short, short_delivery = letter_for(
        _reply_plan("Re: Saturday session", "Thanks for the note. The Saturday session is confirmed.\n"), sent_by="coo"
    )
    long, long_delivery = letter_for(
        _reply_plan(
            _long_subject(),
            f"Thanks for the note about {_LONG_NAME}.\n{_CJK}\nThe Saturday session is confirmed.\n",
            attachment=b"Saturday clay notes for Example Harbour.\n",
        ),
        sent_by="coo",
    )
    return [Preview("en", short, short_delivery), Preview("long", long, long_delivery)]


def _reply_plan(subject: str, text: str, attachment: bytes | None = None) -> dict[str, object]:
    plan: dict[str, object] = {
        "fromMailbox": "board@siutindei.com",
        "to": [PATRON],
        "subject": subject,
        "text": "Hello,\n" + text,
        "inReplyTo": "<preview-thread@example.com>",
        "references": ["<preview-thread@example.com>"],
    }
    if attachment is not None:
        plan["attachments"] = [{"filename": "saturday-notes.txt", "content": attachment, "contentType": "text/plain"}]
    return plan


def _long_subject() -> str:
    text = "Saturday classes near you have space this month"
    while len(text) < 118:
        text += " and more classes"
    return text[:118]
