"""Unit tests for Executive Board triage and reply policy (WP3)."""

from __future__ import annotations

import os
import unittest
from datetime import datetime, timezone
from typing import Any
from unittest.mock import patch

import board_async
import board_budget
import board_hk
import board_mail
import board_meta_triage
import board_policy
import board_staff
import board_store
import board_templates
import board_tools
import board_triage
from contract_constants import BOARD_KEY
from test_board import BoardTestCase
from test_board_mail import build_mail


def _enable_staff(table: Any) -> dict[str, Any]:
    settings = board_store.load_settings(table)
    settings["staff"] = board_store.normalize_staff_config({**(settings.get("staff") or {}), "enabled": True})
    settings["tools"]["globalMode"] = "act"
    return board_store.save_settings(table, settings)


class FakeCompletion:
    def __init__(self, text: str) -> None:
        self.text = text
        self.model = "test"
        self.usage = {"cost": 0.0, "promptTokens": 1, "completionTokens": 1}
        self.tool_calls: list[Any] = []


class TriageTests(BoardTestCase):
    def setUp(self) -> None:
        super().setUp()
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        os.environ.pop("ASSETS_BUCKET_NAME", None)
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))
        _enable_staff(self.table)
        patcher = patch.object(board_async, "invoke_async", side_effect=lambda payload, fallback=None: None)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_keyword_escalation_both_scripts(self) -> None:
        en = board_triage.classify_text(self.table, board_store.load_settings(self.table), "my son was injured yesterday", channel="mail")
        self.assertTrue(en["escalate"])
        zh = board_triage.classify_text(self.table, board_store.load_settings(self.table), "小朋友受傷了", channel="mail")
        self.assertTrue(zh["escalate"])

    def test_gmail_parent_not_matched_to_gmail_prospect(self) -> None:
        board_prospects = __import__("board_prospects")
        row, _ = board_prospects.upsert(
            self.table, name="Provider", type="provider", website="https://studio.example", email="hello@gmail.com"
        )
        self.assertIsNone(board_store.get_prospect_by_dedupe(self.table, "gmail.com"))
        found = board_triage._prospect_for_sender(self.table, "some.parent@gmail.com")
        self.assertIsNone(found)
        exact = board_triage._prospect_for_sender(self.table, "hello@gmail.com")
        self.assertEqual((exact or {}).get("prospectId"), row["prospectId"])

    def test_classifier_receives_masked_phone_and_email(self) -> None:
        settings = board_store.load_settings(self.table)
        captured: list[str] = []

        def capture(**kwargs: Any) -> FakeCompletion:
            user = kwargs["messages"][1]["content"]
            captured.append(user)
            return FakeCompletion('{"audience":"parent","intent":"question","escalate":false,"reason":""}')

        with patch.object(board_budget, "board_completion", side_effect=capture):
            board_triage.classify_text(
                self.table,
                settings,
                "Call me on +852 9123 4567 or write wendy@example.com",
                channel="mail",
            )
        self.assertTrue(captured)
        blob = captured[0]
        self.assertNotIn("91234567", blob.replace(" ", ""))
        self.assertNotIn("wendy@example.com", blob)
        self.assertTrue("phone#" in blob or "contact#" in blob)

    def test_prospect_domain_routes_to_provider_success(self) -> None:
        board_store.put_prospect(self.table, {"prospectId": "p1", "type": "provider", "stage": "qualified"})
        board_store.put_prospect_key(self.table, "studio.example", "p1")
        settings = board_store.load_settings(self.table)
        with patch.object(board_budget, "board_completion", return_value=FakeCompletion('{"audience":"provider","intent":"question","escalate":false,"reason":""}')):
            classified = board_triage.classify_text(self.table, settings, "can we list our classes?", channel="mail", sender="info@studio.example")
        self.assertEqual(classified["audience"], "provider")

    def test_model_classification_cached(self) -> None:
        settings = board_store.load_settings(self.table)
        fake = FakeCompletion('{"audience":"parent","intent":"booking","escalate":false,"reason":""}')
        with patch("board_budget.board_completion", return_value=fake) as mocked:
            first = board_triage.classify_text(self.table, settings, "any Saturday swim in Sha Tin?", channel="mail")
            second = board_triage.classify_text(self.table, settings, "any Saturday swim in Sha Tin?", channel="mail")
        self.assertEqual(first["audience"], "parent")
        self.assertEqual(second["intent"], "booking")
        self.assertEqual(mocked.call_count, 1)

    def test_one_task_per_thread_appends_new_message(self) -> None:
        with patch("board_budget.board_completion", return_value=FakeCompletion('{"audience":"parent","intent":"question","escalate":false,"reason":""}')):
            first = board_mail.ingest_bytes(self.table, build_mail(text="Is there swimming in Sha Tin?", message_id="<one@test>"))
            second = board_mail.ingest_bytes(
                self.table,
                build_mail(text="Also Saturday morning?", message_id="<two@test>", in_reply_to="<one@test>", references="<one@test>"),
            )
        self.assertEqual(first["threadId"], second["threadId"])
        tasks = [t for status in ("queued", "running") for t in board_store.list_tasks(self.table, status)]
        self.assertEqual(len({t["taskId"] for t in tasks}), 1)
        task = tasks[0]
        pad = board_staff._blob_get(task.get("scratchpadKey") or f"board/{BOARD_KEY}/staff/{task['taskId']}/scratchpad.md").decode()
        self.assertIn("NEW MESSAGE", pad)

    def test_injury_is_needs_owner_and_sends_ack(self) -> None:
        seen: list[dict[str, Any]] = []

        def capture(payload: dict[str, Any], *, fallback: Any = None) -> None:
            seen.append(payload)

        with patch.object(board_async, "invoke_async", side_effect=capture):
            board_mail.ingest_bytes(self.table, build_mail(text="my son was injured at class", message_id="<inj@test>"))
        tasks = board_store.list_tasks(self.table, "needs_owner")
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0]["assignee"], "support")
        self.assertTrue(
            any(
                p.get("internal") == "board_triage_ack"
                and p.get("boardKey") == BOARD_KEY
                and p.get("op") == "mail_reply"
                and (p.get("args") or {}).get("templateId") == "ack_escalation"
                for p in seen
            )
        )

    def test_bulk_headers_skip_triage(self) -> None:
        board_mail.ingest_bytes(
            self.table,
            build_mail(text="newsletter", headers={"Auto-Submitted": "auto-generated", "List-Unsubscribe": "<mailto:u@x>"}, message_id="<bulk@test>"),
        )
        self.assertEqual(board_store.list_tasks(self.table, "queued"), [])
        self.assertEqual(board_store.list_tasks(self.table, "needs_owner"), [])

    def test_review_detection_dedupe(self) -> None:
        settings = board_store.load_settings(self.table)
        reviews = [{"reviewId": "r1", "store": "apple", "rating": 2, "text": "app crashed"}]
        first = board_triage.on_store_reviews(self.table, settings, reviews)
        second = board_triage.on_store_reviews(self.table, settings, reviews)
        self.assertEqual(len(first), 1)
        self.assertEqual(first[0]["taskId"], second[0]["taskId"])


