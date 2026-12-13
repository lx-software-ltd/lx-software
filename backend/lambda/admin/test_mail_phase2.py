"""Phase 2: kit notices stay automatic mail, and the CI fixture stays pinned."""

from __future__ import annotations

import json
import os
import unittest
from email import policy
from email.parser import BytesParser
from pathlib import Path
from unittest.mock import patch

import board_mail
import board_review_mail
import board_store
from mail_kit.build import build_mail, mime_bytes
from mail_kit.ci_fixture import cases, render_case
from mail_kit.model import Delivery, Headline, Message, Severity, Template
from mail_kit.subjects import internal_subject
from mail_outbound import deliver
from test_board_mail import MailTestCase
from test_board_mail import build_mail as raw_mail

_FIXTURE = Path(__file__).resolve().parents[3] / "scripts" / "cloudflare" / "ci-notice-fixture.json"


def _notice_bytes(message: Message, delivery: Delivery) -> bytes:
    return mime_bytes(build_mail(message, delivery))


class TestKitIngest(MailTestCase):
    def test_self_test_display_name_is_archived_as_bulk(self) -> None:
        message = Message(
            catalogue_id="lx.mail.self-test",
            template=Template.NOTICE,
            brand="siutindei",
            blocks=(Headline("This is a test message from the Siu Tin Dei Executive Board mail sender."),),
            subject=internal_subject("Siu Tin Dei", "Mail", "self-test"),
            severity=Severity.INFO,
            area="Mail",
            job_id="selftest:owner",
        )
        delivery = Delivery(
            from_address="hello@siutindei.com",
            from_name="Siu Tin Dei",
            to=("owner@example.com",),
            environment="production",
        )
        result = board_mail.ingest_bytes(self.table, _notice_bytes(message, delivery), direction="in")
        self._assert_archived(result, "Siu Tin Dei", "lx.mail.self-test")

    def test_daily_review_display_name_is_archived_as_bulk(self) -> None:
        message, delivery = board_review_mail._pair({"date": "2026-12-11"}, "owner@example.com")  # noqa: SLF001
        result = board_mail.ingest_bytes(self.table, _notice_bytes(message, delivery), direction="in")
        self._assert_archived(result, "Siu Tin Dei Board", "lx.board.daily-review")

    def test_display_name_and_catalogue_header_without_auto_submitted_stay_human(self) -> None:
        raw = raw_mail(
            frm="Siu Tin Dei <hello@siutindei.com>",
            to="owner@example.com",
            subject="A note from the office",
            text="Please read this yourself.",
            message_id="<human-note@siutindei.com>",
            headers={
                "X-LX-Mail": "lx.mail.self-test; env=production; id=<human-note@siutindei.com>",
                "Auto-Submitted": "no",
            },
        )
        result = board_mail.ingest_bytes(self.table, raw, direction="in")
        stored = board_store.list_mail_messages(self.table, result["threadId"])[0]
        thread = board_store.get_mail_thread(self.table, result["threadId"])
        assert thread is not None
        self.assertFalse(stored["bulk"])
        self.assertFalse(stored["skipTriage"])
        self.assertEqual(stored["from"]["name"], "Siu Tin Dei")
        self.assertNotEqual(thread.get("disposition"), "archived")
        self.assertTrue(thread["unread"])

    def test_daily_review_send_is_indexed_and_not_archived(self) -> None:
        result, html = board_review_mail.send(self.table, {"date": "2026-12-11"}, "owner@example.com")
        self.assertTrue(result.ok)
        self.assertNotIn("http", html)
        threads = board_store.list_mail_threads(self.table)
        self.assertEqual(len(threads), 1)
        self.assertNotEqual(threads[0].get("disposition"), "archived")
        self.assertEqual(self.ses.sent[0]["FromEmailAddress"], "board@siutindei.com")
        self.assertTrue(str(self.ses.last_raw()["Subject"]).startswith("[Siu Tin Dei] Board: daily review"))

    def test_memo_send_is_indexed_and_not_archived(self) -> None:
        result, html = board_review_mail.send_memo(
            self.table,
            {"date": "2026-12-11", "memo": "Directory first. Stop carrying items with no owner."},
            "owner@example.com",
        )
        self.assertTrue(result.ok)
        self.assertIn("Directory first", html)
        threads = board_store.list_mail_threads(self.table)
        self.assertEqual(len(threads), 1)
        self.assertNotEqual(threads[0].get("disposition"), "archived")
        self.assertEqual(self.ses.sent[0]["FromEmailAddress"], "board@siutindei.com")
        self.assertTrue(str(self.ses.last_raw()["Subject"]).startswith("[Siu Tin Dei] Board: memo"))

    def _assert_archived(self, result: dict, from_name: str, catalogue_id: str) -> None:
        stored = board_store.list_mail_messages(self.table, result["threadId"])[0]
        thread = board_store.get_mail_thread(self.table, result["threadId"])
        assert thread is not None
        self.assertTrue(stored["bulk"])
        self.assertTrue(stored["skipTriage"])
        self.assertEqual(stored["autoSubmitted"], "auto-generated")
        self.assertEqual(stored["from"]["name"], from_name)
        self.assertIn(catalogue_id, stored["text"])
        self.assertEqual(thread["disposition"], "archived")
        self.assertEqual(thread.get("archivedReason"), "bulk")
        self.assertFalse(thread["unread"])


