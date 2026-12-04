"""Full-scope decision routes: approve, digest, catalog focus, task verdicts."""

from __future__ import annotations

import json
import os
from typing import Any, TypeVar
from unittest.mock import patch

import board_catalog_focus
import board_public_api
import board_routes
import board_store
from test_board import BoardTestCase


def _call(path: str, method: str, body: dict | None, user_sub: str) -> tuple[int, Any]:
    event = BoardTestCase.event(path, method, body)
    out = board_routes.handle_board_route(event, method, path, user_sub)
    assert out is not None
    return out["statusCode"], json.loads(out["body"])


class DecisionRouteTests(BoardTestCase):
    def setUp(self) -> None:
        super().setUp()
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))
        settings = board_store.load_settings(self.table)
        settings["staff"] = board_store.normalize_staff_config({**(settings.get("staff") or {}), "enabled": True})
        settings["review"]["digestTo"] = "founder@example.com"
        self.settings = board_store.save_settings(self.table, settings)
        board_store.put_approval(
            self.table,
            {
                "approvalId": "a1",
                "status": "pending",
                "op": "content_publish",
                "arguments": {},
                "personaId": "cmo",
            },
        )
        board_store.put_task(
            self.table,
            {"taskId": "t1", "status": "needs_owner", "assignee": "content-marketer", "brief": "Southern sheet"},
        )

    def test_review_read_returns_the_digest_address(self) -> None:
        status, body = _call("/siutindei/board/decisions/review", "GET", None, "apikey:k1")
        self.assertEqual(status, 200)
        self.assertEqual(body["review"]["digestTo"], "founder@example.com")

    def test_full_scope_approve_needs_a_note_and_records_it(self) -> None:
        status, body = _call("/siutindei/board/decisions/approvals/a1", "POST", {}, "apikey:k1")
        self.assertEqual(status, 400)
        self.assertEqual(body["message"], "note is required")
        self.assertEqual(_nn(board_store.get_approval(self.table, "a1"))["status"], "pending")

        def fake_decide(table, _settings, approval_id, *, approve, owner_sub, note="", arguments_override=None):
            self.assertTrue(approve)
            self.assertIsNone(arguments_override)
            doc = board_store.get_approval(table, approval_id)
            doc["status"] = "approved"
            doc["note"] = note
            doc["decidedBySub"] = owner_sub
            board_store.put_approval(table, doc)
            return doc

        with patch("board_decisions.board_tools.decide_approval", side_effect=fake_decide):
            status, body = _call(
                "/siutindei/board/decisions/approvals/a1",
                "POST",
                {"note": "Publish the ten cards."},
                "apikey:k1",
            )
        self.assertEqual(status, 200)
        self.assertEqual(body["approval"]["status"], "approved")
        self.assertEqual(_nn(board_store.get_approval(self.table, "a1"))["decidedBySub"], "apikey:k1")
        updates = board_store.list_updates(self.table, limit=5)
        self.assertTrue(any("apikey:k1" in u["text"] and "a1" in u["text"] for u in updates))

    def test_catalog_adds_an_area_and_refuses_auto_import_on(self) -> None:
        status, body = _call(
            "/siutindei/board/decisions/catalog",
            "POST",
            {"autoImport": True},
            "apikey:k1",
        )
        self.assertEqual(status, 400)
        self.assertIn("autoImport", body["message"])
        status, body = _call(
            "/siutindei/board/decisions/catalog",
            "POST",
            {"microBatchEnabled": True, "addFocusAreas": ["Repulse Bay"], "autoImport": False},
            "apikey:k1",
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(body["catalog"]["microBatchEnabled"], True)
        self.assertEqual(body["catalog"]["autoImport"], False)
        self.assertEqual(body["catalog"]["focusAreas"], ["stanley", "repulse-bay"])
        saved = board_store.load_settings(self.table)
        self.assertEqual(board_catalog_focus.focus_area_ids(saved), ["stanley", "repulse-bay"])
        self.assertTrue(saved["catalog"]["microBatchEnabled"])
        self.assertFalse(saved["catalog"]["autoImport"])

    def test_adding_an_area_again_leaves_the_list(self) -> None:
        _call(
            "/siutindei/board/decisions/catalog",
            "POST",
            {"addFocusAreas": ["repulse-bay"]},
            "apikey:k1",
        )
        status, body = _call(
            "/siutindei/board/decisions/catalog",
            "POST",
            {"addFocusAreas": ["repulse-bay"]},
            "apikey:k1",
        )
        self.assertEqual(status, 400)
        self.assertEqual(body["message"], "nothing to change")

    def test_task_accept_return_and_cancel(self) -> None:
        def fake_review(_table, _settings, task_id, verdict, notes, by_sub):
            task = board_store.get_task(self.table, task_id)
            task["status"] = "delivered" if verdict == "accept" else "running"
            task["lastReview"] = {"verdict": verdict, "notes": notes, "by": by_sub}
            board_store.put_task(self.table, task)
            return task

        with patch("board_decisions.board_staff.owner_review", side_effect=fake_review):
            status, body = _call(
                "/siutindei/board/decisions/tasks/t1",
                "POST",
                {"action": "accept", "note": "Clear it."},
                "apikey:k1",
            )
        self.assertEqual(status, 200, body)
        self.assertEqual(body["task"]["status"], "delivered")

        board_store.put_task(
            self.table,
            {"taskId": "t1", "status": "needs_owner", "assignee": "content-marketer", "brief": "Southern sheet"},
        )
        status, body = _call("/siutindei/board/decisions/tasks/t1", "POST", {"action": "return"}, "apikey:k1")
        self.assertEqual(status, 400)
        self.assertEqual(body["message"], "note is required")
        with patch("board_decisions.board_staff.owner_review", side_effect=fake_review):
            status, body = _call(
                "/siutindei/board/decisions/tasks/t1",
                "POST",
                {"action": "return", "note": "Drop the public toilet."},
                "apikey:k1",
            )
        self.assertEqual(status, 200, body)
        self.assertEqual(body["task"]["status"], "running")

        board_store.put_task(
            self.table,
            {"taskId": "t1", "status": "needs_owner", "assignee": "community-manager", "brief": "mum groups"},
        )
        status, body = _call("/siutindei/board/decisions/tasks/t1", "POST", {"action": "cancel"}, "apikey:k1")
        self.assertEqual(status, 400)
        status, body = _call(
            "/siutindei/board/decisions/tasks/t1",
            "POST",
            {"action": "cancel", "note": "Replaced."},
            "apikey:k1",
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(body["task"]["status"], "cancelled")
        self.assertIn("Replaced", body["task"]["failureReason"])


class DecisionScopeTests(BoardTestCase):
    def test_full_scope_can_write_decisions_and_not_the_owner_approve_route(self) -> None:
        write_ctx = {"keyId": "k-w", "write": "1"}
        base = "/v1/partner/siutindei/board"
        full = ["siutindei-board-full"]
        ops = ["siutindei-board-ops"]
        paths = (
            f"{base}/decisions/approvals/a1",
            f"{base}/decisions/catalog",
            f"{base}/decisions/tasks/t1",
        )
        with patch.dict("os.environ", {"PUBLIC_API_WRITES_ENABLED": "true"}):
            for path in paths:
                self.assertFalse(board_public_api.write_blocked("POST", path))
                self.assertEqual(board_public_api.path_class(path), "siutindei-board-full")
                self.assertIsNone(board_public_api.write_deny_reason("POST", path, write_ctx, full))
                self.assertEqual(board_public_api.write_deny_reason("POST", path, write_ctx, ops), "scope")
            approve = f"{base}/approvals/a1/approve"
            self.assertTrue(board_public_api.write_blocked("POST", approve))
            self.assertEqual(board_public_api.write_deny_reason("POST", approve, write_ctx, full), "owner_only")
        self.assertTrue(board_public_api.path_allowed(f"{base}/decisions/review", full))
        self.assertFalse(board_public_api.path_allowed(f"{base}/decisions/review", ops))

    def test_review_read_keeps_digest_to_without_pii(self) -> None:
        response = {
            "statusCode": 200,
            "body": json.dumps({"review": {"digestTo": "founder@example.com", "digestHourHkt": 7}}),
        }
        kept = board_public_api.redact_board_response(
            "/v1/partner/siutindei/board/decisions/review",
            response,
            ["siutindei-board-full"],
        )
        self.assertEqual(json.loads(kept["body"])["review"]["digestTo"], "founder@example.com")
        stripped = board_public_api.redact_board_response(
            "/v1/partner/siutindei/board",
            {
                "statusCode": 200,
                "body": json.dumps({"settings": {"review": {"digestTo": "founder@example.com"}}}),
            },
            ["siutindei-board-full"],
        )
        self.assertEqual(json.loads(stripped["body"])["settings"]["review"]["digestTo"], "")


_T = TypeVar("_T")


def _nn(value: _T | None) -> _T:
    assert value is not None
    return value
