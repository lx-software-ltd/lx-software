"""Mail kit rendering: escaping, subjects, and text that matches the HTML."""

from __future__ import annotations

import unittest
from datetime import datetime, timezone

from mail_kit.brands import BRANDS, SEVERITY_COLOUR
from mail_kit.build import build_mail
from mail_kit.model import (
    Action,
    Code,
    Delivery,
    Facts,
    Greeting,
    Headline,
    MailKitError,
    Message,
    Paragraph,
    Quote,
    Section,
    Severity,
    SignOff,
    Template,
)
from mail_kit.subjects import customer_subject, internal_subject

PAYLOAD = "<script>alert(1)</script>"
ATTR = '"><img src=x onerror=1>'
ESCAPED = "&lt;script&gt;alert(1)&lt;/script&gt;"
ESCAPED_ATTR = "&quot;&gt;&lt;img src=x onerror=1&gt;"
SENT = datetime(2026, 12, 11, 0, 43, tzinfo=timezone.utc)


def _delivery(**overrides: object) -> Delivery:
    base: dict[str, object] = {
        "from_address": "hello@example.com",
        "from_name": "Siu Tin Dei",
        "to": ("patron@example.com",),
        "reply_to": "hello@example.com",
        "environment": "production",
        "message_id": "<sample@example.com>",
    }
    base.update(overrides)
    return Delivery(**base)  # type: ignore[arg-type]


class TestSubjects(unittest.TestCase):
    def test_internal_shape(self) -> None:
        self.assertEqual(
            internal_subject("Finding Alpha", "Jobs", "prices failed"),
            "[Finding Alpha] Jobs: prices failed",
        )
        self.assertEqual(
            internal_subject("Siu Tin Dei", "Board", "daily review 11 Dec 2026", "T-1"),
            "[Siu Tin Dei] Board: daily review 11 Dec 2026 (T-1)",
        )

    def test_internal_rejects_a_short_product_name(self) -> None:
        with self.assertRaises(MailKitError):
            internal_subject("FA", "Jobs", "prices failed")

    def test_internal_subject_stays_on_one_line(self) -> None:
        subject = internal_subject("LX Software", "CI", "lint failed\r\nBcc: victim@example.com")
        self.assertNotIn("\n", subject)
        self.assertNotIn("\r", subject)
        self.assertNotIn("\u2028", internal_subject("LX Software", "CI", "lint failed\u2028again"))
        self.assertIn("Bcc: victim@example.com", subject)

    def test_internal_subject_rejects_square_brackets(self) -> None:
        with self.assertRaises(MailKitError):
            internal_subject("LX Software", "CI", "lint [failed]")

    def test_customer_shape(self) -> None:
        self.assertEqual(
            customer_subject("Your access request was approved", "T-1042"),
            "Your access request was approved (T-1042)",
        )

    def test_customer_subject_rejects_brackets_and_a_bang(self) -> None:
        with self.assertRaises(MailKitError):
            customer_subject("Approved!")
        with self.assertRaises(MailKitError):
            customer_subject("[Siu Tin Dei] approved")

    def test_subject_clips_at_120_characters(self) -> None:
        subject = customer_subject("a" * 200)
        self.assertEqual(len(subject), 120)
        self.assertTrue(subject.endswith("…"))


