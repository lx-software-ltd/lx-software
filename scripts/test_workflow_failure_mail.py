#!/usr/bin/env python3
"""Unit tests for the workflow-failure mail Worker and its publish script."""

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT / "cloudflare" / "publish-workflow-failure-mail.py"
WORKER = ROOT / "cloudflare" / "workflow-failure-mail.mjs"
NODE_TEST = ROOT / "cloudflare" / "workflow-failure-mail.test.mjs"
MAILBOX = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def _load_module():
    spec = importlib.util.spec_from_file_location("publish_workflow_failure_mail", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class WorkflowFailureMailTests(unittest.TestCase):
    def setUp(self) -> None:
        self.mod = _load_module()

    def test_addresses_and_secret_are_narrow(self) -> None:
        self.assertTrue(self.mod.single_address("ci@lx-software.com"))
        self.assertFalse(self.mod.single_address(" ci@lx-software.com"))
        self.assertFalse(self.mod.single_address("ci@lx-software.com, other@lx-software.com"))
        self.assertFalse(self.mod.single_address("Name <ci@lx-software.com>"))
        self.assertTrue(self.mod.on_sender_domain("CI@Lx-software.COM"))
        self.assertFalse(self.mod.on_sender_domain("ci@example.com"))
        self.assertEqual(self.mod.normalize_sender("CI@Lx-software.COM"), "CI@lx-software.com")
        self.assertFalse(self.mod.valid_secret("short"))
        self.assertFalse(self.mod.valid_secret("webhook secret value"))
        self.assertTrue(self.mod.valid_secret("x" * 16))

    def test_validation_errors_omit_the_values(self) -> None:
        cases = (
            ("person@example.com", "owner@example.com", "x" * 16),
            ("ci@lx-software.com", "not-an-email", "x" * 16),
            ("ci@lx-software.com", "owner@example.com", "too short"),
        )
        for mail_from, mail_to, secret in cases:
            with self.subTest(mail_from=mail_from, mail_to=mail_to):
                with self.assertRaises(RuntimeError) as caught:
                    self.mod.validate_config(mail_from, mail_to, secret)
                message = str(caught.exception)
                self.assertNotIn(mail_from, message)
                self.assertNotIn(mail_to, message)
                self.assertNotIn(secret, message)

    def test_bindings_restrict_one_sender_and_one_destination(self) -> None:
        secret = "webhook-secret-value"
        bindings = self.mod.worker_bindings(secret, "CI@lx-software.com", "Owner@example.com", "ns-123")
        by_name = {row["name"]: row for row in bindings}
        self.assertEqual(by_name["WEBHOOK_SECRET"]["text"], secret)
        self.assertEqual(by_name["MAIL_FROM"]["text"], "CI@lx-software.com")
        self.assertEqual(by_name["EMAIL"]["destination_address"], "Owner@example.com")
        self.assertEqual(by_name["EMAIL"]["allowed_sender_addresses"], ["CI@lx-software.com"])
        self.assertTrue(self.mod.bindings_are_restricted(bindings))
        dumped = json.dumps(self.mod.summarize_bindings(bindings))
        self.assertNotIn(secret, dumped)
        self.assertNotIn("Owner@example.com", dumped)
        self.assertNotIn("CI@lx-software.com", dumped)
        self.assertNotIn("ns-123", dumped)
        self.assertEqual(by_name["STATE"]["namespace_id"], "ns-123")
        report = "\n".join(self.mod.binding_report(bindings))
        self.assertNotIn(secret, report)
        self.assertIn("EMAIL send_email restricted", report)

    def test_unrestricted_binding_is_rejected(self) -> None:
        bindings = self.mod.worker_bindings("webhook-secret-value", "ci@lx-software.com", "owner@example.com", "ns-123")
        next(row for row in bindings if row["type"] == "send_email").pop("destination_address")
        self.assertFalse(self.mod.bindings_are_restricted(bindings))

    def test_routing_and_verified_destination(self) -> None:
        self.assertTrue(self.mod.routing_ready({"enabled": True, "status": "ready"}))
        self.assertFalse(self.mod.routing_ready({"enabled": True, "status": "misconfigured"}))
        self.assertFalse(self.mod.routing_ready({"enabled": False, "status": "ready"}))
        rows = [
            {"email": "Owner@example.com", "verified": None},
            {"email": "Owner@example.com", "verified": "2026-01-02T03:04:05Z"},
        ]
        self.assertIsNone(self.mod.verified_email(rows[:1], "owner@example.com"))
        self.assertEqual(self.mod.verified_email(rows[1:], "owner@example.com"), "Owner@example.com")
        self.assertIsNone(self.mod.verified_email(rows, "other@example.com"))

    def test_operator_output_has_the_url_and_not_the_secret(self) -> None:
        secret = "webhook-secret-value"
        url = self.mod.worker_url("account-subdomain")
        self.assertEqual(url, "https://workflow-failure-mail.account-subdomain.workers.dev")
        steps = self.mod.operator_steps(url)
        self.assertIn(url, steps)
        self.assertIn("Workflow runs", steps)
        self.assertIn("failed workflows", steps)
        self.assertNotIn(secret, steps)
        leaked = f"Cloudflare PUT failed: 400 {secret} owner@example.com"
        hidden = self.mod.redact(leaked, [secret, "owner@example.com"])
        self.assertNotIn(secret, hidden)
        self.assertNotIn("owner@example.com", hidden)
        self.assertIn("[redacted]", hidden)

    def test_apply_refuses_a_missing_sending_domain_or_an_unconfirmed_secret(self) -> None:
        self.assertTrue(self.mod.sending_ready([{"name": "Lx-software.COM", "enabled": True}], "lx-software.com"))
        self.assertFalse(self.mod.sending_ready([{"name": "lx-software.com", "enabled": False}], "lx-software.com"))
        self.assertFalse(self.mod.sending_ready([{"name": "*.lx-software.com", "enabled": True}], "lx-software.com"))
        self.assertIn("cf-bounce", self.mod.SENDING_REQUIRED)
        self.assertNotIn("@", self.mod.SENDING_REQUIRED)
        self.assertTrue(self.mod.secret_confirmation_required(True, False))
        self.assertFalse(self.mod.secret_confirmation_required(False, False))
        self.assertFalse(self.mod.secret_confirmation_required(True, True))
        self.assertIn("--confirm-secret", self.mod.SECRET_CONFIRM)
        self.assertIsNone(self.mod.namespace_id([{"title": "other", "id": "nope"}], self.mod.KV_TITLE))
        self.assertEqual(
            self.mod.namespace_id([{"title": self.mod.KV_TITLE, "id": "ns-123"}], self.mod.KV_TITLE),
            "ns-123",
        )

    def test_published_module_and_probe_payload(self) -> None:
        source = b"export const ready = true\n"
        raw, content_type = self.mod._multipart(
            [
                ("metadata", "", b"{}", "application/json"),
                ("workflow-failure-mail.mjs", "workflow-failure-mail.mjs", source, "application/javascript+module"),
            ]
        )
        self.assertEqual(
            self.mod.module_bytes(raw, content_type, "workflow-failure-mail.mjs"),
            source,
        )
        self.assertIsNone(self.mod.module_bytes(b'{"result":{}}', "application/json", "workflow-failure-mail.mjs"))
        failure = self.mod.probe_payload("failure")
        self.assertEqual(failure["workflow_run"]["head_repository"]["id"], failure["repository"]["id"])
        self.assertEqual(failure["workflow_run"]["head_repository"]["full_name"], self.mod.PROBE_REPOSITORY)
        self.assertNotIn("webhook-secret-value", json.dumps(failure))

    def test_workers_dev_previews_stay_off(self) -> None:
        self.assertEqual(self.mod.SUBDOMAIN_BODY, {"enabled": True, "previews_enabled": False})
        self.assertEqual(
            self.mod.subdomain_status({"result": {"enabled": True, "previews_enabled": False}}),
            ("enabled", False),
        )
        self.assertEqual(
            self.mod.subdomain_status({"result": {"enabled": True, "previews_enabled": True}}),
            ("enabled", True),
        )
        self.assertEqual(self.mod.subdomain_status({"result": {}}), ("unread", None))

    def test_settings_bindings_accept_either_envelope(self) -> None:
        row = {"name": "EMAIL", "type": "send_email"}
        self.assertEqual(self.mod.settings_bindings({"result": {"bindings": [row]}}), [row])
        self.assertEqual(self.mod.settings_bindings({"result": {"settings": {"bindings": [row]}}}), [row])
        self.assertEqual(self.mod.settings_bindings({"result": {}}), [])

    def test_multipart_names_the_module_and_not_a_secret(self) -> None:
        raw, content_type = self.mod._multipart(
            [
                ("metadata", "", b"{}", "application/json"),
                (
                    "workflow-failure-mail.mjs",
                    "workflow-failure-mail.mjs",
                    b"export {}",
                    "application/javascript+module",
                ),
            ]
        )
        self.assertIn("multipart/form-data; boundary=", content_type)
        self.assertIn(b"workflow-failure-mail.mjs", raw)
        self.assertNotIn(b"webhook-secret", raw)

    def test_worker_source_has_no_mailbox(self) -> None:
        source = WORKER.read_text(encoding="utf-8")
        self.assertIsNone(MAILBOX.search(source))
        self.assertIn("env.WEBHOOK_SECRET", source)
        self.assertIn("startup_failure", source)
        self.assertIn("lx-software.com", source)
        self.assertNotIn("WEBHOOK_SECRET =", source)

    def test_node_suite(self) -> None:
        completed = subprocess.run(
            ["node", "--test", str(NODE_TEST)],
            check=False,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)


if __name__ == "__main__":
    unittest.main()
