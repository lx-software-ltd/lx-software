"""Unit tests for Executive Board seat duties and ops triage (WP9)."""

from __future__ import annotations

import os
import unittest
from datetime import datetime, timezone
from typing import Any
from unittest.mock import patch

import board_async
import board_duties
import board_hk
import board_meeting
import board_receivables
import board_review
import board_staff
import board_store
from contract_constants import BOARD_STAFF_RAMP_MIN_ACTIONS, BOARD_STAFF_SEATS
from test_board import BoardTestCase

BA_KPI = "0 8 * * MON"
ACCOUNTANT_MONTH = "0 9 1 * *"
# Monday 2026-09-07 08:10 HKT == 00:10 UTC. July dates stay UTC+8 (no DST).
MONDAY_HKT = board_hk.HKT
JULY_MONDAY_UTC = datetime(2026, 7, 6, 0, 0, tzinfo=timezone.utc)  # 08:00 HKT
SEPT_MONDAY_0810_HKT = datetime(2026, 9, 7, 8, 10, tzinfo=MONDAY_HKT)
SEPT_FIRST_0900_HKT = datetime(2026, 9, 1, 9, 0, tzinfo=MONDAY_HKT)
SEPT_FIRST_0100_UTC = datetime(2026, 9, 1, 1, 0, tzinfo=timezone.utc)  # 09:00 HKT


def _enable_staff(table: Any, **staff: Any) -> dict[str, Any]:
    settings = board_store.load_settings(table)
    settings["staff"] = board_store.normalize_staff_config(
        {**(settings.get("staff") or {}), "enabled": True, "dutiesEnabled": True, **staff}
    )
    return board_store.save_settings(table, settings)


def _seed_duties_current(table: Any, now: datetime) -> None:
    for seat in BOARD_STAFF_SEATS:
        seat_id = str(seat.get("id") or "")
        for duty in seat.get("duties") or []:
            cron = str(duty.get("cron") or "")
            duty_id = str(duty.get("id") or "")
            if not cron or not duty_id:
                continue
            scheduled = board_duties.last_scheduled(cron, now)
            board_store.put_cache(
                table,
                f"duty:{seat_id}:{duty_id}",
                {
                    "ranAt": board_hk.to_iso(now),
                    "scheduledAt": board_hk.to_iso(scheduled or now),
                    "taskId": "seeded",
                },
            )


class CronArithmeticTests(unittest.TestCase):
    def test_monday_utc_midnight_is_hkt_0800(self) -> None:
        parsed = board_duties.parse_cron(BA_KPI)
        self.assertTrue(board_duties.matches(parsed, JULY_MONDAY_UTC))
        local = board_hk.as_hkt(JULY_MONDAY_UTC)
        self.assertEqual((local.weekday(), local.hour, local.minute), (0, 8, 0))

    def test_july_stays_plus_eight_no_dst(self) -> None:
        winter = datetime(2026, 1, 5, 0, 0, tzinfo=timezone.utc)  # Monday
        summer = JULY_MONDAY_UTC
        self.assertEqual(board_hk.as_hkt(winter).utcoffset(), board_hk.as_hkt(summer).utcoffset())
        self.assertEqual(board_hk.as_hkt(summer).hour, 8)

    def test_month_end_is_first_of_month_hkt_not_utc(self) -> None:
        parsed = board_duties.parse_cron(ACCOUNTANT_MONTH)
        self.assertTrue(board_duties.matches(parsed, SEPT_FIRST_0900_HKT))
        self.assertTrue(board_duties.matches(parsed, SEPT_FIRST_0100_UTC))
        # 00:00 UTC on the 1st is still 08:00 HKT — not yet 09:00.
        too_early_utc = datetime(2026, 9, 1, 0, 0, tzinfo=timezone.utc)
        self.assertFalse(board_duties.matches(parsed, too_early_utc))
        last = board_duties.last_scheduled(ACCOUNTANT_MONTH, too_early_utc)
        self.assertIsNotNone(last)
        assert last is not None
        self.assertEqual(board_hk.as_hkt(last).day, 1)
        self.assertEqual(board_hk.as_hkt(last).month, 8)

    def test_unix_dow_sunday_is_zero_or_seven(self) -> None:
        sunday = datetime(2026, 9, 6, 9, 0, tzinfo=MONDAY_HKT)
        self.assertTrue(board_duties.matches(board_duties.parse_cron("0 9 * * 0"), sunday))
        self.assertTrue(board_duties.matches(board_duties.parse_cron("0 9 * * 7"), sunday))
        self.assertTrue(board_duties.matches(board_duties.parse_cron("0 9 * * SUN"), sunday))

    def test_is_due_when_last_run_is_before_most_recent_scheduled(self) -> None:
        now = SEPT_MONDAY_0810_HKT
        scheduled = board_duties.last_scheduled(BA_KPI, now)
        assert scheduled is not None
        self.assertEqual(board_hk.as_hkt(scheduled).isoformat(), "2026-09-07T08:00:00+08:00")
        self.assertTrue(board_duties.is_due(BA_KPI, "", now))
        prev = board_hk.to_iso(datetime(2026, 8, 31, 8, 0, tzinfo=MONDAY_HKT))
        self.assertTrue(board_duties.is_due(BA_KPI, prev, now))
        self.assertFalse(board_duties.is_due(BA_KPI, board_hk.to_iso(scheduled), now))