class TestEscaping(unittest.TestCase):
    def test_every_notice_field_is_escaped_once(self) -> None:
        built = build_mail(
            Message(
                catalogue_id="lx.mail.self-test",
                template=Template.NOTICE,
                brand="lx-software",
                severity=Severity.FAILURE,
                area="Mail",
                subject=internal_subject("LX Software", "Mail", "self-test"),
                job_id=PAYLOAD,
                sent_at=SENT,
                blocks=(
                    Headline(PAYLOAD),
                    Paragraph(PAYLOAD),
                    Facts(rows=(("Label " + PAYLOAD, ATTR),)),
                    Quote(ATTR),
                    Action("Open " + PAYLOAD, "https://example.com/review"),
                ),
            ),
            _delivery(reply_to=None),
        )
        self.assertIn(PAYLOAD, built.text)
        self.assertIn(ATTR, built.text)
        self.assertIsNotNone(built.html)
        html = built.html or ""
        self.assertNotIn("<script>", html)
        self.assertNotIn("<img", html)
        self.assertIn(ESCAPED, html)
        self.assertIn(ESCAPED_ATTR, html)
        self.assertIn("https://example.com/review", html)
        self.assertIn("Failed", html)
        self.assertIn("Failed", built.text)

    def test_digest_section_and_account_code_are_escaped(self) -> None:
        digest = build_mail(
            Message(
                catalogue_id="lx.board.daily-review",
                template=Template.DIGEST,
                brand="siutindei",
                subject=internal_subject("Siu Tin Dei", "Board", "daily review"),
                job_id="job-1",
                sent_at=SENT,
                blocks=(Headline("Review"), Section(PAYLOAD, (ATTR,))),
            ),
            _delivery(reply_to=None),
        )
        account = build_mail(
            Message(
                catalogue_id="std.auth.sign-in",
                template=Template.ACCOUNT,
                brand="siutindei",
                subject=customer_subject("Your Siu Tin Dei sign-in link"),
                why="because you asked to sign in",
                sent_at=SENT,
                blocks=(Headline("Sign in"), Code(PAYLOAD), Action("Sign in", "https://example.com/in")),
            ),
            _delivery(),
        )
        self.assertIn(ESCAPED, digest.html or "")
        self.assertIn(ESCAPED_ATTR, digest.html or "")
        self.assertNotIn("<script>", account.html or "")
        self.assertIn(ESCAPED, account.html or "")
        self.assertIn(PAYLOAD, account.text)

    def test_greeting_signoff_and_why_are_escaped(self) -> None:
        built = build_mail(
            Message(
                catalogue_id="lx.billing.invoice",
                template=Template.TRANSACTIONAL,
                brand="siutindei",
                subject=customer_subject("Invoice INV-1"),
                why="because " + PAYLOAD,
                sent_at=SENT,
                blocks=(
                    Headline("Invoice"),
                    Greeting("Hi " + PAYLOAD),
                    Paragraph("The total is ready."),
                    SignOff(ATTR),
                ),
            ),
            _delivery(),
        )
        html = built.html or ""
        self.assertNotIn("<script>", html)
        self.assertNotIn("<img", html)
        self.assertIn(ESCAPED, html)
        self.assertIn(ESCAPED_ATTR, html)
        self.assertIn(PAYLOAD, built.text)

    def test_action_url_must_be_https(self) -> None:
        message = Message(
            catalogue_id="std.auth.sign-in",
            template=Template.ACCOUNT,
            brand="siutindei",
            subject=customer_subject("Your Siu Tin Dei sign-in link"),
            why="because you asked to sign in",
            sent_at=SENT,
            blocks=(Headline("Sign in"), Action("Sign in", "http://example.com/in")),
        )
        with self.assertRaises(MailKitError):
            build_mail(message, _delivery())

    def test_a_template_rejects_a_block_it_does_not_use(self) -> None:
        message = Message(
            catalogue_id="lx.mail.self-test",
            template=Template.NOTICE,
            brand="lx-software",
            severity=Severity.INFO,
            area="Mail",
            subject=internal_subject("LX Software", "Mail", "self-test"),
            sent_at=SENT,
            blocks=(Headline("Self-test"), Code("123456")),
        )
        with self.assertRaises(MailKitError):
            build_mail(message, _delivery(reply_to=None))

    def test_chinese_confirmation(self) -> None:
        built = build_mail(
            Message(
                catalogue_id="lx.newsletter.confirm",
                template=Template.ACCOUNT,
                brand="siutindei",
                locale="zh-HK",
                subject=customer_subject("確認訂閱小天地清單"),
                why="因為你要求訂閱清單",
                sent_at=SENT,
                blocks=(
                    Headline("確認訂閱"),
                    Paragraph("請按下面的按鈕。"),
                    Action("確認訂閱", "https://example.com/confirm"),
                ),
            ),
            _delivery(from_name="小天地"),
        )
        self.assertEqual(built.subject, "確認訂閱小天地清單")
        self.assertIn("小天地", built.text)
        self.assertIn("小天地", built.html or "")
        self.assertIn("確認訂閱", built.text)
        self.assertIn("寄出這封信", built.html or "")
        self.assertNotIn("Siu Tin Dei", built.html or "")
        self.assertNotIn("sent this", built.html or "")

    def test_the_english_reason_has_a_fixed_shape(self) -> None:
        message = Message(
            catalogue_id="lx.billing.invoice",
            template=Template.TRANSACTIONAL,
            brand="siutindei",
            subject=customer_subject("Invoice INV-1"),
            why="you asked",
            sent_at=SENT,
            blocks=(Headline("Invoice"), Paragraph("The total is ready.")),
        )
        with self.assertRaises(MailKitError):
            build_mail(message, _delivery())

    def test_a_traditional_reason_rejects_simplified_characters(self) -> None:
        message = Message(
            catalogue_id="es.contact.received",
            template=Template.TRANSACTIONAL,
            brand="evolvesprouts",
            locale="zh-HK",
            subject=customer_subject("我們已收到您的留言"),
            why="因为你写信给我们",
            sent_at=SENT,
            blocks=(Headline("我們已收到您的留言"), Paragraph("我們會回覆。")),
        )
        with self.assertRaises(MailKitError):
            build_mail(message, _delivery())

    def test_an_unsubscribe_link_is_a_real_link(self) -> None:
        built = build_mail(
            Message(
                catalogue_id="lx.newsletter.issue",
                template=Template.NEWSLETTER,
                brand="siutindei",
                subject=customer_subject("Parents update"),
                why="because you confirmed this list",
                sent_at=SENT,
                blocks=(Paragraph("This week."),),
            ),
            _delivery(from_address="news@siutindei.com", unsubscribe_url="https://example.com/unsub/token"),
        )
        html = built.html or ""
        self.assertIn('<a href="https://example.com/unsub/token">https://example.com/unsub/token</a>', html)
        self.assertIn(f"background:{BRANDS['siutindei'].header};color:{BRANDS['siutindei'].header_text}", html)


