"""Export customer previews as the staging MIME and a manifest."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timezone
from email import message_from_bytes
from email.policy import default
from pathlib import Path
from unittest.mock import patch

from mail_kit.model import Delivery, Headline, MailKitError, Message, Paragraph, Severity, Template
from mail_kit.preview import PLACEHOLDER, Preview, export
from mail_kit.send import SendResult
from mail_kit.subjects import customer_subject, internal_subject

SENT = datetime(2026, 12, 11, 0, 43, tzinfo=timezone.utc)


def _message(template: Template = Template.TRANSACTIONAL, **overrides: object) -> Message:
    base: dict[str, object] = {
        "catalogue_id": "lx.billing.invoice",
        "template": template,
        "brand": "lx-software",
        "subject": customer_subject("Invoice INV-1"),
        "why": "because a booking was confirmed",
        "sent_at": SENT,
        "blocks": (Headline("Invoice INV-1"), Paragraph("Please pay the attached total.")),
    }
    base.update(overrides)
    return Message(**base)  # type: ignore[arg-type]


def _delivery(**overrides: object) -> Delivery:
    base: dict[str, object] = {
        "from_address": "billing@example.com",
        "from_name": "Example Billing",
        "to": ("patron@example.com",),
        "reply_to": "billing@example.com",
        "questions": "reader@example.com",
        "cc": ("other@example.com",),
        "environment": "production",
        "message_id": "<lx.billing.invoice@example.com>",
    }
    base.update(overrides)
    return Delivery(**base)  # type: ignore[arg-type]


class PreviewExportTest(unittest.TestCase):
    def test_internal_mail_is_refused(self) -> None:
        notice = Message(
            catalogue_id="lx.mail.self-test",
            template=Template.NOTICE,
            brand="lx-software",
            severity=Severity.INFO,
            area="Mail",
            subject=internal_subject("LX Software", "Mail", "self-test"),
            job_id="job-1",
            sent_at=SENT,
            blocks=(Headline("Self-test"), Paragraph("The sender works.")),
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaises(MailKitError):
                export(
                    [Preview("en", notice, _delivery())],
                    root,
                    product="LX Software",
                )
            self.assertEqual(list(root.glob("*.eml")), [])
            self.assertFalse((root / "manifest.json").exists())

    def test_customer_preview_uses_the_placeholder_and_strips_unsubscribe(self) -> None:
        newsletter = _message(
            Template.NEWSLETTER,
            catalogue_id="lx.newsletter.issue",
            subject=customer_subject("Saturday classes"),
            blocks=(Paragraph("Three Saturday classes have space this month."),),
        )
        previews = [
            Preview("en", _message(), _delivery()),
            Preview(
                "en",
                newsletter,
                _delivery(
                    message_id="<lx.newsletter.issue@example.com>",
                    unsubscribe_url="https://example.com/unsub/token",
                ),
            ),
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            export(previews, root, product="LX Software")
            manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["version"], 1)
            self.assertEqual(manifest["product"], "LX Software")
            self.assertEqual(
                [row["file"] for row in manifest["messages"]],
                ["lx.billing.invoice--en.eml", "lx.newsletter.issue--en.eml"],
            )
            for row in manifest["messages"]:
                payload = (root / row["file"]).read_bytes()
                message = message_from_bytes(payload, policy=default)
                self.assertEqual(str(message["To"]), PLACEHOLDER)
                self.assertTrue(str(message["Subject"]).startswith("[staging] "))
                self.assertEqual(
                    row["production_subject"],
                    str(message["Subject"])[len("[staging] ") :],
                )
                self.assertNotIn("List-Unsubscribe", message)
                self.assertNotIn("Cc", message)
                self.assertIn("; env=staging; id=", str(message["X-LX-Mail"]))
                self.assertEqual(row["catalogue_id"], str(message["X-LX-Mail"]).split(";", 1)[0])
                self.assertEqual(row["locale"], "en")
            self.assertEqual(manifest["messages"][0]["template"], "transactional")
            self.assertEqual(manifest["messages"][1]["template"], "newsletter")
            self.assertEqual(manifest["messages"][0]["production_subject"], "Invoice INV-1")
            issue = (root / "lx.newsletter.issue--en.eml").read_bytes()
            self.assertNotIn(b"unsub", issue)

    def test_a_refused_send_raises(self) -> None:
        refused = SendResult(False, "invalid", "", "lx.billing.invoice", 0)
        with tempfile.TemporaryDirectory() as directory:
            with patch("mail_kit.preview.send", return_value=refused):
                with self.assertRaises(MailKitError):
                    export(
                        [Preview("en", _message(), _delivery())],
                        Path(directory),
                        product="LX Software",
                    )
            self.assertFalse((Path(directory) / "manifest.json").exists())


if __name__ == "__main__":
    unittest.main()