class DutyRunTests(BoardTestCase):
    def setUp(self) -> None:
        super().setUp()
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))
        patcher = patch.object(board_async, "invoke_async", side_effect=lambda payload, *, fallback=None: None)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.settings = _enable_staff(self.table)
        for seat in ("accountant", "security-analyst", "architect", "content-marketer", "market-analyst"):
            board_store.save_staff_override(self.table, seat, {"isActive": True})

    def test_duties_disabled_creates_nothing(self) -> None:
        settings = _enable_staff(self.table, dutiesEnabled=False)
        created = board_duties.run_due(self.table, settings, now=SEPT_MONDAY_0810_HKT)
        self.assertEqual(created, [])

    def test_staff_off_creates_nothing(self) -> None:
        settings = _enable_staff(self.table)
        settings["staff"]["enabled"] = False
        board_store.save_settings(self.table, settings)
        created = board_duties.run_due(self.table, settings, now=SEPT_MONDAY_0810_HKT)
        self.assertEqual(created, [])

    def test_a_paused_duty_is_not_created(self) -> None:
        now = SEPT_MONDAY_0810_HKT
        _seed_duties_current(self.table, now)
        board_store.put_cache(self.table, "duty:business-analyst:weekly-kpi-pack", {})
        self.settings["phase2"] = {**(self.settings.get("phase2") or {}), "pausedDuties": ["weekly-kpi-pack"]}
        created = board_duties.run_due(self.table, self.settings, now=now)
        ids = [str((task.get("eventRef") or {}).get("id") or "") for task in created]
        self.assertFalse(any("weekly-kpi-pack" in item for item in ids))

    def test_kpi_duty_is_idempotent_on_the_same_monday(self) -> None:
        now = SEPT_MONDAY_0810_HKT
        _seed_duties_current(self.table, now)
        board_store.put_cache(self.table, "duty:business-analyst:weekly-kpi-pack", {})
        first = board_duties.run_due(self.table, self.settings, now=now)
        again = board_duties.run_due(self.table, self.settings, now=now)
        kpi = [t for t in first if (t.get("eventRef") or {}).get("id") == "business-analyst:weekly-kpi-pack:2026-09-07"]
        self.assertEqual(len(kpi), 1)
        self.assertEqual(kpi[0]["assignee"], "business-analyst")
        self.assertEqual(kpi[0]["origin"], "duty")
        self.assertEqual(again, [])

    def test_missed_tick_catches_up_once(self) -> None:
        now = SEPT_MONDAY_0810_HKT
        _seed_duties_current(self.table, now)
        prev = board_hk.to_iso(datetime(2026, 8, 31, 8, 0, tzinfo=MONDAY_HKT))
        board_store.put_cache(
            self.table,
            "duty:business-analyst:weekly-kpi-pack",
            {"scheduledAt": prev, "ranAt": prev, "taskId": "old"},
        )
        created = board_duties.run_due(self.table, self.settings, now=now)
        ids = [(t.get("eventRef") or {}).get("id") for t in created]
        self.assertIn("business-analyst:weekly-kpi-pack:2026-09-07", ids)
        again = board_duties.run_due(self.table, self.settings, now=now)
        self.assertEqual(again, [])

    def test_month_end_memo_fires_on_first_at_0900_hkt(self) -> None:
        now = SEPT_FIRST_0900_HKT
        _seed_duties_current(self.table, now)
        board_store.put_cache(self.table, "duty:accountant:month-end-memo", {})
        created = board_duties.run_due(self.table, self.settings, now=now)
        ids = [(t.get("eventRef") or {}).get("id") for t in created]
        self.assertIn("accountant:month-end-memo:2026-09-01", ids)
        memo = next(t for t in created if (t.get("eventRef") or {}).get("id") == "accountant:month-end-memo:2026-09-01")
        self.assertIn("finance_aging_report", memo["brief"])
        self.assertIn("finance_cash_snapshot", memo["brief"])

    def test_inactive_seat_is_skipped(self) -> None:
        now = SEPT_MONDAY_0810_HKT
        board_store.save_staff_override(self.table, "business-analyst", {"isActive": False})
        _seed_duties_current(self.table, now)
        board_store.put_cache(self.table, "duty:business-analyst:weekly-kpi-pack", {})
        created = board_duties.run_due(self.table, self.settings, now=now)
        ids = [(t.get("eventRef") or {}).get("id") for t in created]
        self.assertNotIn("business-analyst:weekly-kpi-pack:2026-09-07", ids)

    def test_attribution_duty_skips_when_ga4_unconfigured(self) -> None:
        now = datetime(2026, 9, 7, 10, 0, tzinfo=MONDAY_HKT)
        _seed_duties_current(self.table, now)
        board_store.put_cache(self.table, "duty:data-analyst:weekly-attribution", {})
        created = board_duties.run_due(self.table, self.settings, now=now)
        duty_ids = [(t.get("eventRef") or {}).get("id") for t in created]
        self.assertFalse(any(str(i).startswith("data-analyst:weekly-attribution:") for i in duty_ids))
        self.assertFalse(any(str(i).startswith("config:weekly-attribution:") for i in duty_ids))
        gaps = board_duties.list_config_gaps(self.table)
        self.assertTrue(any(g.get("gapId") == "weekly-attribution" for g in gaps))

    def test_clear_config_gap_removes_row(self) -> None:
        board_duties.note_config_gap(self.table, gap_id="opendata-edb", reason="empty fetch")
        self.assertTrue(any(g.get("gapId") == "opendata-edb" for g in board_duties.list_config_gaps(self.table)))
        self.assertEqual(board_duties.clear_config_gap(self.table, "opendata-edb"), 1)
        self.assertFalse(any(g.get("gapId") == "opendata-edb" for g in board_duties.list_config_gaps(self.table)))
        self.assertEqual(board_duties.clear_config_gap(self.table, "opendata-edb"), 0)

    def test_note_config_gap_updates_reason_once_per_week(self) -> None:
        first = board_duties.note_config_gap(self.table, gap_id="dmarc:example.com", reason="first")
        assert first is not None
        self.assertEqual(first["reason"], "first")
        again = board_duties.note_config_gap(self.table, gap_id="dmarc:example.com", reason="second")
        self.assertIsNone(again)
        same = board_duties.note_config_gap(self.table, gap_id="dmarc:example.com", reason="second")
        self.assertIsNone(same)
        rows = [row for row in board_duties.list_config_gaps(self.table) if row.get("gapId") == "dmarc:example.com"]
        self.assertEqual([row["reason"] for row in rows], ["second"])
        updates = [
            row for row in board_store.list_updates(self.table) if "dmarc:example.com" in str(row.get("text") or "")
        ]
        self.assertEqual(len(updates), 1)
        self.assertIn("first", updates[0]["text"])

    def test_note_config_gap_collapses_older_weeks(self) -> None:
        board_duties.note_config_gap(self.table, gap_id="dmarc:example.com", reason="this week")
        board_duties.note_config_gap(self.table, gap_id="opendata-edb", reason="empty fetch")
        items = board_duties.list_config_gaps(self.table)
        items.append({"gapId": "dmarc:example.com", "week": "2020-W01", "reason": "old", "at": "2020-01-01T00:00:00Z"})
        board_store.put_cache(self.table, "config:gaps", {"items": items}, ttl_seconds=40 * 86400)
        board_duties.note_config_gap(self.table, gap_id="dmarc:example.com", reason="still this week")
        rows = [row for row in board_duties.list_config_gaps(self.table) if row.get("gapId") == "dmarc:example.com"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["reason"], "still this week")
        self.assertNotEqual(rows[0]["week"], "2020-W01")
        self.assertTrue(any(row.get("gapId") == "opendata-edb" for row in board_duties.list_config_gaps(self.table)))

    def test_enrich_pause_is_recorded_on_the_duty(self) -> None:
        now = datetime(2026, 9, 7, 8, 40, tzinfo=MONDAY_HKT)
        _seed_duties_current(self.table, now)
        board_store.put_cache(
            self.table,
            "duty:content-marketer:catalog-enrich",
            {"ranAt": "2026-09-01T00:00:00Z", "scheduledAt": "2026-09-01T00:30:00+08:00"},
        )
        with patch(
            "board_catalog.create_enrich",
            side_effect=board_staff.StaffError("catalog enrich paused: 3 needs_owner sheets (cap 3)"),
        ):
            created = board_duties.run_due(self.table, self.settings, now=now)
        self.assertEqual(created, [])
        hit = board_store.get_cache(self.table, "duty:content-marketer:catalog-enrich")
        payload = (hit or {}).get("payload") or {}
        self.assertEqual(payload.get("skipped"), "enrich paused (3 parked sheets)")


