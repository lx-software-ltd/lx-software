"""The 38 catalogue samples, their snapshots, and the gallery."""

from __future__ import annotations

import os
import unittest
from email import message_from_bytes
from pathlib import Path

from mail_kit.build import build_mail, mime_bytes
from mail_kit.gallery import gallery_html
from mail_kit.model import Template
from mail_kit.samples import CATALOGUE_IDS, SAMPLES

EXPECTED = frozenset(
    {
        "lx.linkedin.drafts-ready",
        "lx.linkedin.post-due",
        "lx.linkedin.publish-failed",
        "lx.linkedin.retries-stopped",
        "lx.statements.parse-result",
        "lx.security.partner-key-used",
        "lx.board.daily-review",
        "lx.ci.workflow-failed",
        "lx.ci.workflow-recovered",
        "lx.mail.self-test",
        "lx.newsletter.confirm",
        "lx.newsletter.issue",
        "lx.billing.invoice",
        "lx.billing.reminder",
        "lx.leads.parent-confirm",
        "lx.leads.provider-handoff",
        "lx.outreach.sequence",
        "lx.board.reply",
        "std.ticket.access-request.new",
        "std.ticket.suggestion.new",
        "std.ticket.feedback.new",
        "std.ticket.access-request.decided",
        "std.ticket.suggestion.decided",
        "std.ticket.feedback.decided",
        "std.auth.sign-in",
        "es.contact.inquiry",
        "es.website.recap",
        "es.sales.lead-assigned",
        "es.contact.received",
        "es.booking.confirmed",
        "es.intro-call.confirmed",
        "es.guide.ready",
        "es.billing.public-invoice",
        "es.billing.issued-invoice",
        "es.auth.sign-in",
        "fa.brief.daily",
        "fa.job.failed",
        "fa.breaker.tripped",
    }
)

SNAP = Path(__file__).resolve().parent / "mail_kit" / "snapshots"
CUSTOMER = {Template.ACCOUNT, Template.TRANSACTIONAL, Template.LETTER, Template.NEWSLETTER}


class TestSamples(unittest.TestCase):
    def test_one_snapshot_for_every_catalogue_message(self) -> None:
        primary = [sample for sample in SAMPLES if sample.snapshot]
        ids = [sample.message.catalogue_id for sample in primary]
        self.assertEqual(sorted(ids), sorted(EXPECTED))
        self.assertEqual(CATALOGUE_IDS, EXPECTED)
        self.assertEqual(len(ids), len(set(ids)))

    def test_snapshots_match_the_renderer(self) -> None:
        update = os.environ.get("MAIL_KIT_UPDATE_SNAPSHOTS") == "1"
        for sample in SAMPLES:
            if not sample.snapshot:
                continue
            built = build_mail(sample.message, sample.delivery)
            self.assertTrue(built.text.strip())
            self._match(sample.message.catalogue_id + ".txt", built.text, update)
            self._match(sample.message.catalogue_id + ".html", built.html or "", update)

    def test_gallery_names_every_message(self) -> None:
        html = gallery_html()
        for catalogue_id in CATALOGUE_IDS:
            self.assertIn(catalogue_id, html)
        self.assertIn("確認訂閱小天地清單", html)
        self.assertIn("谢谢", html)

    def test_sample_headers_follow_the_template(self) -> None:
        for sample in SAMPLES:
            if not sample.snapshot:
                continue
            built = build_mail(sample.message, sample.delivery)
            parsed = message_from_bytes(mime_bytes(built))
            template = sample.message.template
            self.assertIn(sample.delivery.from_name, parsed["From"])
            self.assertIn(sample.delivery.from_address, parsed["From"])
            self.assertTrue(parsed["X-LX-Mail"].startswith(sample.message.catalogue_id + "; env="))
            customer = template in CUSTOMER
            if template in {Template.NOTICE, Template.DIGEST}:
                self.assertEqual(parsed["Auto-Submitted"], "auto-generated")
                self.assertIsNone(parsed["Reply-To"])
            if template in {Template.ACCOUNT, Template.TRANSACTIONAL, Template.NEWSLETTER}:
                self.assertEqual(parsed["Auto-Submitted"], "auto-generated")
                self.assertTrue(parsed["Reply-To"])
            if template is Template.NEWSLETTER or sample.delivery.unsubscribe_url:
                self.assertIn("http", parsed["List-Unsubscribe"])
                self.assertEqual(parsed["List-Unsubscribe-Post"], "List-Unsubscribe=One-Click")
            else:
                self.assertIsNone(parsed["List-Unsubscribe"])
            if customer:
                self.assertNotIn("[", built.subject)
                self.assertNotIn("!", built.subject)
            else:
                self.assertTrue(built.subject.startswith("["))
            self.assertLessEqual(len(built.subject), 120)
            if sample.message.catalogue_id == "lx.board.reply":
                self.assertIsNone(parsed["Reply-To"])
            if sample.message.catalogue_id in {
                "std.auth.sign-in",
                "std.ticket.access-request.decided",
                "std.ticket.suggestion.decided",
                "std.ticket.feedback.decided",
            }:
                self.assertEqual(parsed["Reply-To"], "support@siutindei.com")
                self.assertIn("support@siutindei.com", built.text)
            if sample.message.catalogue_id == "lx.outreach.sequence":
                self.assertEqual(parsed.get_content_type(), "text/plain")
                self.assertEqual(parsed["Reply-To"], "partnerships@siutindei.com")
                self.assertIn("小天地團隊", built.text)
                self.assertIn("尚未在小天地上架", built.text)

    def test_nothing_outside_the_kit_imports_it(self) -> None:
        allowed = {
            "mail_outbound.py",
            "linkedin_notice.py",
            "parse_notify.py",
            "board_security_mail.py",
            "board_review_mail.py",
            "mail_selftest.py",
            "billing_mail.py",
            "leads_mail.py",
            "newsletter_mail.py",
            "outreach_mail.py",
            "board_letter.py",
            "mail_previews.py",
        }
        root = Path(__file__).resolve().parent
        offenders: list[str] = []
        for path in root.rglob("*.py"):
            if "mail_kit" in path.parts or path.name.startswith("test_"):
                continue
            text = path.read_text(encoding="utf-8")
            if "mail_kit" in text and str(path.relative_to(root)) not in allowed:
                offenders.append(str(path.relative_to(root)))
        self.assertEqual(offenders, [])

    def _match(self, name: str, actual: str, update: bool) -> None:
        path = SNAP / name
        if update:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(actual, encoding="utf-8")
            return
        self.assertTrue(path.is_file(), name)
        self.assertEqual(path.read_text(encoding="utf-8"), actual, name)
