"""Partner-key use mail leaves from security@lx-software.com."""

from __future__ import annotations

import os
import unittest
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from typing import Any
from unittest.mock import patch

import board_mail
import partner_key_mail


class FakeSES:
    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []

    def send_email(self, **kwargs: Any) -> dict[str, Any]:
        self.sent.append(kwargs)
        return {"MessageId": "ses-security"}


def _plan() -> dict[str, str | list[str]]:
    return {
        "fromMailbox": partner_key_mail.PARTNER_KEY_FROM,
        "to": ["owner@example.com"],
        "subject": "Partner key used",
        "text": "A partner key was used (allowed).\n",
    }


class PartnerKeyMailTests(unittest.TestCase):
    def setUp(self) -> None:
        self.ses = FakeSES()
        patcher = patch.object(board_mail, "_ses_client", lambda: self.ses)
        patcher.start()
        self.addCleanup(patcher.stop)
        env = patch.dict(os.environ, {"BOARD_MAIL_SENDING_ENABLED": "true"})
        env.start()
        self.addCleanup(env.stop)

    def _raw(self) -> EmailMessage:
        parsed = BytesParser(policy=policy.default).parsebytes(self.ses.sent[-1]["Content"]["Raw"]["Data"])
        if not isinstance(parsed, EmailMessage):
            raise TypeError("expected an email message")
        return parsed

    def test_sends_from_security(self) -> None:
        out = partner_key_mail.send(None, _plan(), sent_by="partner-key")
        self.assertEqual(out["from"], "security@lx-software.com")
        self.assertEqual(self.ses.sent[0]["FromEmailAddress"], "security@lx-software.com")
        self.assertEqual(self.ses.sent[0]["Destination"]["ToAddresses"], ["owner@example.com"])
        raw = self._raw()
        self.assertEqual(raw["From"], "LX Software Security <security@lx-software.com>")
        self.assertEqual(raw["Subject"], "Partner key used")
        self.assertTrue(str(raw["Message-ID"]).endswith("@lx-software.com>"))

    def test_other_callers_cannot_send(self) -> None:
        with self.assertRaises(board_mail.MailError):
            partner_key_mail.send(None, _plan(), sent_by="coo")
        self.assertEqual(self.ses.sent, [])

    def test_sending_off_refuses(self) -> None:
        with patch.dict(os.environ, {"BOARD_MAIL_SENDING_ENABLED": "false"}):
            with self.assertRaises(board_mail.MailError):
                partner_key_mail.send(None, _plan(), sent_by="partner-key")
        self.assertEqual(self.ses.sent, [])


if __name__ == "__main__":
    unittest.main()