class OpsTriageTests(BoardTestCase):
    def setUp(self) -> None:
        super().setUp()
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))
        patcher = patch.object(board_async, "invoke_async", side_effect=lambda payload, *, fallback=None: None)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.settings = _enable_staff(self.table, dutiesEnabled=False)
        board_store.save_staff_override(self.table, "security-analyst", {"isActive": True})

    def test_new_alarm_goes_to_cto_when_architect_inactive(self) -> None:
        board_store.save_staff_override(self.table, "architect", {"isActive": False})
        board_store.put_cache(
            self.table,
            "aws:alarms",
            {"alarms": [{"name": "lxsoftware-admin-errors", "reason": "threshold"}]},
        )
        out = board_duties.triage_ops_signals(self.table, self.settings)
        self.assertEqual(out["alarms"], 1)
        tasks = [
            t for t in board_store.list_tasks(self.table, "queued") + board_store.list_tasks(self.table, "running")
        ]
        alarm_tasks = [t for t in tasks if (t.get("eventRef") or {}).get("id") == "alarm:lxsoftware-admin-errors"]
        self.assertEqual(len(alarm_tasks), 1)
        self.assertEqual(alarm_tasks[0]["assignee"], "cto")
        again = board_duties.triage_ops_signals(self.table, self.settings)
        self.assertEqual(again["alarms"], 0)

    def test_active_architect_gets_alarms(self) -> None:
        board_store.save_staff_override(self.table, "architect", {"isActive": True})
        board_store.put_cache(self.table, "aws:alarms", {"alarms": [{"name": "api-5xx", "reason": "5xx"}]})
        board_duties.triage_ops_signals(self.table, self.settings)
        tasks = board_store.list_tasks(self.table, "queued") + board_store.list_tasks(self.table, "running")
        hit = [t for t in tasks if (t.get("eventRef") or {}).get("id") == "alarm:api-5xx"]
        self.assertEqual(hit[0]["assignee"], "architect")

    def test_new_security_alert_goes_to_security_analyst(self) -> None:
        board_store.put_cache(
            self.table,
            "security:findings",
            {
                "securityHub": {"findings": [{"id": "arn:finding-1", "title": "S3 public"}]},
                "accessAnalyzer": {"findings": []},
            },
        )
        board_store.put_cache(
            self.table,
            "security:github",
            {
                "dependabot": [
                    {
                        "number": 9,
                        "summary": "lodash",
                        "package": "lodash",
                        "ecosystem": "npm",
                        "severity": "high",
                        "cveId": "CVE-2021-23337",
                        "manifest": "package-lock.json",
                    }
                ],
                "codeScanning": [],
                "secretScanning": [],
            },
        )
        out = board_duties.triage_ops_signals(self.table, self.settings)
        self.assertEqual(out["alerts"], 2)
        tasks = board_store.list_tasks(self.table, "queued") + board_store.list_tasks(self.table, "running")
        assignees = {t["assignee"] for t in tasks if (t.get("eventRef") or {}).get("kind") == "ops"}
        self.assertEqual(assignees, {"security-analyst"})
        dep = [t for t in tasks if (t.get("eventRef") or {}).get("id") == "alert:gh:dependabot:9"]
        self.assertEqual(len(dep), 1)
        self.assertIn("github_get_security_alert kind=dependabot number=9", dep[0]["brief"])
        self.assertIn("CVE-2021-23337", dep[0]["brief"])
        self.assertIn("package lodash (npm)", dep[0]["brief"])
        again = board_duties.triage_ops_signals(self.table, self.settings)
        self.assertEqual(again["alerts"], 0)

    def test_cancel_event_alert_forgets_seen(self) -> None:
        board_store.put_cache(
            self.table,
            "security:github",
            {
                "dependabot": [{"number": 56, "severity": "high", "package": "uuid"}],
                "codeScanning": [],
                "secretScanning": [],
            },
        )
        first = board_duties.triage_ops_signals(self.table, self.settings)
        self.assertEqual(first["alerts"], 1)
        tasks = board_store.list_tasks(self.table, "queued") + board_store.list_tasks(self.table, "running")
        match = next(t for t in tasks if (t.get("eventRef") or {}).get("id") == "alert:gh:dependabot:56")
        self.assertEqual((match.get("eventRef") or {}).get("alertIds"), ["gh:dependabot:56"])
        board_staff.cancel_task(self.table, match["taskId"], "owner")
        seen = board_store.get_cache(self.table, "seen:alerts")
        ids = (seen.get("payload") or {}).get("ids") if seen else []
        self.assertNotIn("gh:dependabot:56", ids or [])
        again = board_duties.triage_ops_signals(self.table, self.settings)
        self.assertEqual(again["alerts"], 1)

    def test_staff_off_skips_ops_triage(self) -> None:
        self.settings["staff"]["enabled"] = False
        board_store.save_settings(self.table, self.settings)
        board_store.put_cache(self.table, "aws:alarms", {"alarms": [{"name": "x"}]})
        self.assertEqual(board_duties.triage_ops_signals(self.table, self.settings), {"alarms": 0, "alerts": 0})


