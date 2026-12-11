"""Scopes, redaction, and the 10-minute partner-key use mail."""

from __future__ import annotations

import json
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import board_public_api
import board_store
from mail_kit.send import SendResult
from test_board import BoardTestCase, FakeTable


def _capture_key_mail(sent: list, actors: list | None = None):
    def fake_deliver(message, delivery, **_kwargs):
        from mail_kit.build import build_mail

        built = build_mail(message, delivery)
        sent.append(
            {
                "subject": message.subject,
                "text": built.text,
                "to": list(delivery.to),
                "fromMailbox": delivery.from_address,
            }
        )
        if actors is not None:
            actors.append("partner-key")
        return SendResult(True, "", "ses-1", message.catalogue_id, len(delivery.to))

    return fake_deliver


class PathClassTests(unittest.TestCase):
    def test_delegate_scope_opens_three_writes_and_not_approve(self) -> None:
        write_ctx = {"keyId": "k-w", "write": "1"}
        base = "/v1/partner/siutindei/board"
        reject = f"{base}/approvals/a1/reject"
        approve = f"{base}/approvals/a1/approve"
        cancel = f"{base}/tasks/t1/cancel"
        focus = f"{base}/settings/focus"
        full = ["siutindei-board-full"]
        delegated = ["siutindei-board-full", "siutindei-board-delegate"]
        ops_delegated = ["siutindei-board-ops", "siutindei-board-delegate"]
        delegate_only = ["siutindei-board-delegate"]
        with patch.dict("os.environ", {"PUBLIC_API_WRITES_ENABLED": "true"}):
            for path in (reject, approve, cancel, focus, f"{base}/settings", f"{base}/boundaries"):
                self.assertTrue(
                    board_public_api.write_blocked(
                        "POST" if path != f"{base}/settings" and path != f"{base}/boundaries" else "PUT", path
                    )
                )
            self.assertEqual(board_public_api.write_deny_reason("POST", reject, write_ctx, full), "owner_only")
            answer = f"{base}/asks/ask-1/answer"
            self.assertTrue(board_public_api.write_blocked("POST", answer))
            self.assertEqual(board_public_api.write_deny_reason("POST", answer, write_ctx, full), "owner_only")
            self.assertEqual(board_public_api.write_deny_reason("POST", approve, write_ctx, delegated), "owner_only")
            self.assertEqual(
                board_public_api.write_deny_reason("PUT", f"{base}/settings", write_ctx, delegated), "owner_only"
            )
            self.assertEqual(
                board_public_api.write_deny_reason("PUT", f"{base}/boundaries", write_ctx, delegated), "owner_only"
            )
            self.assertEqual(
                board_public_api.write_deny_reason("PUT", f"{base}/tools", write_ctx, delegated), "owner_only"
            )
            self.assertEqual(board_public_api.write_deny_reason("POST", reject, write_ctx, delegate_only), "owner_only")
            self.assertEqual(board_public_api.write_deny_reason("POST", reject, write_ctx, ops_delegated), "owner_only")
            self.assertIsNone(board_public_api.write_deny_reason("POST", reject, write_ctx, delegated))
            self.assertIsNone(board_public_api.write_deny_reason("POST", focus, write_ctx, delegated))
            self.assertEqual(board_public_api.write_deny_reason("POST", focus, write_ctx, full), "owner_only")
            self.assertIsNone(board_public_api.write_deny_reason("POST", cancel, write_ctx, ops_delegated))
            self.assertEqual(
                board_public_api.write_deny_reason("POST", cancel, write_ctx, ["siutindei-board-ops"]), "owner_only"
            )
            self.assertEqual(
                board_public_api.write_deny_reason("POST", reject, {"keyId": "k-r", "write": "0"}, delegated),
                "key_read_only",
            )

    def test_finance_and_ops_and_full(self) -> None:
        self.assertEqual(board_public_api.path_class("/v1/partner/finance"), "finance")
        self.assertEqual(board_public_api.path_class("/v1/partner/siutindei/board"), "siutindei-board-ops")
        self.assertEqual(
            board_public_api.path_class("/v1/partner/siutindei/board/breakers"),
            "siutindei-board-ops",
        )
        self.assertEqual(
            board_public_api.path_class("/v1/partner/siutindei/board/mail"),
            "siutindei-board-full",
        )
        self.assertEqual(
            board_public_api.path_class("/v1/partner/lx-software/linkedin/posts"),
            "lxsoftware-linkedin",
        )
        self.assertEqual(
            board_public_api.path_class("/v1/partner/lx-software/linkedin/posts/li_abc"),
            "lxsoftware-linkedin",
        )
        self.assertIsNone(board_public_api.path_class("/v1/partner/lx-software/linkedin/posts/li_abc/approve"))
        self.assertIsNone(board_public_api.path_class("/v1/partner/lx-software/linkedin/posts/li_abc/image"))

    def test_full_scope_covers_ops(self) -> None:
        self.assertTrue(board_public_api.path_allowed("/v1/partner/siutindei/board/staff", ["siutindei-board-full"]))
        self.assertFalse(board_public_api.path_allowed("/v1/partner/siutindei/board/mail", ["siutindei-board-ops"]))
        self.assertFalse(board_public_api.path_allowed("/v1/partner/siutindei/board", ["finance"]))
        self.assertTrue(
            board_public_api.path_allowed("/v1/partner/lx-software/linkedin/posts", ["lxsoftware-linkedin"])
        )
        self.assertFalse(
            board_public_api.path_allowed("/v1/partner/lx-software/linkedin/posts", ["finance", "siutindei-board-full"])
        )
        self.assertTrue(
            board_public_api.path_allowed("/v1/partner/lx-software/linkedin/posts/li_abc", ["lxsoftware-linkedin"])
        )

    def test_write_allowed_matrix(self) -> None:
        write_ctx = {"keyId": "k-w", "write": "1"}
        read_ctx = {"keyId": "k-r", "write": "0"}
        ops = ["siutindei-board-ops"]
        full = ["siutindei-board-full"]
        full_pii = ["siutindei-board-full", "siutindei-pii"]
        with patch.dict("os.environ", {"PUBLIC_API_WRITES_ENABLED": "true"}):
            self.assertIsNone(
                board_public_api.write_deny_reason("POST", "/v1/partner/siutindei/board/tasks", write_ctx, ops)
            )
            linkedin = ["lxsoftware-linkedin"]
            posts = "/v1/partner/lx-software/linkedin/posts"
            # write_blocked fail-closes every non-board path. LinkedIn copy is
            # allowed beside that list, not by editing it.
            self.assertTrue(board_public_api.write_blocked("POST", posts))
            self.assertTrue(board_public_api.write_blocked("DELETE", posts + "/li_abc"))
            content_item = board_public_api.PUBLIC_BOARD_PREFIX + "/content/c1"
            self.assertTrue(board_public_api.write_blocked("POST", content_item + "/delete-post"))
            self.assertFalse(board_public_api.write_blocked("PUT", content_item))
            self.assertFalse(board_public_api.write_blocked("DELETE", content_item))
            self.assertIsNone(board_public_api.write_deny_reason("DELETE", content_item, write_ctx, full))
            self.assertEqual(board_public_api.write_deny_reason("DELETE", content_item, write_ctx, ops), "scope")
            self.assertEqual(
                board_public_api.write_deny_reason("DELETE", content_item, read_ctx, full), "key_read_only"
            )
            self.assertIsNone(board_public_api.write_deny_reason("POST", posts, write_ctx, linkedin))
            self.assertIsNone(board_public_api.write_deny_reason("PUT", posts + "/li_abc", write_ctx, linkedin))
            self.assertIsNone(board_public_api.write_deny_reason("DELETE", posts + "/li_abc", write_ctx, linkedin))
            self.assertEqual(
                board_public_api.write_deny_reason("POST", posts, read_ctx, linkedin),
                "key_read_only",
            )
            self.assertEqual(
                board_public_api.write_deny_reason("POST", posts, write_ctx, ops),
                "scope",
            )
            self.assertEqual(
                board_public_api.write_deny_reason("POST", posts + "/li_abc/approve", write_ctx, linkedin),
                "not_allowlisted",
            )
            self.assertEqual(
                board_public_api.write_deny_reason("POST", "/v1/partner/siutindei/board/tasks", read_ctx, ops),
                "key_read_only",
            )
            self.assertEqual(
                board_public_api.write_deny_reason("PUT", "/v1/partner/siutindei/board/charter", write_ctx, ops),
                "scope",
            )
            self.assertTrue(
                board_public_api.write_allowed("PUT", "/v1/partner/siutindei/board/charter", write_ctx, full)
            )
            self.assertEqual(
                board_public_api.write_deny_reason(
                    "POST",
                    "/v1/partner/siutindei/board/approvals/a1/approve",
                    write_ctx,
                    full,
                ),
                "owner_only",
            )
            self.assertEqual(
                board_public_api.write_deny_reason("POST", "/v1/partner/siutindei/board/code/promote", write_ctx, full),
                "owner_only",
            )
            self.assertEqual(
                board_public_api.write_deny_reason(
                    "POST", "/v1/partner/siutindei/board/code/sync-staging", write_ctx, full
                ),
                "owner_only",
            )
            self.assertEqual(
                board_public_api.write_deny_reason(
                    "POST", "/v1/partner/siutindei/board/catalog/preview", write_ctx, full
                ),
                "owner_only",
            )
            self.assertEqual(
                board_public_api.write_deny_reason(
                    "POST", "/v1/partner/siutindei/board/catalog/import", write_ctx, full
                ),
                "owner_only",
            )
            self.assertEqual(
                board_public_api.write_deny_reason("POST", "/v1/partner/siutindei/board/catalog/skip", write_ctx, full),
                "owner_only",
            )
            self.assertEqual(
                board_public_api.write_deny_reason(
                    "POST", "/v1/partner/siutindei/board/catalog/requeue", write_ctx, full
                ),
                "owner_only",
            )
            self.assertEqual(
                board_public_api.write_deny_reason(
                    "POST", "/v1/partner/siutindei/board/catalog/reimport", write_ctx, full
                ),
                "owner_only",
            )
            self.assertEqual(
                board_public_api.write_deny_reason(
                    "POST", "/v1/partner/siutindei/board/catalog/bulk/lcsd/preview", write_ctx, full
                ),
                "owner_only",
            )
            self.assertEqual(
                board_public_api.write_deny_reason(
                    "POST", "/v1/partner/siutindei/board/catalog/bulk/lcsd/import", write_ctx, full
                ),
                "owner_only",
            )
            self.assertEqual(
                board_public_api.write_deny_reason(
                    "POST",
                    "/v1/partner/siutindei/board/catalog/candidates/c1/approve",
                    write_ctx,
                    full,
                ),
                "owner_only",
            )
            self.assertEqual(
                board_public_api.write_deny_reason(
                    "POST",
                    "/v1/partner/siutindei/board/catalog/candidates/bulk",
                    write_ctx,
                    full,
                ),
                "owner_only",
            )
            self.assertEqual(
                board_public_api.write_deny_reason(
                    "POST", "/v1/partner/siutindei/board/catalog/discovery/run", write_ctx, full
                ),
                "owner_only",
            )
            self.assertEqual(
                board_public_api.write_deny_reason(
                    "POST",
                    "/v1/partner/siutindei/board/ramp/mail_reply/promote",
                    write_ctx,
                    ops,
                ),
                "owner_only",
            )
            self.assertEqual(
                board_public_api.write_deny_reason(
                    "POST",
                    "/v1/partner/siutindei/board/ramp/mail_reply/pause",
                    write_ctx,
                    ops,
                ),
                "owner_only",
            )
            self.assertEqual(
                board_public_api.write_deny_reason("PUT", "/v1/partner/siutindei/board/tools", write_ctx, ops),
                "owner_only",
            )
            self.assertEqual(
                board_public_api.write_deny_reason(
                    "PUT",
                    "/v1/partner/siutindei/board/settings",
                    write_ctx,
                    full,
                ),
                "owner_only",
            )
            self.assertEqual(
                board_public_api.write_deny_reason(
                    "PUT",
                    "/v1/partner/siutindei/board/boundaries",
                    write_ctx,
                    full,
                ),
                "owner_only",
            )
            self.assertEqual(
                board_public_api.write_deny_reason("POST", "/v1/partner/siutindei/board/staff/tick", write_ctx, ops),
                "owner_only",
            )
            self.assertEqual(
                board_public_api.write_deny_reason("DELETE", "/v1/partner/siutindei/board/chat/ceo", write_ctx, full),
                "owner_only",
            )
            self.assertEqual(
                board_public_api.write_deny_reason(
                    "POST",
                    "/v1/partner/siutindei/board/meetings/m1/cancel",
                    write_ctx,
                    full,
                ),
                "owner_only",
            )
            self.assertEqual(
                board_public_api.write_deny_reason(
                    "POST",
                    "/v1/partner/siutindei/board/tasks/t1/cancel",
                    write_ctx,
                    ops,
                ),
                "owner_only",
            )
            self.assertEqual(
                board_public_api.write_deny_reason(
                    "POST", "/v1/partner/siutindei/board/mail/selftest", write_ctx, full
                ),
                "owner_only",
            )
            self.assertEqual(
                board_public_api.write_deny_reason("PUT", "/v1/partner/finance", write_ctx, ["finance"]),
                "finance_read_only",
            )
            self.assertEqual(
                board_public_api.write_deny_reason(
                    "PUT",
                    "/v1/partner/siutindei/board/prospects/p1",
                    write_ctx,
                    full,
                ),
                "scope",
            )
            self.assertTrue(
                board_public_api.write_allowed(
                    "PUT",
                    "/v1/partner/siutindei/board/prospects/p1",
                    write_ctx,
                    full_pii,
                )
            )
            self.assertFalse(board_public_api.key_context_allows_write({"allowWrite": True}))
            self.assertTrue(board_public_api.key_context_allows_write({"write": "1"}))
        with patch.dict("os.environ", {"PUBLIC_API_WRITES_ENABLED": "false"}):
            self.assertEqual(
                board_public_api.write_deny_reason("POST", "/v1/partner/siutindei/board/tasks", write_ctx, ops),
                "writes_disabled",
            )

    def test_contact_heavy_heads_need_pii_on_top_of_full(self) -> None:
        for path in (
            "/v1/partner/siutindei/board/prospects",
            "/v1/partner/siutindei/board/outreach/stats",
            "/v1/partner/siutindei/board/outreach/identity",
            "/v1/partner/siutindei/board/receivables",
        ):
            self.assertFalse(board_public_api.path_allowed(path, ["siutindei-board-full"]))
            self.assertFalse(board_public_api.path_allowed(path, ["siutindei-pii"]))
            self.assertTrue(board_public_api.path_allowed(path, ["siutindei-board-full", "siutindei-pii"]))
        self.assertTrue(board_public_api.path_allowed("/v1/partner/siutindei/board/mail", ["siutindei-board-full"]))


