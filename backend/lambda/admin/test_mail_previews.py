"""The preview registry writes fictional customer mail and calls no service."""

from __future__ import annotations

import json
import logging
import os
import re
import tempfile
import unittest
from email import message_from_bytes
from email.message import EmailMessage
from email.policy import default
from pathlib import Path
from unittest.mock import patch

_LITERAL = re.compile(r"""catalogue_id=["']([a-z0-9-]+\.[a-z0-9.-]+)["']""")
_AWS = ("AWS_", "STRIPE_")
# Catalogue ids defined in this repository that this product does not send.
_NOT_THIS_PRODUCT = frozenset(
    {
        "es.auth.sign-in",
        "es.booking.confirmed",
        "es.contact.received",
        "es.guide.ready",
        "es.intro-call.confirmed",
        "fa.brief.daily",
        "fa.breaker.tripped",
        "fa.job.failed",
        "lx.board.daily-review",
        "lx.ci.workflow-failed",
        "lx.ci.workflow-recovered",
        "lx.linkedin.drafts-ready",
        "lx.linkedin.post-due",
        "lx.linkedin.publish-failed",
        "lx.linkedin.retries-stopped",
        "lx.mail.self-test",
        "lx.security.partner-key-used",
        "lx.statements.parse-result",
        "std.auth.sign-in",
    }
)


def _repo() -> Path:
    return Path(__file__).resolve().parents[3]


def _ids_file() -> Path:
    return _repo() / "scripts" / "mail" / "customer-ids.txt"


def _customer_ids() -> list[str]:
    rows: list[str] = []
    for raw in _ids_file().read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("pending "):
            rows.append(line)
    return rows


def _literals() -> set[str]:
    found: set[str] = set()
    for path in _repo().rglob("*.py"):
        if path.name.startswith("test_") or "tests" in path.parts:
            continue
        found.update(_LITERAL.findall(path.read_text(encoding="utf-8")))
    return found


class MailPreviewRegistryTest(unittest.TestCase):
    def test_export_writes_one_file_per_entry_without_aws(self) -> None:
        saved = os.environ.copy()
        for key in list(os.environ):
            if key.startswith(_AWS):
                del os.environ[key]
        try:
            with (
                patch("boto3.client", side_effect=AssertionError("aws")),
                patch("boto3.resource", side_effect=AssertionError("aws")),
            ):
                from mail_kit.preview import export
                from mail_previews import previews

                rows = previews()
                with tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    export(rows, root, product="LX Software")
                    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
                    names = sorted(path.name for path in root.glob("*.eml"))
        finally:
            os.environ.clear()
            os.environ.update(saved)
        expected = sorted(row.message.catalogue_id + "--" + row.variant + ".eml" for row in rows)
        self.assertEqual(names, expected)
        self.assertEqual(sorted(item["file"] for item in manifest["messages"]), expected)
        self.assertEqual(
            {item["catalogue_id"] for item in manifest["messages"]},
            set(_customer_ids()),
        )

    def test_the_long_subject_is_the_customer_subject(self) -> None:
        from mail_kit.preview import export
        from mail_previews import previews

        long = next(
            row for row in previews() if row.message.catalogue_id == "lx.newsletter.issue" and row.variant == "long"
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            export([long], root, product="LX Software")
            payload = next(root.glob("*.eml")).read_bytes()
            manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        message = message_from_bytes(payload, policy=default)
        subject = manifest["messages"][0]["production_subject"]
        self.assertEqual(subject, long.message.subject)
        self.assertGreater(len(subject), 110)
        self.assertEqual(len(str(message["Subject"])), 120)
        self.assertTrue(str(message["Subject"]).endswith("…"))

    def test_outreach_has_no_html_and_the_invoice_has_a_pdf(self) -> None:
        from mail_kit.preview import export
        from mail_previews import previews

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            export(previews(), root, product="LX Software")
            letter = (root / "lx.outreach.sequence--en.eml").read_bytes()
            invoice = (root / "lx.billing.invoice--en.eml").read_bytes()
        outreach = message_from_bytes(letter, policy=default)
        self.assertIsInstance(outreach, EmailMessage)
        assert isinstance(outreach, EmailMessage)
        self.assertIsNone(outreach.get_body(preferencelist=("html",)))
        attached = message_from_bytes(invoice, policy=default)
        pdfs = [part for part in attached.walk() if part.get_content_type() == "application/pdf"]
        self.assertEqual(len(pdfs), 1)
        self.assertTrue(pdfs[0].get_payload(decode=True).startswith(b"%PDF-"))

    def test_the_scan_reads_either_quote(self) -> None:
        sample = "catalogue_id=\"lx.billing.invoice\" catalogue_id='lx.outreach.sequence'"
        self.assertEqual(_LITERAL.findall(sample), ["lx.billing.invoice", "lx.outreach.sequence"])

    def test_every_customer_message_has_a_long_variant(self) -> None:
        from mail_previews import previews

        long = {row.message.catalogue_id for row in previews() if row.variant == "long"}
        self.assertEqual(long, set(_customer_ids()))

    def test_export_does_not_log_a_send(self) -> None:
        from mail_kit.preview import export
        from mail_previews import previews

        records: list[str] = []

        class _Capture(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                records.append(record.getMessage())

        handler = _Capture()
        logger = logging.getLogger("mail_kit")
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        try:
            with tempfile.TemporaryDirectory() as directory:
                export(previews(), Path(directory), product="LX Software")
        finally:
            logger.removeHandler(handler)
        self.assertFalse(any("lx_mail_sent" in line for line in records))

    def test_every_catalogue_literal_is_classified(self) -> None:
        listed = set(_customer_ids())
        unknown = _literals() - listed - _NOT_THIS_PRODUCT
        self.assertEqual(unknown, set(), sorted(unknown))

    def test_every_customer_id_has_a_preview(self) -> None:
        from mail_previews import previews

        present = {row.message.catalogue_id for row in previews()}
        self.assertEqual(present, set(_customer_ids()))


if __name__ == "__main__":
    unittest.main()
