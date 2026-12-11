"""lx-software customer mail: catalogue subjects, headers, and staging."""

from __future__ import annotations

import os
import unittest
from email import message_from_bytes
from unittest.mock import patch

from mail_kit.model import Attachment, Paragraph, Section, Template
from mail_kit.send import submit
from mail_outbound import deliver
from test_mail_kit_send import FakeSes, _delivery, _invoice


class TestSubmitStaging(unittest.TestCase):
    def test_submit_redirects_customer_mail_in_staging(self) -> None:
        client = FakeSes()
        result = submit(
            _invoice(),
            _delivery(environment="staging"),
            client=client,
            production=False,
            staging_to="qa@example.com",
        )
        self.assertTrue(result.ok)
        dest = client.calls[0]["Destination"]
        assert isinstance(dest, dict)
        self.assertEqual(dest["ToAddresses"], ["qa@example.com"])
        self.assertNotIn("CcAddresses", dest)

    def test_deliver_reads_the_staging_address_from_the_environment(self) -> None:
        client = FakeSes()
        with patch.dict(os.environ, {"MAIL_ENVIRONMENT": "staging", "MAIL_STAGING_TO": "qa@example.com"}):
            from mail_outbound import reset_ses_client_for_tests

            reset_ses_client_for_tests()
            result = deliver(_invoice(), _delivery(environment="staging"), client=client)
        self.assertTrue(result.ok)
        dest = client.calls[0]["Destination"]
        assert isinstance(dest, dict)
        self.assertEqual(dest["ToAddresses"], ["qa@example.com"])


class TestNewsletter(unittest.TestCase):
    def test_english_and_chinese_confirm_subjects(self) -> None:
        import newsletter_mail

        en, en_delivery = newsletter_mail.confirm_message(
            "https://api.example.com/c/token", "en", to="parent@example.com"
        )
        zh, _ = newsletter_mail.confirm_message("https://api.example.com/c/token", "zh-HK", to="parent@example.com")
        self.assertEqual(en.subject, "Confirm your Siu Tin Dei list")
        self.assertEqual(zh.subject, "確認訂閱小天地清單")
        self.assertEqual(en_delivery.to, ("parent@example.com",))
        self.assertIn(
            "Purpose: email you about activities near you",
            " ".join(block.text for block in en.blocks if hasattr(block, "text")),
        )
        self.assertEqual(en.template, Template.ACCOUNT)
        self.assertEqual(en.catalogue_id, "lx.newsletter.confirm")

    def test_issue_subject_drops_the_dash(self) -> None:
        import newsletter_mail

        message, delivery = newsletter_mail.issue_message(
            subject="",
            body="Three classes this month.",
            list_name="parents",
            unsubscribe_url="https://api.example.com/u/token",
            to="parent@example.com",
        )
        self.assertEqual(message.subject, "Siu Tin Dei parents update")
        self.assertEqual(message.catalogue_id, "lx.newsletter.issue")
        self.assertEqual(delivery.unsubscribe_url, "https://api.example.com/u/token")
        titled = newsletter_mail.issue_blocks(
            "# Heading\n\nIntro line.\n\n## From the last two weeks\n- Saturday swim\n\n# Later heading\n- Evening class\n",
            "Siu Tin Dei parents update",
        )
        intro, section = titled[0], titled[1]
        self.assertIsInstance(intro, Paragraph)
        self.assertIsInstance(section, Section)
        assert isinstance(intro, Paragraph)
        assert isinstance(section, Section)
        self.assertEqual(intro.text, "Intro line.")
        self.assertEqual(section.title, "From the last two weeks")
        self.assertEqual(section.lines, ("Saturday swim",))
        later = titled[2]
        self.assertIsInstance(later, Section)
        assert isinstance(later, Section)
        self.assertEqual(later.title, "Later heading")
        self.assertEqual(later.lines, ("Evening class",))


class TestBillingAndLeads(unittest.TestCase):
    def test_invoice_keeps_the_subject_and_names_billing(self) -> None:
        import billing_mail

        message, delivery = billing_mail.invoice_message(
            number="INV-1",
            amount="480",
            reference="884422",
            due_on="2026-12-20",
            to="patron@example.com",
            pdf=Attachment("INV-1.pdf", b"%PDF-1.4", "application/pdf"),
        )
        self.assertEqual(message.subject, "Invoice INV-1 — HK$480 (FPS 884422)")
        self.assertEqual(message.why, "because an invoice was issued")
        reminder, _ = billing_mail.invoice_message(
            number="INV-1",
            amount="480",
            reference="884422",
            due_on="2026-12-20",
            to="patron@example.com",
            reminder=True,
        )
        self.assertEqual(reminder.why, "because this invoice is due")
        self.assertEqual(delivery.from_name, "Siu Tin Dei Billing")
        self.assertEqual(delivery.reply_to, delivery.from_address)
        self.assertEqual(delivery.attachments[0].filename, "INV-1.pdf")

    def test_parent_and_provider_subjects(self) -> None:
        import leads_mail

        parent, parent_d = leads_mail.parent_message("parent@example.com", "Northwind Tutors")
        provider, provider_d = leads_mail.provider_message(
            "provider@example.com", "A parent asked about Saturday classes."
        )
        named, _ = leads_mail.parent_message("parent@example.com", "Northwind Tutors")
        self.assertIn("Northwind Tutors", " ".join(block.text for block in named.blocks if hasattr(block, "text")))
        self.assertEqual(parent.subject, "We have passed your request to the provider")
        self.assertEqual(provider.subject, "New parent lead from Siu Tin Dei")
        self.assertEqual(parent.template, Template.TRANSACTIONAL)
        self.assertEqual(provider.template, Template.LETTER)
        self.assertEqual(parent_d.from_name, "Siu Tin Dei")
        self.assertEqual(provider_d.from_name, "Siu Tin Dei")
        self.assertFalse(provider_d.automatic)


