"""Unit tests for Executive Board daily review (WP4)."""

from __future__ import annotations

import os
import unittest
from datetime import date, datetime, timedelta, timezone
from typing import Any
from unittest.mock import patch

import board_code
import board_config_gaps
import board_duties
import board_github
import board_hk
import board_mail
import board_review
import board_review_sample
import board_staff
import board_store
from test_board import BoardTestCase


def _enable_staff(table: Any, **staff: Any) -> dict[str, Any]:
    settings = board_store.load_settings(table)
    settings["staff"] = board_store.normalize_staff_config({**(settings.get("staff") or {}), "enabled": True, **staff})
    return board_store.save_settings(table, settings)


class ReviewCompileTests(BoardTestCase):
    def setUp(self) -> None:
        super().setUp()
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))
        self.settings = _enable_staff(self.table)

    def test_compile_has_every_section(self) -> None:
        date = board_hk.today_hkt()
        with patch.object(board_github, "_request", side_effect=AssertionError("compile must not call GitHub")):
            review = board_review.compile(self.table, self.settings, date)
        for key in (
            "headline",
            "holdsDue",
            "escalations",
            "sample",
            "breakers",
            "suggestions",
            "assisted",
            "market",
            "promotion",
            "configGaps",
            "dmarc",
            "engineering",
            "narrative",
        ):
            self.assertIn(key, review)
        headline = review["headline"]
        self.assertIn("tasks", headline)
        self.assertIn("messagesByChannel", headline)
        self.assertIn("holds", headline)
        self.assertIn("spend", headline)
        self.assertIn("pipeline", headline)
        self.assertIn("qualifiedThisWeek", headline["pipeline"])
        self.assertIn("catalog", headline)
        self.assertIn("ready", headline["catalog"])
        self.assertIn("importedDistricts", headline["catalog"])
        self.assertIn("completeDistricts", headline["catalog"])
        self.assertIn("nextDistrict", headline["catalog"])
        self.assertEqual(headline["catalog"]["nextDistrict"], "Stanley (Southern)")
        self.assertEqual(headline["catalog"]["focus"], "Stanley (Southern)")
        self.assertIn("go-live focus Stanley (Southern)", review["digestHtml"])
        self.assertIn("digestHtml", review)
        self.assertIn("Headline numbers", review["digestHtml"])
        self.assertIn("Catalog:", review["digestHtml"])
        self.assertIn("≥ 50%", review["digestHtml"])
        self.assertIn("Unconfigured integrations", review["digestHtml"])
        self.assertIn("Engineering", review["digestHtml"])
        self.assertNotIn("section=review#", review["digestHtml"])

    def test_review_get_shows_live_config_gaps(self) -> None:
        date = board_hk.today_hkt()
        board_duties.note_config_gap(
            self.table,
            gap_id="dmarc:siutindei.com",
            reason="DMARC failure for known sender siutindei.com at 23.251.232.12.",
        )
        with patch.object(board_github, "_request", side_effect=AssertionError("compile must not call GitHub")):
            board_review.compile(self.table, self.settings, date)
        stored = board_store.get_review_snapshot(self.table, date)
        assert stored is not None
        self.assertTrue(any(row.get("gapId") == "dmarc:siutindei.com" for row in stored["configGaps"]))
        board_duties.clear_config_gap(self.table, "dmarc:siutindei.com")
        status, body = self.call("/v1/admin/siutindei/board/review")
        self.assertEqual(status, 200)
        live = body["review"]["configGaps"]
        self.assertFalse(any(str(row.get("gapId") or "") == "dmarc:siutindei.com" for row in live))
        kept = board_store.get_review_snapshot(self.table, date)
        assert kept is not None
        self.assertTrue(any(row.get("gapId") == "dmarc:siutindei.com" for row in kept["configGaps"]))
        self.assertIn("dmarc:siutindei.com", kept["digestHtml"])
        self.assertNotIn("dmarc:siutindei.com", body["review"]["digestHtml"])

    def test_review_get_keeps_a_past_day(self) -> None:
        yesterday = (date.fromisoformat(board_hk.today_hkt()) - timedelta(days=1)).isoformat()
        board_store.put_review_snapshot(
            self.table,
            yesterday,
            {
                "date": yesterday,
                "configGaps": [
                    {"gapId": "dmarc:siutindei.com", "week": "2026-W40", "reason": "old", "at": "2026-10-01T00:00:00Z"}
                ],
                "digestHtml": "dmarc:siutindei.com",
            },
        )
        status, body = self.call("/v1/admin/siutindei/board/review", query=f"date={yesterday}")
        self.assertEqual(status, 200)
        self.assertTrue(any(row.get("gapId") == "dmarc:siutindei.com" for row in body["review"]["configGaps"]))
        self.assertIn("dmarc:siutindei.com", body["review"]["digestHtml"])

    def test_review_get_keeps_compiled_gaps_when_the_cache_read_fails(self) -> None:
        date = board_hk.today_hkt()
        board_duties.note_config_gap(self.table, gap_id="dmarc:siutindei.com", reason="stored")
        with patch.object(board_github, "_request", side_effect=AssertionError("compile must not call GitHub")):
            board_review.compile(self.table, self.settings, date)
        board_duties.clear_config_gap(self.table, "dmarc:siutindei.com")
        with patch.object(board_config_gaps, "list_config_gaps", side_effect=RuntimeError("ddb")):
            status, body = self.call("/v1/admin/siutindei/board/review")
        self.assertEqual(status, 200)
        self.assertTrue(any(row.get("gapId") == "dmarc:siutindei.com" for row in body["review"]["configGaps"]))
        self.assertIn("dmarc:siutindei.com", body["review"]["digestHtml"])

    def test_review_overlay_uses_the_same_clock_as_the_default_date(self) -> None:
        fixed = "2020-06-15"
        other = "2020-06-14"
        gap = {"gapId": "dmarc:siutindei.com", "week": "2020-W25", "reason": "stored", "at": "2020-06-15T00:00:00Z"}
        for day in (fixed, other):
            board_store.put_review_snapshot(
                self.table,
                day,
                {"date": day, "configGaps": [gap], "digestHtml": "dmarc:siutindei.com"},
            )
        with patch.object(board_hk, "today_hkt", return_value=fixed):
            status, body = self.call("/v1/admin/siutindei/board/review")
            self.assertEqual(status, 200)
            self.assertFalse(any(row.get("gapId") == "dmarc:siutindei.com" for row in body["review"]["configGaps"]))
            self.assertNotIn("dmarc:siutindei.com", body["review"]["digestHtml"])
            status, past = self.call("/v1/admin/siutindei/board/review", query=f"date={other}")
        self.assertEqual(status, 200)
        self.assertTrue(any(row.get("gapId") == "dmarc:siutindei.com" for row in past["review"]["configGaps"]))
        self.assertIn("dmarc:siutindei.com", past["review"]["digestHtml"])
        kept = board_store.get_review_snapshot(self.table, fixed)
        assert kept is not None
        self.assertTrue(any(row.get("gapId") == "dmarc:siutindei.com" for row in kept["configGaps"]))

    def _summary(self, *, generated_at: str, findings: list[dict[str, Any]], enabled: bool = True) -> None:
        board_store.put_cache(
            self.table,
            "dmarc:summary",
            {"generatedAt": generated_at, "enabled": enabled, "findings": findings, "line": "DMARC summary."},
        )

    def test_fresh_summary_hides_a_resolved_dmarc_gap_without_deleting_it(self) -> None:
        date = board_hk.today_hkt()
        board_duties.note_config_gap(self.table, gap_id="dmarc:siutindei.com", reason="stored")
        with patch.object(board_github, "_request", side_effect=AssertionError("compile must not call GitHub")):
            board_review.compile(self.table, self.settings, date)
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self._summary(generated_at=now, findings=[])
        status, body = self.call("/v1/admin/siutindei/board/review")
        self.assertEqual(status, 200)
        self.assertFalse(any(row.get("gapId") == "dmarc:siutindei.com" for row in body["review"]["configGaps"]))
        self.assertNotIn("dmarc:siutindei.com", body["review"]["digestHtml"])
        self.assertTrue(
            any(row.get("gapId") == "dmarc:siutindei.com" for row in board_duties.list_config_gaps(self.table))
        )
        kept = board_store.get_review_snapshot(self.table, date)
        assert kept is not None
        self.assertTrue(any(row.get("gapId") == "dmarc:siutindei.com" for row in kept["configGaps"]))

    def test_stale_or_disabled_summary_does_not_hide_a_dmarc_gap(self) -> None:
        date = board_hk.today_hkt()
        board_duties.note_config_gap(self.table, gap_id="dmarc:siutindei.com", reason="stored")
        with patch.object(board_github, "_request", side_effect=AssertionError("compile must not call GitHub")):
            board_review.compile(self.table, self.settings, date)
        old = (datetime.now(timezone.utc) - timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self._summary(generated_at=old, findings=[])
        status, body = self.call("/v1/admin/siutindei/board/review")
        self.assertTrue(any(row.get("gapId") == "dmarc:siutindei.com" for row in body["review"]["configGaps"]))
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self._summary(generated_at=now, findings=[], enabled=False)
        status, body = self.call("/v1/admin/siutindei/board/review")
        self.assertTrue(any(row.get("gapId") == "dmarc:siutindei.com" for row in body["review"]["configGaps"]))
        self._summary(
            generated_at=now,
            findings=[
                {
                    "kind": "own_sender_failing",
                    "evidence": {
                        "sender": "siutindei.com",
                        "sourceIp": "23.251.232.12",
                        "dkim": "fail",
                        "spf": "fail",
                        "count": 1,
                        "quarantine": 1,
                        "reject": 0,
                        "bothFail": 1,
                    },
                }
            ],
        )
        status, body = self.call("/v1/admin/siutindei/board/review")
        self.assertTrue(any(row.get("gapId") == "dmarc:siutindei.com" for row in body["review"]["configGaps"]))
        self._summary(
            generated_at=now,
            findings=[{"kind": "policy_drift", "evidence": {"domain": f"d{i}.example"}} for i in range(30)],
        )
        status, body = self.call("/v1/admin/siutindei/board/review")
        self.assertTrue(any(row.get("gapId") == "dmarc:siutindei.com" for row in body["review"]["configGaps"]))

    def test_compile_uses_cached_staging_preview(self) -> None:
        board_store.put_cache(
            self.table,
            "github:compare:main-staging",
            {"behindBy": 12, "aheadBy": 1, "canPromote": False, "status": "diverged", "commits": []},
        )
        with patch.object(board_github, "_request", side_effect=AssertionError("compile must not call GitHub")):
            review = board_review.compile(self.table, self.settings, board_hk.today_hkt())
        self.assertEqual(review["promotion"]["behindBy"], 12)
        self.assertIn("12 commit", review["digestHtml"])

    def test_compile_engineering_uses_table_only_run_rows(self) -> None:
        board_code._put_run(  # noqa: SLF001
            self.table,
            "task-1",
            {
                "taskId": "task-1",
                "prNumber": 501,
                "ciState": "failure",
                "ciFixRounds": 1,
                "failureLine": "unknown area_name",
            },
        )
        board_store.put_cache(self.table, "code:runner-caps", {"revision": False}, ttl_seconds=3600)
        with patch.object(board_github, "_request", side_effect=AssertionError("compile must not call GitHub")):
            review = board_review.compile(self.table, self.settings, board_hk.today_hkt())
        self.assertEqual(review["engineering"][0]["prNumber"], 501)
        self.assertIn("PR #501", review["digestHtml"])
        self.assertIn("cannot revise", review["digestHtml"])

    def test_sample_is_deterministic_under_seeded_rng(self) -> None:
        yesterday = board_hk.now_hkt() - timedelta(days=1)
        created = board_hk.to_iso(yesterday.replace(hour=12, minute=0, second=0, microsecond=0))
        for i, summary in enumerate(("alpha-reply", "zeta-reply", "mid-reply")):
            board_store.add_tool_call(
                self.table,
                {
                    "callId": f"call-{i}",
                    "op": "mail_reply",
                    "toolId": "mail",
                    "status": "ok",
                    "summary": summary,
                    "createdAt": created,
                    "arguments": {"threadId": f"t{i}", "body": "ok", "reason": "reply"},
                    "personaId": "coo",
                },
            )
        self.settings["review"] = board_store.normalize_review_config({"sampleSize": 2})
        date = board_hk.today_hkt()
        first = board_review.compile(self.table, self.settings, date)["sample"]
        board_store.put_review_snapshot(self.table, date, {})
        second = board_review.compile(self.table, self.settings, date)["sample"]
        self.assertEqual([row["callId"] for row in first], [row["callId"] for row in second])
        self.assertEqual(len(first), 2)

    def test_sample_rows_carry_actor_and_task_context(self) -> None:
        board_store.save_staff_override(self.table, "content-marketer", {"isActive": True})
        task = board_staff.create_task(
            self.table,
            self.settings,
            assignee="content-marketer",
            origin="owner",
            brief="Draft the Stanley launch calendar " + "x" * 400,
            deliverable_type="markdown",
            created_by="test",
        )
        task["status"] = "delivered"
        task["summary"] = "Drafted 14 days of Stanley posts."
        board_store.put_task(self.table, task)
        yesterday = board_hk.now_hkt() - timedelta(days=1)
        created = board_hk.to_iso(yesterday.replace(hour=9, minute=30, second=0, microsecond=0))
        board_store.add_tool_call(
            self.table,
            {
                "callId": "call-finish",
                "op": "task_finish",
                "toolId": "task",
                "status": "ok",
                "summary": "Finished the task",
                "createdAt": created,
                "arguments": {"status": "review", "deliverable": "# Stanley calendar"},
                "resultPreview": '{"ok": true, "status": "review"}',
                "personaId": "content-marketer",
                "displayName": "Mei",
                "seatId": "content-marketer",
                "taskId": task["taskId"],
            },
        )
        board_store.add_tool_call(
            self.table,
            {
                "callId": "call-orphan",
                "op": "task_finish",
                "toolId": "task",
                "status": "ok",
                "summary": "Finished the task",
                "createdAt": created,
                "arguments": {"status": "review"},
                "personaId": "prospector",
                "taskId": "missing-task",
            },
        )
        self.settings["review"] = board_store.normalize_review_config({"sampleSize": 5})
        review = board_review.compile(self.table, self.settings, board_hk.today_hkt())
        rows = {row["callId"]: row for row in review["sample"]}
        linked = rows["call-finish"]
        self.assertEqual(linked["op"], "task_finish")
        self.assertEqual(linked["createdAt"], created)
        self.assertEqual(linked["personaId"], "content-marketer")
        self.assertEqual(linked["displayName"], "Mei")
        self.assertEqual(linked["taskId"], task["taskId"])
        self.assertIn('"deliverable"', linked["arguments"])
        self.assertEqual(linked["task"]["taskId"], task["taskId"])
        self.assertEqual(linked["task"]["assignee"], "content-marketer")
        self.assertEqual(linked["task"]["status"], "delivered")
        self.assertEqual(linked["task"]["summary"], "Drafted 14 days of Stanley posts.")
        self.assertTrue(linked["task"]["brief"].startswith("Draft the Stanley launch calendar"))
        self.assertLessEqual(len(linked["task"]["brief"]), board_review_sample.TEXT_LIMIT)
        self.assertIsNone(rows["call-orphan"]["task"])
        line = board_review_sample.digest_line(linked)
        self.assertIn("Finished the task", line)
        self.assertIn("Mei", line)
        self.assertIn(task["taskId"][:8], line)
        self.assertIn("Draft the Stanley launch calendar", line)
        self.assertIn("Mei", review["digestHtml"])
        self.assertIn("Draft the Stanley launch calendar", review["digestHtml"])

    def test_digest_html_inlines_section_summaries_not_spa_links(self) -> None:
        date = "2026-09-09"
        review = {
            "date": date,
            "narrative": "Quiet morning.",
            "headline": {
                "tasks": {"delivered": 1, "running": 0, "blocked": 0},
                "holds": {"executed": 1, "vetoed": 0},
                "spend": {"staffUsd": 1, "budgetUsd": 20},
                "messagesByChannel": {"mail": 2},
            },
            "holdsDue": [
                {
                    "summary": "Propose Page post",
                    "classKey": "publish:facebook",
                    "executeAt": "2026-09-09T10:00:00+08:00",
                    "preview": {"text": "Saturday swimming"},
                }
            ],
            "escalations": [
                {
                    "taskId": "t1",
                    "assignee": "support",
                    "brief": "Parent asked about a refund.",
                    "suggestedReply": {"summary": "Offer a credit"},
                }
            ],
            "assisted": [{"channel": "assisted_xiaohongshu", "slotAt": "2026-09-09T12:00:00", "copyZh": "沙田週末"}],
            "sample": [{"callId": "c1", "summary": "Replied to a parent", "op": "mail_reply"}],
            "market": {
                "changes": [{"summary": "Saturday class price rose."}],
                "latestBrief": {"summary": "Weekly market brief"},
            },
            "breakers": [{"name": "tool:task", "tripped": True, "reason": "too many failures"}],
            "suggestions": [{"classKey": "publish:facebook", "actions": 32, "rate": 0}],
            "promotion": {"behindBy": 0, "commits": [{"sha": "abcdef12", "message": "fix booking copy"}]},
        }
        html = board_review.render_digest_html(review)
        text = board_review.render_digest_text(review)
        self.assertNotIn("section=review#", html)
        self.assertNotIn("http", html)
        for title in board_review.SECTION_LABELS.values():
            self.assertIn(title, html)
            self.assertIn(title, text)
        self.assertIn("Quiet morning.", html)
        self.assertIn("Delivered 1", html)
        self.assertIn("Propose Page post", html)
        self.assertIn("Parent asked about a refund", html)
        self.assertIn("Offer a credit", html)
        self.assertIn("Replied to a parent", html)
        self.assertIn("tool:task", html)
        self.assertIn("fix booking copy", html)
        self.assertIn("Saturday class price rose.", text)

    def test_send_digest_skips_empty_digest_to(self) -> None:
        review = board_review.compile(self.table, self.settings, board_hk.today_hkt())
        result = board_review.send_digest(self.table, self.settings, review)
        self.assertEqual(result.get("skipped"), "empty digestTo")

    def test_send_digest_skips_when_sending_disabled(self) -> None:
        self.settings["review"] = board_store.normalize_review_config({"digestTo": "founder@example.com"})
        review = {"date": board_hk.today_hkt(), "headline": {}, "narrative": ""}
        os.environ.pop("BOARD_MAIL_SENDING_ENABLED", None)
        result = board_review.send_digest(self.table, self.settings, review)
        self.assertEqual(result.get("skipped"), "sending disabled")

    def test_send_digest_uses_send_plan_when_enabled(self) -> None:
        self.settings["review"] = board_store.normalize_review_config({"digestTo": "founder@example.com"})
        review = board_review.compile(self.table, self.settings, "2026-09-09")
        captured: dict[str, Any] = {}

        def fake_deliver(message, delivery, **_kwargs):
            from mail_kit.build import build_mail
            from mail_kit.send import SendResult

            built = build_mail(message, delivery)
            captured["html"] = built.html
            captured["text"] = built.text
            captured["to"] = delivery.to
            captured["from"] = delivery.from_address
            return SendResult(True, "", "ses-1", message.catalogue_id, 1)

        staging = {"behindBy": 0, "aheadBy": 1, "commits": [{"sha": "abcdef12", "message": "fix booking copy"}]}
        with (
            patch.object(board_mail, "sending_enabled", return_value=True),
            patch("mail_outbound.deliver", side_effect=fake_deliver),
            patch.object(board_code, "staging_preview", return_value=staging) as preview,
        ):
            result = board_review.send_digest(self.table, self.settings, review)
        self.assertTrue(result.get("ok"))
        self.assertEqual(preview.call_count, 1)
        self.assertEqual(captured["from"], "board@siutindei.com")
        self.assertEqual(captured["to"], ("founder@example.com",))
        self.assertIn("Headline numbers", captured["html"])
        self.assertIn("fix booking copy", captured["html"])
        self.assertNotIn("section=review#", captured["html"])
        self.assertNotIn("http", captured["html"])
        self.assertIn("Headline numbers", captured["text"])
        self.assertIn("fix booking copy", captured["text"])

    def test_send_digest_reports_staging_error_inline(self) -> None:
        self.settings["review"] = board_store.normalize_review_config({"digestTo": "founder@example.com"})
        review = board_review.compile(self.table, self.settings, "2026-09-09")
        captured: dict[str, Any] = {}

        def fake_deliver(message, delivery, **_kwargs):
            from mail_kit.build import build_mail
            from mail_kit.send import SendResult

            captured["text"] = build_mail(message, delivery).text
            return SendResult(True, "", "ses-1", message.catalogue_id, 1)

        with (
            patch.object(board_mail, "sending_enabled", return_value=True),
            patch("mail_outbound.deliver", side_effect=fake_deliver),
            patch.object(board_code, "staging_preview", side_effect=RuntimeError("boom")),
        ):
            board_review.send_digest(self.table, self.settings, review)
        self.assertIn("staging check failed", captured["text"])

    def test_send_digest_raises_when_the_send_fails(self) -> None:
        self.settings["review"] = board_store.normalize_review_config({"digestTo": "founder@example.com"})
        review = {"date": "2026-09-09", "headline": {}}

        def fake_deliver(message, delivery, **_kwargs):
            from mail_kit.send import SendResult

            del delivery
            return SendResult(False, "", "", message.catalogue_id, 0, error="AccessDeniedException")

        with (
            patch.object(board_mail, "sending_enabled", return_value=True),
            patch("mail_outbound.deliver", side_effect=fake_deliver),
            patch.object(board_code, "staging_preview", return_value={"behindBy": 0, "aheadBy": 0, "commits": []}),
        ):
            with self.assertRaises(board_mail.MailError) as raised:
                board_review.send_digest(self.table, self.settings, review)
        self.assertIn("AccessDeniedException", str(raised.exception))

    def test_headline_lines_include_exhausted_revalidates(self) -> None:
        lines = board_review._headline_lines(
            {
                "headline": {
                    "tasks": {"delivered": 0, "running": 0, "blocked": 0},
                    "holds": {"executed": 0, "vetoed": 0},
                    "spend": {"staffUsd": 0, "budgetUsd": 20},
                    "catalog": {
                        "ready": 0,
                        "validated": 0,
                        "rejected": 1,
                        "revalidateExhausted": 1,
                        "importedDistricts": 1,
                    },
                }
            }
        )
        catalog = [line for line in lines if line.startswith("Catalog:")]
        self.assertTrue(catalog)
        self.assertIn("1 automatic retries exhausted", catalog[0])

    def test_digest_rounds_money_and_does_not_dump_json(self) -> None:
        lines = board_review._headline_lines(
            {"headline": {"tasks": {}, "holds": {}, "spend": {"staffUsd": 1.239, "budgetUsd": 20}}}
        )
        self.assertIn("Staff spend 1.24 / 20.00 USD.", lines)
        self.assertEqual(
            board_review._preview_blob("Hold the Stanley note until Friday."), "Hold the Stanley note until Friday."
        )
        self.assertEqual(
            board_review._preview_blob({"text": "Suggested reply for the organiser."}),
            "Suggested reply for the organiser.",
        )
        self.assertEqual(
            board_review._preview_blob('{"text": "Suggested reply for the organiser."}'),
            "Suggested reply for the organiser.",
        )
        self.assertEqual(board_review._preview_blob({"raw": {"kept": False}}), "")
        self.assertEqual(board_review._preview_blob('{"raw": {"kept": false}}'), "")
        clipped = board_review._clip("Alpha beta. Gamma delta. Epsilon zeta.", limit=24)
        self.assertEqual(clipped, "Alpha beta.")
        money = "The spend was USD 2.06 after the change and then it kept going for a while indeed."
        clipped_money = board_review._clip(money, limit=28)
        self.assertIn("2.06", clipped_money)
        self.assertFalse(clipped_money.endswith("USD 2."))
        abbrev = "See e.g. the full catalog entry before deciding on the longer plan for the week ahead."
        self.assertNotEqual(board_review._clip(abbrev, limit=12), "See e.g.")
        url = "Open https://example.com/parents and read the whole page before you answer the founder today."
        self.assertFalse(board_review._clip(url, limit=28).endswith("example."))

    def test_headline_duty_at_07_00(self) -> None:
        board_store.save_staff_override(self.table, "business-analyst", {"isActive": True})
        fake_now = board_hk.parse_iso("2026-09-09T23:05:00Z")  # 07:05 HKT
        with patch.object(board_hk, "now_hkt", return_value=board_hk.as_hkt(fake_now)):
            task = board_review.maybe_create_headline_duty(self.table, self.settings)
        self.assertIsNotNone(task)
        assert task is not None
        self.assertEqual(task["assignee"], "business-analyst")
        self.assertEqual(task["origin"], "duty")
        self.assertIn("three-sentence headline", task["brief"])
        self.assertIn("staleDutiesClosed", task["brief"])

    def test_sent_claim_with_a_failed_mail_call_is_not_accepted(self) -> None:
        os.environ.pop("ASSETS_BUCKET_NAME", None)
        board_store.save_staff_override(self.table, "content-marketer", {"isActive": True})
        with patch("board_async.invoke_async", lambda payload, fallback=None: None):
            task = board_staff.create_task(
                self.table,
                self.settings,
                assignee="content-marketer",
                origin="owner",
                brief="Record the published contact.",
                deliverable_type="markdown",
                created_by="admin",
            )
        key = board_staff._deliverable_key(task["taskId"], "markdown")
        board_staff._blob_put(key, b"Sent the onboarding link to the museum.")
        task["deliverableKey"] = key
        task["status"] = "review"
        task["summary"] = "Sent the onboarding link"
        board_store.put_task(self.table, task)
        board_store.add_tool_call(
            self.table,
            {
                "callId": "mail-1",
                "op": "mail_send",
                "status": "error",
                "taskId": task["taskId"],
                "summary": "recipient not sourced",
            },
        )

        class Fake:
            text = '{"verdict":"accept","notes":"Looks sent."}'
            usage: dict[str, Any] = {}

        with (
            patch("board_staff_review.board_budget.board_completion", return_value=Fake()),
            patch("board_staff_review.board_budget.model_for", return_value="desk"),
            patch("board_async.invoke_async", lambda payload, fallback=None: None),
        ):
            board_staff.run_review({"internal": "board_staff_review", "taskId": task["taskId"]})
        saved = board_store.get_task(self.table, task["taskId"])
        assert saved is not None
        self.assertEqual(saved["status"], "needs_owner")
        self.assertIn("claimed_action_unverified", saved.get("flags") or [])
        board_store.add_tool_call(
            self.table,
            {"callId": "mail-2", "op": "mail_send", "status": "ok", "taskId": task["taskId"], "summary": "sent"},
        )
        saved["status"] = "review"
        board_store.put_task(self.table, saved)
        with (
            patch("board_staff_review.board_budget.board_completion", return_value=Fake()),
            patch("board_staff_review.board_budget.model_for", return_value="desk"),
            patch("board_async.invoke_async", lambda payload, fallback=None: None),
        ):
            board_staff.run_review({"internal": "board_staff_review", "taskId": task["taskId"]})
        cleared = board_store.get_task(self.table, task["taskId"])
        assert cleared is not None
        self.assertNotIn("claimed_action_unverified", cleared.get("flags") or [])
        self.assertNotEqual(cleared["status"], "needs_owner")

    def test_future_and_contact_wording_is_not_a_send_claim(self) -> None:
        import board_review_claims

        task: dict[str, Any] = {"taskId": "t-plan", "summary": "Items will be published next week"}
        self.assertEqual(board_review_claims.mismatch(self.table, task, "Record the published contact."), "")
        task["summary"] = "Sent the pack"
        self.assertIn("mail_send", board_review_claims.mismatch(self.table, task, ""))
        task["summary"] = "nothing was sent"
        self.assertEqual(board_review_claims.mismatch(self.table, task, ""), "")
        task["summary"] = "Posts published: 0"
        self.assertEqual(board_review_claims.mismatch(self.table, task, ""), "")
        task["summary"] = "Sent the pack"
        task["eventRef"] = {"id": "review-headline:2026-12-05"}
        self.assertEqual(board_review_claims.mismatch(self.table, task, ""), "")
        task["eventRef"] = {"id": "target-qualify:2026-12-05"}
        task["summary"] = "Qualified 8 prospects"
        self.assertEqual(board_review_claims.mismatch(self.table, task, ""), "")

    def test_a_catalog_sheet_is_not_held_for_a_claim_flag(self) -> None:
        import board_staff_review

        catalog = {
            "flags": ["claimed_action_unverified"],
            "eventRef": {"kind": "catalog-enrich"},
            "origin": "duty",
            "brief": "publish the sheet",
        }
        self.assertFalse(board_staff_review._should_hold_unverified_accept(self.table, catalog))
        other = {**catalog, "eventRef": {"kind": "manual"}, "origin": "chat", "brief": "note"}
        self.assertTrue(board_staff_review._should_hold_unverified_accept(self.table, other))

    def test_expiring_approval_is_listed_and_expiry_is_not_a_decline(self) -> None:
        soon = (datetime.now(timezone.utc) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
        board_store.put_approval(
            self.table,
            {
                "approvalId": "soon-1",
                "status": "pending",
                "op": "content_publish",
                "summary": "Stanley hello",
                "createdAt": board_store.now_iso(),
                "autoRejectAt": soon,
                "arguments": {},
                "context": {},
            },
        )
        with patch.object(board_github, "_request", side_effect=AssertionError("compile must not call GitHub")):
            review = board_review.compile(self.table, self.settings, board_hk.today_hkt())
        self.assertIn("expires", review["digestHtml"])
        self.assertIn("Stanley hello", review["digestHtml"])
        note = board_staff._approval_outcome_note(
            {
                "status": "rejected",
                "op": "content_publish",
                "summary": "Stanley hello",
                "decidedBySub": "system:expiry",
                "note": "Expired after 168h without a founder decision.",
            }
        )
        self.assertIn("expired without a decision", note)
        self.assertNotIn("declined", note)


if __name__ == "__main__":
    unittest.main()
