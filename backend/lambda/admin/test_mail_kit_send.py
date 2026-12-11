"""The kit's send path: staging, the log line, and a failure that does not raise."""

from __future__ import annotations

import json
import unittest
from dataclasses import replace
from datetime import datetime, timezone
from email import message_from_bytes
from email.policy import default
from unittest.mock import patch

from mail_kit.build import build_mail
from mail_kit.model import Delivery, Headline, Message, Paragraph, Severity, Template
from mail_kit.send import send
from mail_kit.subjects import customer_subject, internal_subject

SENT = datetime(2026, 12, 11, 0, 43, tzinfo=timezone.utc)


class FakeSes:
    def __init__(self, *, fail: BaseException | None = None) -> None:
        self.fail = fail
        self.calls: list[dict[str, object]] = []

    def send_email(self, **kwargs: object) -> dict[str, str]:
        self.calls.append(kwargs)
        if self.fail is not None:
            raise self.fail
        return {"MessageId": "ses-1"}


def _notice() -> Message:
    return Message(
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


def _invoice() -> Message:
    return Message(
        catalogue_id="lx.billing.invoice",
        template=Template.TRANSACTIONAL,
        brand="siutindei",
        subject=customer_subject("Invoice INV-1"),
        why="because a booking was confirmed",
        sent_at=SENT,
        blocks=(Headline("Invoice INV-1"), Paragraph("Please pay the attached total.")),
    )


def _delivery(**overrides: object) -> Delivery:
    base: dict[str, object] = {
        "from_address": "billing@siutindei.com",
        "from_name": "Siu Tin Dei Billing",
        "to": ("patron@example.com",),
        "reply_to": "billing@siutindei.com",
        "environment": "staging",
        "message_id": "<invoice@example.com>",
    }
    base.update(overrides)
    return Delivery(**base)  # type: ignore[arg-type]


class TestSend(unittest.TestCase):
    def test_production_sends_the_bare_address_and_logs_no_address(self) -> None:
        client = FakeSes()
        notes: list[dict[str, object]] = []
        built = build_mail(_invoice(), _delivery())
        result = send(built, client=client, production=True, log=notes.append)
        self.assertTrue(result.ok)
        self.assertEqual(result.ses_message_id, "ses-1")
        self.assertEqual(result.recipients, 1)
        call = client.calls[0]
        self.assertEqual(call["FromEmailAddress"], "billing@siutindei.com")
        raw = call["Content"]["Raw"]["Data"]  # type: ignore[index]
        self.assertIn(b"Siu Tin Dei Billing", raw)
        self.assertIn(b"patron@example.com", raw)
        blob = json.dumps(notes)
        self.assertNotIn("patron@example.com", blob)
        self.assertNotIn("billing@siutindei.com", blob)
        self.assertIn("lx.billing.invoice", blob)
        self.assertIn("ses-1", blob)

    def test_staging_redirects_customer_mail(self) -> None:
        client = FakeSes()
        built = build_mail(_invoice(), _delivery())
        result = send(
            built,
            client=client,
            production=False,
            staging_to="qa@example.com",
            log=lambda _note: None,
        )
        self.assertTrue(result.ok)
        self.assertEqual(result.recipients, 1)
        call = client.calls[0]
        destination = call["Destination"]["ToAddresses"]  # type: ignore[index]
        self.assertEqual(destination, ["qa@example.com"])
        raw = call["Content"]["Raw"]["Data"]  # type: ignore[index]
        self.assertIn(b"[staging] Invoice INV-1", raw)
        self.assertNotIn(b"patron@example.com", raw)
        subject = _subject(raw)
        self.assertLessEqual(len(subject), 120)
        self.assertTrue(subject.startswith("[staging] "))

    def test_staging_without_a_test_address_skips(self) -> None:
        client = FakeSes()
        notes: list[dict[str, object]] = []
        built = build_mail(_invoice(), _delivery())
        result = send(built, client=client, production=False, staging_to=None, log=notes.append)
        self.assertFalse(result.ok)
        self.assertEqual(result.skipped, "no staging address")
        self.assertEqual(client.calls, [])
        self.assertNotIn("patron@example.com", json.dumps(notes))

    def test_internal_mail_still_sends_outside_production(self) -> None:
        client = FakeSes()
        built = build_mail(
            _notice(),
            Delivery(
                from_address="hello@siutindei.com",
                from_name="Siu Tin Dei",
                to=("owner@example.com",),
                environment="staging",
                message_id="<self-test@example.com>",
            ),
        )
        result = send(built, client=client, production=False, staging_to=None, log=lambda _note: None)
        self.assertTrue(result.ok)
        self.assertEqual(client.calls[0]["Destination"]["ToAddresses"], ["owner@example.com"])  # type: ignore[index]
        raw = client.calls[0]["Content"]["Raw"]["Data"]  # type: ignore[index]
        self.assertTrue(_subject(raw).startswith("[staging] [LX Software] "))

    def test_a_send_failure_does_not_raise_or_log_the_address(self) -> None:
        client = FakeSes(fail=RuntimeError("refused for patron@example.com"))
        notes: list[dict[str, object]] = []
        built = build_mail(_invoice(), _delivery())
        result = send(built, client=client, production=True, log=notes.append)
        self.assertFalse(result.ok)
        self.assertEqual(result.skipped, "")
        blob = json.dumps(notes)
        self.assertNotIn("patron@example.com", blob)
        self.assertIn("RuntimeError", blob)
        self.assertIn("lx.billing.invoice", blob)

    def test_building_the_message_does_not_raise(self) -> None:
        notes: list[dict[str, object]] = []
        built = build_mail(_invoice(), _delivery())
        with patch("mail_kit.send.mime_bytes", side_effect=ValueError("line\u2028break")):
            result = send(built, client=FakeSes(), production=True, log=notes.append)
        self.assertFalse(result.ok)
        self.assertNotIn("patron@example.com", json.dumps(notes))

    def test_staging_drops_the_unsubscribe_link(self) -> None:
        client = FakeSes()
        built = build_mail(*_issue())
        result = send(built, client=client, production=False, staging_to="qa@example.com", log=lambda _note: None)
        self.assertTrue(result.ok)
        raw = client.calls[0]["Content"]["Raw"]["Data"]  # type: ignore[index]
        self.assertNotIn(b"List-Unsubscribe", raw)
        self.assertNotIn(b"example.com/unsub", raw)
        self.assertIn(b"qa@example.com", raw)

    def test_a_staging_subject_stays_within_120_characters(self) -> None:
        client = FakeSes()
        message = replace(_invoice(), subject=customer_subject("A" * 200))
        built = build_mail(message, _delivery())
        send(built, client=client, production=False, staging_to="qa@example.com", log=lambda _note: None)
        subject = _subject(client.calls[0]["Content"]["Raw"]["Data"])  # type: ignore[index]
        self.assertEqual(len(subject), 120)
        self.assertTrue(subject.startswith("[staging] "))

    def test_a_bad_staging_address_does_not_raise_or_get_logged(self) -> None:
        client = FakeSes()
        notes: list[dict[str, object]] = []
        built = build_mail(_invoice(), _delivery())
        result = send(
            built,
            client=client,
            production=False,
            staging_to="qa@example.com, other@example.org",
            log=notes.append,
        )
        self.assertFalse(result.ok)
        self.assertEqual(result.skipped, "invalid")
        self.assertEqual(client.calls, [])
        self.assertNotIn("other@example.org", json.dumps(notes))

    def test_a_configuration_set_and_tags_reach_ses(self) -> None:
        client = FakeSes()
        notes: list[dict[str, object]] = []
        built = build_mail(_invoice(), _delivery())
        result = send(
            built,
            client=client,
            production=True,
            configuration_set="mail-events",
            email_tags=(("catalogue", "invoice"),),
            log=notes.append,
        )
        self.assertTrue(result.ok)
        call = client.calls[0]
        self.assertEqual(call["ConfigurationSetName"], "mail-events")
        self.assertEqual(call["EmailTags"], [{"Name": "catalogue", "Value": "invoice"}])
        self.assertNotIn("mail-events", json.dumps(notes))

    def test_a_bad_email_tag_does_not_raise(self) -> None:
        client = FakeSes()
        built = build_mail(_invoice(), _delivery())
        result = send(built, client=client, production=True, email_tags=(("bad tag", "x"),), log=lambda _note: None)
        self.assertFalse(result.ok)
        self.assertEqual(result.skipped, "invalid")
        self.assertEqual(client.calls, [])


def _issue() -> tuple[Message, Delivery]:
    return (
        Message(
            catalogue_id="lx.newsletter.issue",
            template=Template.NEWSLETTER,
            brand="siutindei",
            subject=customer_subject("Parents update"),
            why="because you confirmed this list",
            sent_at=SENT,
            blocks=(Paragraph("This week."),),
        ),
        Delivery(
            from_address="news@siutindei.com",
            from_name="Siu Tin Dei",
            to=("patron@example.com",),
            reply_to="hello@siutindei.com",
            unsubscribe_url="https://example.com/unsub/token",
            environment="staging",
            message_id="<issue@example.com>",
        ),
    )


def _subject(raw: bytes) -> str:
    parsed = message_from_bytes(raw, policy=default)
    subject = parsed["Subject"]
    if not subject:
        raise AssertionError("no subject")
    return str(subject)