class TestLetterAndOutreach(unittest.TestCase):
    def test_board_reply_is_a_letter_from_the_board_name(self) -> None:
        import board_letter

        message, delivery = board_letter.letter_for(
            {
                "fromMailbox": "hello",
                "to": ["patron@example.com"],
                "subject": "Re: Saturday session",
                "text": "Thanks for the note.\n\nThe siutindei team",
                "inReplyTo": "<earlier@example.com>",
            },
            sent_by="coo",
        )
        self.assertEqual(message.catalogue_id, "lx.board.reply")
        self.assertEqual(message.template, Template.LETTER)
        self.assertEqual(delivery.from_name, "Siu Tin Dei")
        self.assertEqual(delivery.reply_to, delivery.from_address)
        security, security_delivery = board_letter.letter_for(
            {
                "fromMailbox": "security@lx-software.com",
                "to": ["owner@example.com"],
                "subject": "Partner key used",
                "text": "Hello, two places are left.",
            },
            sent_by="partner-key",
        )
        self.assertIsNone(security_delivery.reply_to)
        from mail_kit.build import build_mail

        self.assertIsNone(build_mail(security, security_delivery).reply_to)
        one_line, _ = board_letter.letter_for(
            {
                "fromMailbox": "hello",
                "to": ["patron@example.com"],
                "subject": "Re: Saturday session",
                "text": "Hello, two places are left.",
            },
            sent_by="coo",
        )
        self.assertTrue(any(isinstance(block, Paragraph) for block in one_line.blocks))
        build_mail(one_line, _)
        self.assertEqual(delivery.board_seat, "coo")
        self.assertFalse(delivery.automatic)
        self.assertIn(
            "The Siu Tin Dei team", " ".join(block.text for block in message.blocks if hasattr(block, "text"))
        )

    def test_outreach_is_automatic_and_has_unsubscribe(self) -> None:
        import outreach_mail

        message, delivery = outreach_mail.sequence_message(
            subject="A free listing for Northwind Tutors on Siu Tin Dei",
            body="Siu Tin Dei is a free directory.",
            to="info@example.com",
            unsubscribe_url="https://api.example.com/u/prospect",
        )
        self.assertEqual(message.catalogue_id, "lx.outreach.sequence")
        self.assertTrue(delivery.automatic)
        self.assertIs(delivery.html, False)
        self.assertEqual(delivery.from_name, "Siu Tin Dei Partnerships")
        self.assertEqual(delivery.reply_to, "partnerships@siutindei.com")
        raw = submit(
            message,
            delivery,
            client=FakeSes(),
            production=True,
        )
        self.assertTrue(raw.ok)
        msg = message_from_bytes(raw.raw)
        self.assertEqual(msg["Auto-Submitted"], "auto-generated")
        self.assertIn("List-Unsubscribe", msg)
        self.assertTrue(str(msg["X-LX-Mail"]).startswith("lx.outreach.sequence;"))
        bang, _ = outreach_mail.sequence_message(
            subject="A free listing for Fun Play! on Siu Tin Dei",
            body="Siu Tin Dei is a free directory.",
            to="info@example.com",
            unsubscribe_url="https://api.example.com/u/prospect",
        )
        self.assertEqual(bang.subject, "A free listing for Fun Play on Siu Tin Dei")
        self.assertTrue(submit(bang, _, client=FakeSes(), production=True).ok)

    def test_deliver_still_returns_when_the_index_write_fails(self) -> None:
        from unittest.mock import patch

        client = FakeSes()
        with patch("board_mail.ingest_bytes", side_effect=RuntimeError("index down patron@example.com")):
            with patch("board_mail._log_event") as log:
                result = deliver(_invoice(), _delivery(environment="production"), client=client, index_table=object())
        self.assertTrue(result.ok)
        self.assertEqual(len(client.calls), 1)
        logged = " ".join(str(call) for call in log.call_args_list)
        self.assertIn("board_mail_index_failed", logged)
        self.assertNotIn("patron@example.com", logged)

    def test_preview_shows_the_clipped_kit_subject(self) -> None:
        import board_letter

        long_subject = "A" * 180

        def plan_for(_table: object, _op: str, _args: dict[str, object]) -> dict[str, object]:
            return {
                "fromMailbox": "hello",
                "to": ["patron@example.com"],
                "cc": [],
                "subject": long_subject,
                "text": "Thanks for the note.",
                "threadId": "thread-1",
            }

        card = board_letter.preview_card(
            type("Ctx", (), {"table": object()})(),
            {},
            op="mail_reply",
            plan_for=plan_for,
            enabled=lambda: True,
            mail_error=Exception,
        )
        self.assertLessEqual(len(str(card["subject"])), 120)
        self.assertIn("The Siu Tin Dei team", str(card["text"]))
        self.assertNotEqual(card["subject"], long_subject)


if __name__ == "__main__":
    unittest.main()