class TestLinkedInNotice(unittest.TestCase):
    def test_a_bad_address_or_a_mismatch_does_not_raise(self) -> None:
        import linkedin
        import linkedin_notice

        notice = linkedin_notice.drafts_ready(1, "https://admin.lx-software.com/lx-software?tab=linkedin")
        self.assertFalse(linkedin.send_notice("owner@localhost", notice.subject, notice.body, notice=notice))
        self.assertFalse(linkedin.send_notice("owner@example.com", "other", notice.body, notice=notice))


class TestCiFixture(unittest.TestCase):
    def test_the_worker_fixture_matches_the_kit(self) -> None:
        stored = json.loads(_FIXTURE.read_text(encoding="utf-8"))
        rendered = [{"input": case, "output": render_case(case)} for case in cases()]
        self.assertEqual(stored["cases"], rendered)


class TestStagingPrefix(unittest.TestCase):
    def test_internal_staging_keeps_the_recipient_and_prefixes_the_subject(self) -> None:
        message = Message(
            catalogue_id="lx.mail.self-test",
            template=Template.NOTICE,
            brand="siutindei",
            blocks=(Headline("This is a test message from the Siu Tin Dei Executive Board mail sender."),),
            subject=internal_subject("Siu Tin Dei", "Mail", "self-test"),
            severity=Severity.INFO,
            area="Mail",
            job_id="selftest:owner",
        )
        delivery = Delivery(
            from_address="hello@siutindei.com",
            from_name="Siu Tin Dei",
            to=("owner@example.com",),
            environment="staging",
        )
        sent: list[dict] = []

        class Client:
            def send_email(self, **payload: object) -> dict[str, str]:
                sent.append(payload)
                return {"MessageId": "ses-1"}

        with patch.dict(os.environ, {"MAIL_ENVIRONMENT": "staging"}):
            result = deliver(message, delivery, client=Client())
        self.assertTrue(result.ok)
        self.assertEqual(sent[0]["Destination"]["ToAddresses"], ["owner@example.com"])
        self.assertEqual(sent[0]["FromEmailAddress"], "hello@siutindei.com")
        parsed = BytesParser(policy=policy.default).parsebytes(sent[0]["Content"]["Raw"]["Data"])
        self.assertTrue(str(parsed["Subject"]).startswith("[staging] [Siu Tin Dei] Mail: self-test"))
