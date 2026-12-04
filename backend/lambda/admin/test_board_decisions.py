"""Full-scope decision routes: digest redaction, focus adds, and task verdicts."""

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

    def test_review_handler_returns_the_stored_digest_address(self) -> None:
        status, body = _call("/siutindei/board/decisions/review", "GET", None, "apikey:k1")
        self.assertEqual(status, 200)
        self.assertEqual(body["review"]["digestTo"], "founder@example.com")
        self.assertIn("digestHourHkt", body["review"])

    def test_key_cannot_approve_a_card(self) -> None:
        payloads: tuple[dict[str, Any], ...] = ({}, {"note": "Publish the ten cards."})
        for payload in payloads:
            status, body = _call("/siutindei/board/decisions/approvals/a1", "POST", payload, "apikey:k1")
            self.assertEqual(status, 403, body)
            self.assertEqual(body["message"], "approving stays with the owner")
            self.assertEqual(_nn(board_store.get_approval(self.table, "a1"))["status"], "pending")
        updates = board_store.list_updates(self.table, limit=5)
        self.assertFalse(any("approved" in u["text"] for u in updates))

    def test_catalog_adds_an_area_and_refuses_a_replacement(self) -> None:
        status, body = _call(
            "/siutindei/board/decisions/catalog",
            "POST",
            {"focusAreas": ["Repulse Bay"]},
            "apikey:k1",
        )
        self.assertEqual(status, 400, body)
        self.assertIn("focusAreas", body["message"])
        status, body = _call(
            "/siutindei/board/decisions/catalog",
            "POST",
            {"microBatchEnabled": True, "autoImport": False},
            "apikey:k1",
        )
        self.assertEqual(status, 400, body)
        self.assertIn("microBatchEnabled", body["message"])
        self.assertEqual(board_catalog_focus.focus_area_ids(board_store.load_settings(self.table)), ["stanley"])
        status, body = _call(
            "/siutindei/board/decisions/catalog",
            "POST",
            {"addFocusAreas": ["Repulse Bay"]},
            "apikey:k1",
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(body["catalog"]["focusAreas"], ["stanley", "repulse-bay"])
        saved = board_store.load_settings(self.table)
        self.assertEqual(board_catalog_focus.focus_area_ids(saved), ["stanley", "repulse-bay"])
        updates = board_store.list_updates(self.table, limit=5)
        self.assertTrue(any(u["text"] == "Full scope apikey:k1 added focus areas repulse-bay" for u in updates))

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
        self.assertEqual(
            board_catalog_focus.focus_area_ids(board_store.load_settings(self.table)),
            ["stanley", "repulse-bay"],
        )

    def test_add_focus_area_merges_the_list_loaded_on_retry(self) -> None:
        real = board_store.save_settings
        calls = {"n": 0}

        def flaky(table, doc):
            calls["n"] += 1
            if calls["n"] == 1:
                current = board_store.load_settings(table)
                catalog = dict(current.get("catalog") or {})
                catalog["focusAreas"] = ["stanley", "aberdeen"]
                current["catalog"] = catalog
                real(table, current)
                raise board_store.SettingsConflict("settings were updated by someone else")
            return real(table, doc)

        with patch("board_store.save_settings", side_effect=flaky):
            status, body = _call(
                "/siutindei/board/decisions/catalog",
                "POST",
                {"addFocusAreas": ["Repulse Bay"]},
                "apikey:k1",
            )
        self.assertEqual(status, 200, body)
        self.assertEqual(calls["n"], 2)
        self.assertEqual(body["catalog"]["focusAreas"], ["stanley", "aberdeen", "repulse-bay"])

    def test_key_accept_keeps_the_evidence_check_and_labels_the_key(self) -> None:
        board_store.put_task(
            self.table,
            {
                "taskId": "t-hold",
                "status": "needs_owner",
                "assignee": "content-marketer",
                "brief": "Southern sheet",
                "flags": ["claimed_action_unverified"],
            },
        )
        status, body = _call("/siutindei/board/decisions/tasks/t-hold", "POST", {"action": "accept"}, "apikey:k1")
        self.assertEqual(status, 200, body)
        self.assertEqual(body["task"]["status"], "needs_owner")
        self.assertEqual(body["task"]["lastReview"]["by"], "key:apikey:k1")
        self.assertNotIn("acceptedBy", body["task"])
        updates = board_store.list_updates(self.table, limit=5)
        self.assertTrue(any(u["text"] == "Full scope apikey:k1 accept task t-hold" for u in updates))
        self.assertFalse(any(u["text"].startswith("Owner ") for u in updates))

        status, body = _call(
            "/siutindei/board/tasks/t-hold/review",
            "POST",
            {"verdict": "accept"},
            "apikey:k1",
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(body["task"]["status"], "needs_owner")
        self.assertEqual(body["task"]["lastReview"]["by"], "key:apikey:k1")

    def test_owner_accept_still_skips_the_evidence_check(self) -> None:
        board_store.put_task(
            self.table,
            {
                "taskId": "t-hold",
                "status": "needs_owner",
                "assignee": "content-marketer",
                "brief": "Southern sheet",
                "flags": ["claimed_action_unverified"],
            },
        )
        before = len(board_store.list_updates(self.table, limit=20))
        status, body = _call(
            "/siutindei/board/decisions/tasks/t-hold",
            "POST",
            {"action": "accept", "note": "Founder checked it."},
            "founder-sub",
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(body["task"]["status"], "delivered")
        self.assertEqual(body["task"]["acceptedBy"], "owner:founder-sub")
        self.assertEqual(len(board_store.list_updates(self.table, limit=20)), before)

    def test_key_return_needs_a_note_and_is_not_an_owner_return(self) -> None:
        status, body = _call("/siutindei/board/decisions/tasks/t1", "POST", {"action": "return"}, "apikey:k1")
        self.assertEqual(status, 400)
        self.assertEqual(body["message"], "note is required")
        self.assertEqual(_nn(board_store.get_task(self.table, "t1"))["status"], "needs_owner")
        with (
            patch.dict("os.environ", {"ASSETS_BUCKET_NAME": ""}, clear=False),
            patch("board_async.invoke_async", lambda payload, fallback=None: None),
        ):
            status, body = _call(
                "/siutindei/board/decisions/tasks/t1",
                "POST",
                {"action": "return", "note": "Drop the public toilet."},
                "apikey:k1",
            )
        self.assertEqual(status, 200, body)
        self.assertEqual(body["task"]["status"], "running")
        self.assertEqual(body["task"]["lastReview"]["by"], "key:apikey:k1")

    def test_key_cannot_cancel_from_the_decisions_route(self) -> None:
        status, body = _call(
            "/siutindei/board/decisions/tasks/t1",
            "POST",
            {"action": "cancel", "note": "Replaced."},
            "apikey:k1",
        )
        self.assertEqual(status, 403, body)
        self.assertEqual(body["message"], "cancel stays with the owner or a delegate key")
        self.assertEqual(_nn(board_store.get_task(self.table, "t1"))["status"], "needs_owner")


class DecisionScopeTests(BoardTestCase):
    def test_gate_still_classifies_decisions_as_full_scope(self) -> None:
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

    def test_review_read_blanks_digest_to_without_pii(self) -> None:
        response = {
            "statusCode": 200,
            "body": json.dumps({"review": {"digestTo": "founder@example.com", "digestHourHkt": 7}}),
        }
        stripped = board_public_api.redact_board_response(
            "/v1/partner/siutindei/board/decisions/review",
            response,
            ["siutindei-board-full"],
        )
        body = json.loads(stripped["body"])
        self.assertEqual(body["review"]["digestTo"], "")
        self.assertEqual(body["review"]["digestHourHkt"], 7)
        kept = board_public_api.redact_board_response(
            "/v1/partner/siutindei/board/decisions/review",
            response,
            ["siutindei-board-full", "siutindei-pii"],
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