class RedactAndNotifyTests(BoardTestCase):
    def test_overview_strips_allow_list_without_pii(self) -> None:
        settings = board_store.load_settings(self.table)
        settings["tools"]["allowList"] = ["owner@example.com"]
        settings["review"]["digestTo"] = "owner@example.com"
        board_store.save_settings(self.table, settings)
        response = {
            "statusCode": 200,
            "body": json.dumps(
                {
                    "settings": {
                        "tools": {"allowList": ["owner@example.com"]},
                        "review": {"digestTo": "owner@example.com"},
                    }
                }
            ),
        }
        redacted = board_public_api.redact_board_response(
            "/v1/partner/siutindei/board", response, ["siutindei-board-ops"]
        )
        body = json.loads(redacted["body"])
        self.assertEqual(body["settings"]["tools"]["allowList"], [])
        self.assertEqual(body["settings"]["review"]["digestTo"], "")

    def test_creative_url_stripped_without_assets(self) -> None:
        response = {
            "statusCode": 200,
            "body": json.dumps({"url": "https://signed", "dataUrl": "data:image/png;base64,YQ==", "key": "k"}),
        }
        redacted = board_public_api.redact_board_response(
            "/v1/partner/siutindei/board/content/abc/creative/0",
            response,
            ["siutindei-board-full"],
        )
        self.assertEqual(json.loads(redacted["body"]), {"key": "k"})
        kept = board_public_api.redact_board_response(
            "/v1/partner/siutindei/board/content/abc/creative/0",
            response,
            ["siutindei-board-full", "siutindei-assets"],
        )
        self.assertEqual(json.loads(kept["body"])["dataUrl"], "data:image/png;base64,YQ==")

    def test_settings_put_response_strips_allow_list_without_pii(self) -> None:
        response = {
            "statusCode": 200,
            "body": json.dumps(
                {
                    "settings": {
                        "tools": {"allowList": ["owner@example.com"]},
                        "review": {"digestTo": "owner@example.com"},
                    }
                }
            ),
        }
        redacted = board_public_api.redact_board_response(
            "/v1/partner/siutindei/board/settings", response, ["siutindei-board-full"]
        )
        body = json.loads(redacted["body"])
        self.assertEqual(body["settings"]["tools"]["allowList"], [])
        self.assertEqual(body["settings"]["review"]["digestTo"], "")

    def test_tools_config_allow_list_stripped_without_pii(self) -> None:
        response = {
            "statusCode": 200,
            "body": json.dumps({"config": {"allowList": ["owner@example.com", "+85291234567"]}}),
        }
        redacted = board_public_api.redact_board_response(
            "/v1/partner/siutindei/board/tools", response, ["siutindei-board-ops"]
        )
        self.assertEqual(json.loads(redacted["body"])["config"]["allowList"], [])
        kept = board_public_api.redact_board_response(
            "/v1/partner/siutindei/board/tools",
            response,
            ["siutindei-board-ops", "siutindei-pii"],
        )
        self.assertEqual(
            json.loads(kept["body"])["config"]["allowList"],
            ["owner@example.com", "+85291234567"],
        )

    def test_one_partner_key_sends_one_mail_across_paths(self) -> None:
        settings = board_store.load_settings(self.table)
        settings["review"]["digestTo"] = "owner@example.com"
        board_store.save_settings(self.table, settings)
        sent: list[dict] = []
        actors: list[str] = []

        event = {
            "requestContext": {
                "http": {"sourceIp": "203.0.113.9", "userAgent": "test"},
                "requestId": "req-w1",
            },
            "headers": {},
        }
        other = {
            "requestContext": {
                "http": {"sourceIp": "203.0.113.10", "userAgent": "test"},
                "requestId": "req-w2",
            },
            "headers": {},
        }
        key_ctx = {
            "keyId": "k-w",
            "label": "w",
            "scopes": "siutindei-board-ops",
            "write": "1",
        }
        with (
            patch("board_mail.sending_enabled", lambda: True),
            patch("mail_outbound.deliver", _capture_key_mail(sent, actors)),
        ):
            board_public_api.notify_key_use(
                event,
                key_ctx=key_ctx,
                path="/v1/partner/siutindei/board/tasks",
                method="POST",
                kind="write",
            )
            board_public_api.notify_key_use(
                other,
                key_ctx=key_ctx,
                path="/v1/partner/finance",
                method="GET",
            )
            board_public_api.notify_key_use(
                event,
                key_ctx={"keyId": "k-other", "label": "o", "scopes": "finance"},
                path="/v1/partner/finance",
                method="GET",
            )
        self.assertEqual(len(sent), 3)
        self.assertEqual(actors, ["partner-key", "partner-key", "partner-key"])
        self.assertEqual(sent[0]["subject"], "[LX Software] Security: partner key write")
        self.assertIn("A partner key was used (write).", sent[0]["text"])
        self.assertIn("A partner key was used (allowed).", sent[1]["text"])
        self.assertIn("product: lx-software\n", sent[0]["text"])
        self.assertNotIn("public api", sent[0]["text"].lower())
        self.assertNotIn("lxpk_", sent[0]["text"])

    def test_notify_coalesces_same_key_within_10_minutes(self) -> None:
        settings = board_store.load_settings(self.table)
        settings["review"]["digestTo"] = "owner@example.com"
        board_store.save_settings(self.table, settings)
        sent: list[dict] = []

        event = {
            "requestContext": {
                "http": {"sourceIp": "203.0.113.9", "userAgent": "test"},
                "requestId": "req-n1",
            },
            "headers": {},
        }
        key_ctx = {"keyId": "k-n", "label": "n", "scopes": "finance"}
        with (
            patch("board_mail.sending_enabled", lambda: True),
            patch("mail_outbound.deliver", _capture_key_mail(sent)),
        ):
            board_public_api.notify_key_use(event, key_ctx=key_ctx, path="/v1/partner/finance", method="GET")
            board_public_api.notify_key_use(event, key_ctx=key_ctx, path="/v1/partner/finance", method="GET")
            board_public_api.notify_key_use(
                event, key_ctx=key_ctx, path="/v1/partner/finance", method="POST", kind="write"
            )
            board_public_api.notify_key_use(
                event, key_ctx=key_ctx, path="/v1/partner/finance", method="POST", kind="write"
            )
            board_public_api.notify_key_use(
                event,
                key_ctx=key_ctx,
                path="/v1/partner/finance",
                method="POST",
                kind="denied",
                reason="revoked",
            )
        self.assertEqual(len(sent), 3)
        self.assertIn("A partner key was used (write).", sent[1]["text"])
        self.assertIn("A partner key was used (denied).", sent[2]["text"])
        self.assertEqual(sent[0]["to"], ["owner@example.com"])
        self.assertEqual(sent[0]["fromMailbox"], "security@lx-software.com")
        self.assertEqual(sent[0]["subject"], "[LX Software] Security: partner key allowed")

    def test_denied_notify_keeps_empty_method(self) -> None:
        settings = board_store.load_settings(self.table)
        settings["review"]["digestTo"] = "owner@example.com"
        board_store.save_settings(self.table, settings)
        sent: list[dict] = []

        with (
            patch("board_mail.sending_enabled", lambda: True),
            patch("mail_outbound.deliver", _capture_key_mail(sent)),
        ):
            board_public_api.handle_internal_notify(
                {
                    "keyId": "k-deny",
                    "label": "d",
                    "scopes": ["finance"],
                    "kind": "denied",
                    "reason": "revoked",
                    "sourceIp": "203.0.113.9",
                    "path": "",
                    "pathClass": "denied",
                    "method": "",
                    "product": "findingalpha\nextra",
                    "requestContext": {
                        "requestId": "req-d1",
                        "http": {"sourceIp": "203.0.113.9"},
                    },
                }
            )
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0]["subject"], "[Finding Alpha] Security: partner key denied")
        self.assertIn("A partner key was used (denied).", sent[0]["text"])
        self.assertIn("product: findingalpha extra\n", sent[0]["text"])
        self.assertIn("method: \n", sent[0]["text"])
        self.assertNotIn("method: GET", sent[0]["text"])

    def test_claim_slot_uses_fake_table_condition(self) -> None:
        table = FakeTable()
        now = datetime(2026, 9, 13, 4, 0, tzinfo=timezone.utc)
        self.assertTrue(
            board_public_api.try_claim_notify_slot(
                table, key_id="k1", path_cls="allowed:finance", source_ip="1.1.1.1", now=now
            )
        )
        self.assertFalse(
            board_public_api.try_claim_notify_slot(
                table, key_id="k1", path_cls="write:board", source_ip="9.9.9.9", now=now
            )
        )
        self.assertTrue(
            board_public_api.try_claim_notify_slot(
                table, key_id="k1", path_cls="write:board", source_ip="9.9.9.9", now=now, kind="write"
            )
        )
        self.assertFalse(
            board_public_api.try_claim_notify_slot(
                table, key_id="k1", path_cls="write:board", source_ip="9.9.9.9", now=now, kind="write"
            )
        )
        self.assertTrue(
            board_public_api.try_claim_notify_slot(
                table, key_id="k1", path_cls="denied:revoked", source_ip="9.9.9.9", now=now, kind="denied"
            )
        )
        self.assertTrue(
            board_public_api.try_claim_notify_slot(
                table,
                key_id="k1",
                path_cls="allowed:partner",
                source_ip="1.1.1.1",
                now=now,
                product="findingalpha",
            )
        )
        self.assertTrue(
            board_public_api.try_claim_notify_slot(
                table, key_id="k2", path_cls="allowed:finance", source_ip="1.1.1.1", now=now
            )
        )
        row = table.get_item(
            Key={
                "pk": f"BOARD#{board_public_api.BOARD_KEY}#publicapi#notify",
                "sk": "lx-software#allowed#k1",
            }
        )["Item"]
        other = table.get_item(
            Key={
                "pk": f"BOARD#{board_public_api.BOARD_KEY}#publicapi#notify",
                "sk": "findingalpha#allowed#k1",
            }
        )["Item"]
        self.assertEqual(other["pathClass"], "allowed:partner")
        self.assertEqual(row["expiresAt"], int(now.timestamp()) + 86400)
        almost = now + timedelta(minutes=10) - timedelta(seconds=1)
        self.assertFalse(
            board_public_api.try_claim_notify_slot(
                table, key_id="k1", path_cls="allowed:finance", source_ip="1.1.1.1", now=almost
            )
        )
        opened = now + timedelta(minutes=10)
        self.assertTrue(
            board_public_api.try_claim_notify_slot(
                table, key_id="k1", path_cls="allowed:finance", source_ip="1.1.1.1", now=opened
            )
        )
