"""Deterministic daily memo (D4). The 07:30 mail stays the digest by default."""

from __future__ import annotations

import os
import unittest
from pathlib import Path
from unittest.mock import patch

import board_memo
import board_phase2
import board_review
import board_store
import board_strategy
import board_voice
from test_board import BoardTestCase


class MemoRenderTests(unittest.TestCase):
    def test_a_memo_over_250_words_is_cut(self) -> None:
        review = {
            "scoreboard": "Web sessions, last 7 days: 32. Target: none. Pace: no target.",
            "openAsks": [{"ask": "Draft the pricing note", "line": "Silence by Friday: go ahead."}],
        }
        text = board_memo.render(
            review, compact="Parents find a Saturday in one search.", stop="Stop carrying items with no owner."
        )
        self.assertFalse(board_voice.over_limit(text, board_voice.MEMO_MAX_WORDS))
        self.assertIn("Web sessions", text)
        self.assertIn("Draft the pricing note", text)
        self.assertIn("Stop carrying", text)
        padded = board_memo.render(
            {
                "scoreboard": " ".join(["unread"] * 400),
                "openAsks": [{"ask": "Draft the pricing note"}],
            },
            compact="Strategy sentence one. Strategy sentence two.",
            stop="Stop carrying items with no owner.",
        )
        self.assertLessEqual(board_voice.word_count(padded), board_voice.MEMO_MAX_WORDS)
        self.assertIn("Draft the pricing note", padded)
        self.assertTrue(padded.endswith("Stop carrying items with no owner."))
        self.assertNotIn("unread unread", padded)


class MemoMailSettingTests(unittest.TestCase):
    def test_memo_module_does_not_import_the_mail_kit(self) -> None:
        text = Path(board_memo.__file__).read_text(encoding="utf-8")
        self.assertNotIn("mail_kit", text)

    def test_memo_mail_defaults_off(self) -> None:
        self.assertFalse(board_phase2.memo_mail({}))
        self.assertFalse(board_phase2.memo_mail({"phase2": {}}))
        self.assertTrue(board_phase2.memo_mail({"phase2": {"memoMail": True}}))
        self.assertFalse(board_phase2.memo_mail({"phase2": {"memoMail": False}}))


class MemoCompileTests(BoardTestCase):
    def test_compile_stores_a_memo_and_send_keeps_the_digest(self) -> None:
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))
        settings = board_store.load_settings(self.table)
        settings["staff"] = board_store.normalize_staff_config({**(settings.get("staff") or {}), "enabled": True})
        settings["review"] = {**(settings.get("review") or {}), "digestTo": "founder@example.com"}
        settings = board_store.save_settings(self.table, settings)
        board_strategy.save(self.table, {"thesis": "Directory first.", "bets": []})
        with (
            patch.object(board_review, "_narrative", return_value="Three parent threads closed."),
            patch("board_github._request", side_effect=AssertionError("compile must not call GitHub")),
        ):
            review = board_review.compile(self.table, settings, "2026-12-11")
        self.assertIn("memo", review)
        self.assertFalse(board_voice.over_limit(review["memo"], board_voice.MEMO_MAX_WORDS))
        self.assertIn("Directory first", review["memo"])
        sent: list[str] = []

        class _Result:
            ok = True
            error = ""
            skipped = ""
            ses_message_id = "ses-1"

        def _send(table, review_doc, digest_to):
            sent.append(str(review_doc.get("memo") or "") + "|" + digest_to)
            return _Result(), "<html>digest</html>"

        with (
            patch("board_mail.sending_enabled", return_value=True),
            patch("board_review_mail.send", _send),
            patch.object(board_review, "_promotion_section", return_value={}),
        ):
            out = board_review.send_digest(self.table, settings, review)
        self.assertTrue(out["ok"])
        self.assertTrue(sent)
        self.assertIn("founder@example.com", sent[0])

        settings["phase2"] = board_phase2.apply_patch(settings.get("phase2"), {"memoMail": True})
        settings = board_store.save_settings(self.table, settings)
        memo_sent: list[str] = []

        def _memo_send(table, review_doc, digest_to):
            memo_sent.append(str(review_doc.get("memo") or ""))
            return _Result(), "<html>memo</html>"

        with (
            patch("board_mail.sending_enabled", return_value=True),
            patch("board_memo.send_mail", _memo_send),
        ):
            memo_out = board_review.send_digest(self.table, settings, review)
        self.assertTrue(memo_out["ok"])
        self.assertTrue(memo_sent)
        self.assertIn("Directory first", memo_sent[0])