class DunningHandOffTests(BoardTestCase):
    def setUp(self) -> None:
        super().setUp()
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))
        patcher = patch.object(board_async, "invoke_async", side_effect=lambda payload, *, fallback=None: None)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.settings = _enable_staff(self.table, dutiesEnabled=False)
        board_store.save_staff_override(self.table, "accountant", {"isActive": True})

    def test_staff_accountant_gets_a_task_not_an_approval(self) -> None:
        aging = {"buckets": {"d7": [{"id": "inv-d7", "number": "STD-2026-0007", "daysOverdue": 7}]}}
        with (
            patch.object(board_receivables, "configured", return_value=True),
            patch.object(board_receivables, "op_aging_report", return_value=aging),
            patch.object(board_store, "records_table", return_value=self.table),
        ):
            first = board_receivables.handle_dunning_trigger({})
            again = board_receivables.handle_dunning_trigger({})
        self.assertEqual(first["created"], 1)
        self.assertEqual(again["created"], 0)
        approvals = [a for a in board_store.list_approvals(self.table) if a.get("op") == "finance_send_reminder"]
        self.assertEqual(approvals, [])
        tasks = board_store.list_tasks(self.table, "queued") + board_store.list_tasks(self.table, "running")
        dunning = [t for t in tasks if (t.get("eventRef") or {}).get("kind") == "dunning"]
        self.assertEqual(len(dunning), 1)
        self.assertEqual(dunning[0]["assignee"], "accountant")
        self.assertEqual(dunning[0]["eventRef"]["id"], "inv-d7:d7")

    def test_staff_off_still_queues_an_approval(self) -> None:
        self.settings["staff"]["enabled"] = False
        board_store.save_settings(self.table, self.settings)
        aging = {"buckets": {"d7": [{"id": "inv-d7", "number": "STD-2026-0007", "daysOverdue": 7}]}}
        with (
            patch.object(board_receivables, "configured", return_value=True),
            patch.object(board_receivables, "op_aging_report", return_value=aging),
            patch.object(board_store, "records_table", return_value=self.table),
        ):
            out = board_receivables.handle_dunning_trigger({})
        self.assertEqual(out["created"], 1)
        pending = [a for a in board_store.list_approvals(self.table) if a.get("op") == "finance_send_reminder"]
        self.assertEqual(len(pending), 1)


