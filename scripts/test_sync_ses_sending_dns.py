#!/usr/bin/env python3
"""Unit tests for SES → Cloudflare DKIM record mapping (no network)."""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "sync-ses-sending-dns.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("sync_ses_sending_dns", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SyncSesSendingDnsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.mod = _load_module()

    def test_dkim_records_from_tokens(self) -> None:
        ident = {"DkimAttributes": {"Status": "FAILED", "Tokens": ["abc", "def", ""]}}
        rows = self.mod.dkim_records(ident, "partners.siutindei.com")
        self.assertEqual(
            [(r["name"], r["content"]) for r in rows],
            [
                (
                    "abc._domainkey.partners.siutindei.com",
                    "abc.dkim.amazonses.com",
                ),
                (
                    "def._domainkey.partners.siutindei.com",
                    "def.dkim.amazonses.com",
                ),
            ],
        )

    def test_mail_from_mx_and_spf(self) -> None:
        ident = {"MailFromAttributes": {"MailFromDomain": "mail.partners.siutindei.com"}}
        rows = self.mod.mail_from_records(ident, "partners.siutindei.com", "ap-southeast-1")
        self.assertEqual(rows[0]["type"], "MX")
        self.assertEqual(rows[0]["content"], "feedback-smtp.ap-southeast-1.amazonses.com")
        self.assertEqual(rows[0]["priority"], 10)
        self.assertEqual(rows[1]["content"], "v=spf1 include:amazonses.com ~all")

    def test_desired_records_combine(self) -> None:
        ident = {
            "DkimAttributes": {"Tokens": ["tok1"]},
            "MailFromAttributes": {"MailFromDomain": "mail.example.com"},
        }
        rows = self.mod.desired_records(ident, "example.com", "ap-southeast-1")
        self.assertEqual([r["type"] for r in rows], ["CNAME", "MX", "TXT"])

    def test_domain_without_mail_from_still_defaults_the_host(self) -> None:
        rows = self.mod.mail_from_records({}, "example.com", "ap-southeast-1")
        self.assertEqual(rows[0]["name"], "mail.example.com")

    def test_address_identity_publishes_mail_from_without_dkim(self) -> None:
        ident = {"MailFromAttributes": {"MailFromDomain": "mail.lx-software.com"}}
        rows = self.mod.desired_records(ident, "security@lx-software.com", "ap-southeast-1")
        self.assertEqual([r["type"] for r in rows], ["MX", "TXT"])
        self.assertEqual(rows[0]["name"], "mail.lx-software.com")
        self.assertEqual(rows[1]["name"], "mail.lx-software.com")
        self.assertFalse(self.mod.has_dkim_tokens(ident))

    def test_address_without_mail_from_has_no_records(self) -> None:
        self.assertEqual(self.mod.desired_records({}, "security@lx-software.com", "ap-southeast-1"), [])
        self.assertEqual(self.mod.mail_from_host({}, "security@lx-software.com"), "")

    def test_retry_skips_dkim_for_an_address(self) -> None:
        class FakeSes:
            def __init__(self) -> None:
                self.calls: list[tuple[str, dict]] = []

            def put_email_identity_dkim_attributes(self, **kwargs: object) -> None:
                self.calls.append(("dkim", kwargs))

            def put_email_identity_mail_from_attributes(self, **kwargs: object) -> None:
                self.calls.append(("mailfrom", kwargs))

        ses = FakeSes()
        ident = {"MailFromAttributes": {"MailFromDomain": "mail.lx-software.com"}}
        self.mod.retry_ses(ses, "security@lx-software.com", ident)
        self.assertEqual([name for name, _ in ses.calls], ["mailfrom"])
        self.assertEqual(ses.calls[0][1]["MailFromDomain"], "mail.lx-software.com")
        self.assertEqual(ses.calls[0][1]["EmailIdentity"], "security@lx-software.com")

    def test_retry_keeps_dkim_for_a_domain(self) -> None:
        class FakeSes:
            def __init__(self) -> None:
                self.calls: list[str] = []

            def put_email_identity_dkim_attributes(self, **kwargs: object) -> None:
                self.calls.append("dkim")

            def put_email_identity_mail_from_attributes(self, **kwargs: object) -> None:
                self.calls.append("mailfrom")

        ses = FakeSes()
        ident = {
            "DkimAttributes": {"Tokens": ["abc"]},
            "MailFromAttributes": {"MailFromDomain": "mail.example.com"},
        }
        self.mod.retry_ses(ses, "example.com", ident)
        self.assertEqual(ses.calls, ["dkim", "mailfrom"])


if __name__ == "__main__":
    unittest.main()
