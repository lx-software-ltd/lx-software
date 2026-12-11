"""MIME headers the kit sets for each template."""

from __future__ import annotations

import unittest
from dataclasses import replace
from datetime import datetime, timezone
from email import message_from_bytes

from mail_kit.build import build_mail, mime_bytes
from mail_kit.model import (
    Action,
    Delivery,
    Headline,
    MailKitError,
    Message,
    Paragraph,
    Template,
)
from mail_kit.subjects import customer_subject, internal_subject

SENT = datetime(2026, 12, 11, 0, 43, tzinfo=timezone.utc)


def _message(template: Template, **overrides: object) -> Message:
    internal = template in {Template.NOTICE, Template.DIGEST}
    blocks: tuple[object, ...]
    if template is Template.LETTER:
        blocks = (Paragraph("The body of the letter."),)
    elif template is Template.NEWSLETTER:
        blocks = (Paragraph("This week's list."), Action("Read", "https://example.com/issue"))
    else:
        blocks = (Headline("What happened"), Action("Open", "https://example.com/open"))
    base: dict[str, object] = {
        "catalogue_id": "lx.mail.self-test",
        "template": template,
        "brand": "siutindei",
        "blocks": blocks,
        "sent_at": SENT,
        "subject": internal_subject("Siu Tin Dei", "Mail", "self-test")
        if internal
        else customer_subject("Your update"),
        "why": "" if internal else "because you asked",
        "area": "Mail" if template is Template.NOTICE else "",
        "severity": None,
    }
    if template is Template.NOTICE:
        from mail_kit.model import Severity

        base["severity"] = Severity.INFO
    base.update(overrides)
    return Message(**base)  # type: ignore[arg-type]


def _delivery(**overrides: object) -> Delivery:
    base: dict[str, object] = {
        "from_address": "hello@siutindei.com",
        "from_name": "Siu Tin Dei",
        "to": ("patron@example.com",),
        "environment": "production",
        "message_id": "<kit-test@example.com>",
    }
    base.update(overrides)
    return Delivery(**base)  # type: ignore[arg-type]


def _parsed(template: Template, **delivery: object) -> object:
    built = build_mail(_message(template), _delivery(**delivery))
    return message_from_bytes(mime_bytes(built))