class BoundarySuggestionTests(BoardTestCase):
    def setUp(self) -> None:
        super().setUp()
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))
        self.settings = _enable_staff(self.table, dutiesEnabled=False)

    def test_unknown_class_is_dropped_and_known_class_keeps_ramp(self) -> None:
        day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        board_store.save_ramp(
            self.table,
            "publish:facebook",
            {
                "classKey": "publish:facebook",
                "actions": BOARD_STAFF_RAMP_MIN_ACTIONS,
                "vetoes": 0,
                "days": {day: {"actions": BOARD_STAFF_RAMP_MIN_ACTIONS, "vetoes": 0}},
                "recent": ["action"] * BOARD_STAFF_RAMP_MIN_ACTIONS,
            },
        )
        out = board_duties.validate_boundary_suggestions(
            self.table,
            [
                {"classKey": "publish:facebook", "change": "promote to 0 hours", "evidence": "30 clean posts"},
                {"classKey": "not-a-class:x", "change": "nope", "evidence": "x"},
                {"classKey": "", "change": "empty"},
            ],
        )
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["classKey"], "publish:facebook")
        self.assertEqual(out[0]["source"], "standup")
        self.assertTrue(out[0]["ramp"].get("eligibleForPromotion"))

    def test_ineligible_boundary_suggestion_is_dropped(self) -> None:
        out = board_duties.validate_boundary_suggestions(
            self.table,
            [
                {"classKey": "publish:facebook", "change": "promote to 0 hours", "evidence": "Meta is blocking launch"},
                {"classKey": "publish:facebook", "change": "lengthen to 24h", "evidence": "two vetoes this week"},
            ],
        )
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["change"], "lengthen to 24h")

    def test_standup_suggestions_prepend_review_ramp_rows(self) -> None:
        board_store.put_cache(
            self.table,
            "standup:boundary-suggestions",
            {
                "items": [
                    {
                        "classKey": "publish:facebook",
                        "change": "promote to 0 hours",
                        "evidence": "clean week",
                        "source": "standup",
                    }
                ]
            },
        )
        review = board_review.compile(self.table, self.settings, "2026-09-07")
        self.assertEqual(review["suggestions"][0]["source"], "standup")
        self.assertEqual(review["suggestions"][0]["classKey"], "publish:facebook")

    def test_normalize_minutes_keeps_boundary_suggestions(self) -> None:
        minutes = board_meeting.normalize_minutes(
            {
                "headline": "H",
                "boundarySuggestions": [{"classKey": "cold_outreach:provider", "change": "hold 12h", "evidence": "ok"}],
            },
            agenda=[],
            persona_ids={"ceo"},
            default_persona="ceo",
        )
        self.assertEqual(minutes["boundarySuggestions"][0]["classKey"], "cold_outreach:provider")


if __name__ == "__main__":
    unittest.main()
