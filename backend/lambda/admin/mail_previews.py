"""Customer mail previews. Each entry calls the builder production uses.

The input is fictional. Nothing here writes a table, calls SES, or
issues a code.
"""

from __future__ import annotations

from mail_kit.model import Attachment
from mail_kit.preview import Preview

PATRON = "patron@example.com"
_CONFIRM = "https://example.com/newsletter/confirm"
_UNSUB = "https://example.com/unsub/preview"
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
        _billing(reminder=False),
        _billing(reminder=True),
        _parent(),
        _handoff(),
        _outreach(),
        _reply(),
    ]


def _confirm() -> list[Preview]:
    from newsletter_mail import confirm_message

    rows: list[Preview] = []
    for variant, lang in (("en", "en"), ("zh-HK", "zh-HK")):
        message, delivery = confirm_message(_CONFIRM, lang, to=PATRON)
        rows.append(Preview(variant, message, delivery))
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


def _billing(*, reminder: bool) -> Preview:
    from billing_mail import invoice_message
    from board_invoice_pdf import render_invoice

    number = "INV-1042"
    rendered = render_invoice(
        number=number,
        amount_hkd=480,
        fps_reference="884422",
        issued_on="2026-12-01",
        due_on="2026-12-15",
        payer_contact="Example Patron",
    )
    message, delivery = invoice_message(
        number=number,
        amount="480",
        reference="884422",
        due_on="2026-12-15",
        to=PATRON,
        reminder=reminder,
        pdf=Attachment(f"{number}.pdf", rendered.data, "application/pdf"),
    )
    return Preview("en", message, delivery)


def _parent() -> Preview:
    from leads_mail import parent_message

    message, delivery = parent_message(PATRON, "Northwind Tutors")
    return Preview("en", message, delivery)


def _handoff() -> Preview:
    from leads_mail import provider_message

    message, delivery = provider_message(
        PATRON,
        "A parent asked to be introduced to Northwind Tutors. Please reply within one working day.",
    )
    return Preview("en", message, delivery)


def _outreach() -> Preview:
    from outreach_mail import sequence_message

    message, delivery = sequence_message(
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
    return Preview("en", message, delivery)


def _reply() -> Preview:
    from board_letter import letter_for

    message, delivery = letter_for(
        {
            "fromMailbox": "board@siutindei.com",
            "to": [PATRON],
            "subject": "Re: Saturday session",
            "text": "Hello,\nThanks for the note. The Saturday session is confirmed.\n",
            "inReplyTo": "<preview-thread@example.com>",
            "references": ["<preview-thread@example.com>"],
        },
        sent_by="coo",
    )
    return Preview("en", message, delivery)


def _long_subject() -> str:
    text = "Saturday classes near you have space this month"
    while len(text) < 118:
        text += " and more classes"
    return text[:118]