class TestHeaders(unittest.TestCase):
    def test_notice_and_digest_are_automatic_and_have_no_reply_to(self) -> None:
        for template in (Template.NOTICE, Template.DIGEST):
            parsed = _parsed(template)
            self.assertEqual(parsed["Auto-Submitted"], "auto-generated")  # type: ignore[index]
            self.assertIsNone(parsed["Reply-To"])  # type: ignore[index]
            self.assertIsNone(parsed["List-Unsubscribe"])  # type: ignore[index]
            self.assertIn("Siu Tin Dei <hello@siutindei.com>", parsed["From"])  # type: ignore[index]

    def test_account_and_transactional_reply_to_a_person(self) -> None:
        for template in (Template.ACCOUNT, Template.TRANSACTIONAL):
            parsed = _parsed(template, reply_to="hello@siutindei.com")
            self.assertEqual(parsed["Reply-To"], "hello@siutindei.com")  # type: ignore[index]
            self.assertEqual(parsed["Auto-Submitted"], "auto-generated")  # type: ignore[index]
            self.assertIsNone(parsed["List-Unsubscribe"])  # type: ignore[index]

    def test_mail_from_the_security_mailbox_has_no_reply_to(self) -> None:
        parsed = _parsed(Template.LETTER, from_address="security@lx-software.com", from_name="LX Software Security")
        self.assertIsNone(parsed["Reply-To"])  # type: ignore[index]

    def test_mail_from_the_board_mailbox_has_no_reply_to(self) -> None:
        parsed = _parsed(Template.LETTER, from_address="board@siutindei.com", from_name="Siu Tin Dei Board")
        self.assertIsNone(parsed["Reply-To"])  # type: ignore[index]
        self.assertIsNone(parsed["Auto-Submitted"])  # type: ignore[index]

    def test_a_letter_is_not_automatic_and_replies_to_the_sender(self) -> None:
        parsed = _parsed(Template.LETTER)
        self.assertIsNone(parsed["Auto-Submitted"])  # type: ignore[index]
        self.assertEqual(parsed["Reply-To"], "hello@siutindei.com")  # type: ignore[index]
        self.assertIsNone(parsed["List-Unsubscribe"])  # type: ignore[index]

    def test_outreach_is_an_automatic_letter_with_one_click_unsubscribe(self) -> None:
        parsed = _parsed(
            Template.LETTER,
            automatic=True,
            unsubscribe_url="https://example.com/unsub",
            reply_to="hello@siutindei.com",
        )
        self.assertEqual(parsed["Auto-Submitted"], "auto-generated")  # type: ignore[index]
        self.assertEqual(parsed["List-Unsubscribe"], "<https://example.com/unsub>")  # type: ignore[index]
        self.assertEqual(parsed["List-Unsubscribe-Post"], "List-Unsubscribe=One-Click")  # type: ignore[index]

    def test_newsletter_carries_the_list_headers(self) -> None:
        parsed = _parsed(
            Template.NEWSLETTER,
            reply_to="hello@siutindei.com",
            unsubscribe_url="https://example.com/unsub",
        )
        self.assertEqual(parsed["Auto-Submitted"], "auto-generated")  # type: ignore[index]
        self.assertEqual(parsed["Reply-To"], "hello@siutindei.com")  # type: ignore[index]
        self.assertIn("https://example.com/unsub", parsed["List-Unsubscribe"])  # type: ignore[index]
        self.assertEqual(parsed["List-Unsubscribe-Post"], "List-Unsubscribe=One-Click")  # type: ignore[index]

    def test_catalogue_header(self) -> None:
        parsed = _parsed(Template.NOTICE)
        self.assertEqual(
            parsed["X-LX-Mail"],  # type: ignore[index]
            "lx.mail.self-test; env=production; id=<kit-test@example.com>",
        )

    def test_a_reply_keeps_threading_and_the_board_seat(self) -> None:
        parsed = _parsed(
            Template.LETTER,
            in_reply_to="<earlier@example.com>",
            references=("<earlier@example.com>",),
            board_seat="coo",
        )
        self.assertEqual(parsed["In-Reply-To"], "<earlier@example.com>")  # type: ignore[index]
        self.assertIn("<earlier@example.com>", parsed["References"])  # type: ignore[index]
        self.assertEqual(parsed["X-Siutindei-Board"], "coo")  # type: ignore[index]
        with self.assertRaises(MailKitError):
            build_mail(_message(Template.LETTER, brand="findingalpha"), _delivery(board_seat="coo"))

    def test_a_unicode_line_break_cannot_add_a_header(self) -> None:
        base = _message(Template.LETTER)
        message = replace(base, subject=base.subject + "\u2028Bcc: victim@example.com")
        built = build_mail(message, _delivery())
        parsed = message_from_bytes(mime_bytes(built))
        self.assertNotIn("\u2028", built.subject)
        self.assertIsNone(parsed["Bcc"])  # type: ignore[index]

    def test_a_display_name_cannot_add_a_header(self) -> None:
        parsed = _parsed(Template.LETTER, from_name="Siu Tin Dei\r\nBcc: victim@example.com")
        self.assertNotIn("\n", parsed["From"])  # type: ignore[index]
        self.assertIsNone(parsed["Bcc"])  # type: ignore[index]

    def test_notice_refuses_a_reply_to_and_an_unsubscribe_link(self) -> None:
        with self.assertRaises(MailKitError):
            build_mail(_message(Template.NOTICE), _delivery(reply_to="hello@siutindei.com"))
        with self.assertRaises(MailKitError):
            build_mail(
                _message(Template.NOTICE),
                _delivery(unsubscribe_url="https://example.com/unsub"),
            )

    def test_letter_can_omit_the_html_part(self) -> None:
        built = build_mail(_message(Template.LETTER), _delivery(html=False))
        self.assertIsNone(built.html)
        self.assertIn("The body of the letter.", built.text)
        parsed = message_from_bytes(mime_bytes(built))
        self.assertEqual(parsed.get_content_type(), "text/plain")

    def test_customer_mail_refuses_to_drop_the_html_part(self) -> None:
        with self.assertRaises(MailKitError):
            build_mail(_message(Template.ACCOUNT), _delivery(reply_to="hello@siutindei.com", html=False))