class PolicyTests(BoardTestCase):
    def setUp(self) -> None:
        super().setUp()
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))
        _enable_staff(self.table)
        patcher = patch.object(board_async, "invoke_async", side_effect=lambda payload, fallback=None: None)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_forbidden_promise_becomes_approval(self) -> None:
        settings = board_store.load_settings(self.table)
        ctx = board_tools.ToolContext(table=self.table, settings=settings, persona_id="coo", display_name="COO")
        reason = board_policy.check_reply(
            settings,
            ctx,
            board_tools.REGISTRY["mail_reply"],
            {"threadId": "t", "body": "We guarantee a refund of $50", "reason": "x"},
            {},
        )
        self.assertIn("refund", reason or "")

    def test_missing_sensitive_template(self) -> None:
        settings = board_store.load_settings(self.table)
        ctx = board_tools.ToolContext(table=self.table, settings=settings, persona_id="coo", display_name="COO")
        reason = board_policy.check_reply(
            settings,
            ctx,
            board_tools.REGISTRY["mail_reply"],
            {"threadId": "t", "body": "About your card", "reason": "x"},
            {"intent": "payment_dispute"},
        )
        self.assertIn("template", reason or "")

    def test_per_thread_cap(self) -> None:
        settings = board_store.load_settings(self.table)
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        thread = {"threadId": "t", "repliesToday": 3, "repliesDate": today}
        ctx = board_tools.ToolContext(table=self.table, settings=settings, persona_id="coo", display_name="COO")
        reason = board_policy.check_reply(
            settings,
            ctx,
            board_tools.REGISTRY["mail_reply"],
            {"threadId": "t", "body": "hello again", "reason": "x"},
            thread,
        )
        self.assertIn("daily reply limit", reason or "")

    def test_quiet_hours_hold_not_approval(self) -> None:
        settings = board_store.load_settings(self.table)
        settings["boundaries"]["holds"]["inbound_reply"] = 0
        settings["tools"]["allowList"] = ["wendy.chan@gmail.com"]
        settings = board_store.save_settings(self.table, settings)
        board_store.put_mail_thread(
            self.table,
            {
                "threadId": "th-q",
                "subject": "hi",
                "mailbox": "hello@siutindei.com",
                "lastFrom": "wendy.chan@gmail.com",
                "participants": ["wendy.chan@gmail.com"],
            },
        )
        board_store.put_mail_message(
            self.table,
            {
                "threadId": "th-q",
                "receivedAt": "2026-09-10T10:00:00Z",
                "messageId": "m-q1",
                "direction": "in",
                "from": {"address": "wendy.chan@gmail.com"},
                "to": ["hello@siutindei.com"],
                "subject": "hi",
                "text": "hi",
            },
        )
        frozen = datetime(2026, 9, 10, 15, 0, tzinfo=timezone.utc)  # 23:00 HKT
        ctx = board_tools.ToolContext(table=self.table, settings=settings, persona_id="coo", display_name="COO", actor="persona")
        with patch("board_policy.datetime") as pdt, patch("board_holds.datetime") as hdt:
            pdt.now.return_value = frozen
            pdt.side_effect = lambda *a, **k: datetime(*a, **k)
            hdt.now.return_value = frozen
            hdt.side_effect = lambda *a, **k: datetime(*a, **k)
            outcome = board_tools.execute_call(
                ctx,
                board_tools.REGISTRY["mail_reply"],
                {"threadId": "th-q", "body": "Thanks for writing.", "reason": "reply"},
            )
        self.assertEqual(outcome.status, "held")
        holds = board_store.list_holds(self.table, "scheduled")
        self.assertEqual(len(holds), 1)
        self.assertTrue(holds[0]["executeAt"].startswith("2026-09-11T00:00:00"))

    def test_archive_reason_skip_list(self) -> None:
        self.assertEqual(
            board_triage.archive_reason({}, {"from": {"address": "noreply@example.com"}}),
            "no-action sender noreply",
        )
        self.assertEqual(
            board_triage.archive_reason({"subject": "Report Domain: siutindei.com"}, {"from": {"address": "dmarc@amazon.com"}}),
            "no-action sender dmarc",
        )
        self.assertEqual(
            board_triage.archive_reason({}, {"from": {"address": "parent@example.com"}, "text": "report-type=dmarc"}),
            "dmarc/ses report",
        )
        self.assertEqual(board_triage.archive_reason({}, {"from": {"address": "parent@example.com"}, "text": "hello"}), "")
        self.assertEqual(
            board_triage.archive_reason(
                {"subject": "How do I set up DMARC for siutindei.com?"},
                {"from": {"address": "parent@example.com"}, "text": "please advise"},
            ),
            "",
        )
        self.assertEqual(
            board_triage.archive_reason(
                {"subject": "Report Domain: siutindei.com"},
                {"from": {"address": "reporter@example.com"}},
            ),
            "dmarc/ses report",
        )
        self.assertEqual(
            board_triage.archive_reason({}, {"from": {"address": "complaints@partner.example"}}),
            "no-action sender complaints",
        )
        self.assertEqual(
            board_triage.archive_reason(
                {"mailbox": "dmarc@siutindei.com", "subject": "Weekly aggregate"},
                {"from": {"address": "reports@dmarc.yahoo.com"}},
            ),
            "no-action mailbox dmarc",
        )
        self.assertEqual(
            board_triage.archive_reason(
                {"subject": "Hello"},
                {"from": {"address": "parent@example.com"}, "to": ["dmarc@siutindei.com"]},
            ),
            "no-action mailbox dmarc",
        )
        self.assertEqual(
            board_triage.archive_reason(
                {"mailbox": "hello@siutindei.com", "subject": "Hello"},
                {
                    "from": {"address": "parent@example.com"},
                    "to": ["hello@siutindei.com"],
                    "cc": ["notifications@their-school.edu"],
                },
            ),
            "",
        )

    def test_reply_language_matches_the_message(self) -> None:
        self.assertEqual(board_hk.reply_language("Hi, is Saturday swimming still on?"), "English")
        self.assertEqual(board_hk.reply_language("\U0001f44d"), "English")
        self.assertEqual(board_hk.reply_language(""), "English")
        self.assertEqual(board_hk.reply_language("\u4f60\u597d\uff0c\u661f\u671f\u516d\u6e38\u6cf3\u73ed\u9084\u6709\u4f4d\u55ce\uff1f"), "Traditional Chinese")
        self.assertEqual(board_hk.reply_language("\u4f60\u597d\uff0c\u661f\u671f\u516d\u6e38\u6cf3\u73ed\u8fd8\u6709\u4f4d\u5417\uff1f"), "Simplified Chinese")
        self.assertEqual(board_hk.reply_language("\u8acb\u554f Sha Tin \u5605 swimming class \u5e7e\u6642\u958b\u59cb\uff1f"), "Traditional Chinese")
        self.assertEqual(board_hk.reply_language("\u6211\u60f3book Saturday\u5605trial class"), "Traditional Chinese")
        self.assertEqual(board_hk.reply_language("Hi \u60f3\u554f\u4e0b\u6709\u5187 weekend class"), "Traditional Chinese")
        self.assertEqual(board_hk.reply_language("\u6c99\u7530\u516c\u5712\u9644\u8fd1\u6709\u5187\u6e38\u6cf3\u73ed\uff1f\u6211\u4f4f\u55ba\u677e\u5c71"), "Traditional Chinese")
        self.assertEqual(board_hk.reply_language("\u7687\u540e\u91cc\u96f2"), "Traditional Chinese")
        self.assertEqual(board_hk.reply_language("book class \u35ce\u35ce\u35ce"), "Traditional Chinese")
        quoted = "\u4f60\u597d\n\nOn Mon, 1 Dec 2026 at 10:00, Ada wrote:\n> The class is full"
        self.assertEqual(board_hk.reply_language(quoted), "Traditional Chinese")
        self.assertEqual(board_hk.reply_language("\u4f60\u597d\n\nSent from my iPhone"), "Traditional Chinese")

    def test_mail_and_review_briefs_name_the_reply_language(self) -> None:
        classified = {"audience": "parent", "intent": "question"}
        english = board_triage.render_event_brief(
            "meta", {"channel": "instagram"}, {"channel": "instagram", "text": "Hi, is Saturday swimming still on?"}, classified
        )
        self.assertIn("Write the reply in English.", english)
        self.assertIn("instagram", english)
        mail = board_triage.render_event_brief("mail", {"subject": "Hello", "snippet": "\u4f60\u597d\uff0c\u9084\u6709\u4f4d\u55ce\uff1f"}, {}, classified)
        self.assertIn("Write the reply in Traditional Chinese.", mail)
        self.assertIn(board_staff.MAIL_ARCHIVE_FINISH_PREFIX, mail)
        review = board_triage.render_event_brief("review", {"title": "\u6e38\u6cf3\u73ed\u5f88\u597d", "rating": 5}, {}, classified)
        self.assertIn("Write the reply in Traditional Chinese.", review)
        quoted = "\u4f60\u597d\n\nSent from my iPhone\nOn Mon, Ada wrote:\n> Hello there"
        mailed = board_triage.render_event_brief("mail", {"subject": "Re: class"}, {"text": quoted}, classified)
        self.assertIn("Write the reply in Traditional Chinese.", mailed)

    def test_a_later_message_updates_the_reply_language(self) -> None:
        os.environ.pop("ASSETS_BUCKET_NAME", None)
        settings = board_store.load_settings(self.table)
        classified = {"audience": "parent", "intent": "question"}
        reply_args = {"threadId": "th-lang", "message": "", "reason": "escalation acknowledgement"}
        first = board_triage._open_or_append(
            self.table,
            settings,
            kind="meta",
            event_id="th-lang",
            assignee="community-manager",
            brief=board_triage.render_event_brief("meta", {"channel": "instagram"}, {"text": "Hi there"}, classified),
            sla_hours=2,
            escalate=False,
            channel="instagram",
            reply_args=reply_args,
            text="Hi there",
            reply_op="meta_reply_dm",
        )
        assert first is not None
        self.assertIn("Write the reply in English.", first["brief"])
        second = board_triage._open_or_append(
            self.table,
            settings,
            kind="meta",
            event_id="th-lang",
            assignee="community-manager",
            brief=str(first["brief"]),
            sla_hours=2,
            escalate=False,
            channel="instagram",
            reply_args=reply_args,
            text="\u8acb\u554f\u661f\u671f\u516d\u5605\u73ed\u5e7e\u6642\u958b\u59cb\uff1f",
            reply_op="meta_reply_dm",
        )
        assert second is not None
        self.assertEqual(second["taskId"], first["taskId"])
        self.assertIn("Write the reply in Traditional Chinese.", second["brief"])
        self.assertNotIn("Write the reply in English.", second["brief"])

    def test_catalog_task_names_the_reply_language(self) -> None:
        os.environ.pop("ASSETS_BUCKET_NAME", None)
        settings = board_store.load_settings(self.table)
        prospect = {"prospectId": "p-cat", "name": "Harbour Club", "stage": "contacted"}
        thread = {"threadId": "th-cat", "channel": "instagram"}
        message = {"text": "\u8acb\u554f\u661f\u671f\u516d\u5605\u73ed\u5e7e\u6642\u958b\u59cb\uff1f"}
        task = board_meta_triage._catalog_task(self.table, settings, thread, prospect, message)
        assert task is not None
        self.assertIn("Harbour Club", task["brief"])
        self.assertIn("Write the reply in Traditional Chinese.", task["brief"])
        again = board_meta_triage._catalog_task(
            self.table, settings, thread, prospect, {"text": "What time does it start?"}
        )
        assert again is not None
        self.assertEqual(again["taskId"], task["taskId"])
        self.assertIn("Write the reply in English.", again["brief"])

    def test_mail_event_brief_names_archive_prefix(self) -> None:
        brief = board_triage.render_event_brief(
            "mail",
            {"subject": "Saturday swimming"},
            {},
            {"audience": "parent", "intent": "question"},
        )
        self.assertIn(board_staff.MAIL_ARCHIVE_FINISH_PREFIX, brief)
        self.assertIn("Saturday swimming", brief)

    def test_on_mail_ingested_archives_noreply(self) -> None:
        thread = {"threadId": "th-arch", "subject": "SES notice"}
        board_store.put_mail_thread(self.table, thread)
        out = board_triage.on_mail_ingested(
            self.table,
            board_store.load_settings(self.table),
            thread,
            {"direction": "in", "from": {"address": "noreply@ses.amazonaws.com"}, "text": "bounce"},
        )
        self.assertIsNone(out)
        stored = board_store.get_mail_thread(self.table, "th-arch")
        assert stored is not None
        self.assertEqual(stored["disposition"], "archived")
        self.assertEqual(board_store.list_tasks(self.table, None), [])

    def test_template_render(self) -> None:
        self.assertIn("siu tin dei", board_templates.render("ack_escalation", "en").lower())
        self.assertIn("小天地", board_templates.render("ack_escalation", "zh-HK"))
        self.assertEqual(board_templates.pick_lang("受傷"), "zh-HK")


if __name__ == "__main__":
    unittest.main()