class TestContrast(unittest.TestCase):
    def test_brand_and_severity_colours_pass(self) -> None:
        for brand in BRANDS.values():
            self.assertGreaterEqual(_contrast(brand.header, brand.header_text), 4.5)
        for colour in SEVERITY_COLOUR.values():
            self.assertGreaterEqual(_contrast(colour, "#ffffff"), 4.5)
        self.assertGreaterEqual(_contrast("#1c1c1c", "#f3f3f3"), 4.5)
        self.assertGreaterEqual(_contrast("#1c1c1c", "#d0d0d0"), 4.5)
        self.assertGreaterEqual(_contrast("#ffffff", "#222222"), 4.5)
        self.assertGreaterEqual(_contrast("#ffffff", "#4a4a4a"), 4.5)


def _channel(value: float) -> float:
    value = value / 255
    if value <= 0.04045:
        return value / 12.92
    return ((value + 0.055) / 1.055) ** 2.4


def _contrast(left: str, right: str) -> float:
    def luminance(colour: str) -> float:
        red = int(colour[1:3], 16)
        green = int(colour[3:5], 16)
        blue = int(colour[5:7], 16)
        return 0.2126 * _channel(red) + 0.7152 * _channel(green) + 0.0722 * _channel(blue)

    lighter = max(luminance(left), luminance(right))
    darker = min(luminance(left), luminance(right))
    return (lighter + 0.05) / (darker + 0.05)
