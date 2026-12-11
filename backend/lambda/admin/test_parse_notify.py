"""Unit tests for statement-parse operator email."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

import parse_notify


class TestNotifyRecipients(unittest.TestCase):
    def test_empty_disables(self) -> None:
        with patch.dict("os.environ", {"STATEMENT_PARSE_NOTIFY_EMAIL": ""}, clear=False):
            self.assertEqual(parse_notify.notify_recipients(), [])

    def test_splits_and_dedupes(self) -> None:
        with patch.dict(
            "os.environ",
            {"STATEMENT_PARSE_NOTIFY_EMAIL": "a@example.com, a@example.com, bad, b@x.co"},
            clear=False,
        ):
            self.assertEqual(
                parse_notify.notify_recipients(),
                ["a@example.com", "b@x.co"],
            )


class TestNotifyFromAddress(unittest.TestCase):
    def test_explicit_from_wins(self) -> None:
        with patch.dict(
            "os.environ",
            {
                "STATEMENT_PARSE_NOTIFY_FROM": "statements@inbound.lx-software.com",
                "INBOUND_MAIL_DOMAIN": "other.example",
            },
            clear=False,
        ):
            self.assertEqual(
                parse_notify.notify_from_address(),
                "statements@inbound.lx-software.com",
            )

    def test_builds_from_inbound_domain(self) -> None:
        env = {"INBOUND_MAIL_DOMAIN": "inbound.example.com"}
        with patch.dict("os.environ", env, clear=False):
            # Clear explicit from if a previous test set it in this process.
            with patch.dict("os.environ", {"STATEMENT_PARSE_NOTIFY_FROM": ""}, clear=False):
                self.assertEqual(
                    parse_notify.notify_from_address(),
                    "statements@inbound.example.com",
                )


class TestBuildMessage(unittest.TestCase):
    def test_skips_non_terminal(self) -> None:
        self.assertIsNone(parse_notify.build_parse_notify_message({"status": "processing"}))

    def test_success_includes_lines_and_original_filename(self) -> None:
        with patch.dict(
            "os.environ",
            {"ADMIN_WEB_ORIGIN": "https://admin.lx-software.com"},
            clear=False,
        ):
            subject, body = _nn(
                parse_notify.build_parse_notify_message(
                    {
                        "status": "succeeded",
                        "house": "hillmarton",
                        "jobId": "abc123",
                        "source": "inbound_mail",
                        "addedLines": 4,
                        "s3Keys": ["inbound/hillmarton/" + ("a" * 32) + "/00_KDQ170167_-_Landlord_Statement.pdf"],
                    }
                )
            )
        self.assertEqual(subject, "[LX Software] Statements: parse succeeded (32 Hillmarton)")
        self.assertIn("Lines added: 4", body)
        self.assertIn("KDQ170167_-_Landlord_Statement.pdf", body)
        self.assertNotIn("00_KDQ", body)
        self.assertIn("inbound email", body)
        self.assertIn("https://admin.lx-software.com", body)

    def test_success_describes_each_ingested_line(self) -> None:
        _subject, body = _nn(
            parse_notify.build_parse_notify_message(
                {
                    "status": "succeeded",
                    "house": "morrison",
                    "jobId": "job-detail",
                    "source": "inbound_mail",
                    "addedLines": 2,
                    "s3Keys": ["inbound/morrison/" + ("e" * 32) + "/00_november.pdf"],
                    "addedLineSummaries": [
                        {
                            "dateUtc": "2026-11-01T00:00:00.000Z",
                            "type": "income",
                            "description": "Rent received",
                            "grossAmount": 15000,
                            "currency": "HKD",
                        },
                        {
                            "dateUtc": "2026-11-05T12:30:00.000Z",
                            "type": "expenditure",
                            "description": "Water rates",
                            "grossAmount": 120.5,
                            "currency": "HKD",
                        },
                    ],
                }
            )
        )
        self.assertLess(body.index("Files:"), body.index("Lines added:"))
        self.assertLess(body.index("Lines added:"), body.index("Ingested lines:"))
        self.assertIn("2026-11-01 · income · HKD 15000.00 · Rent received", body)
        self.assertIn("2026-11-05 · expenditure · HKD 120.50 · Water rates", body)

    def test_success_omits_ingested_list_when_nothing_was_added(self) -> None:
        _subject, body = _nn(
            parse_notify.build_parse_notify_message(
                {
                    "status": "succeeded",
                    "house": "morrison",
                    "jobId": "job-empty",
                    "source": "inbound_mail",
                    "addedLines": 0,
                    "addedLineSummaries": [],
                    "skippedExistingAssetKeys": ["inbound/morrison/batch/00_advice-note.pdf"],
                }
            )
        )
        self.assertIn("Lines added: 0", body)
        self.assertNotIn("Ingested lines:", body)

    def test_success_truncates_a_long_ingested_list(self) -> None:
        summaries = [
            {
                "dateUtc": f"2026-01-{(i % 28) + 1:02d}T00:00:00.000Z",
                "type": "expenditure",
                "description": f"Line {i}",
                "grossAmount": float(i + 1),
                "currency": "GBP",
            }
            for i in range(45)
        ]
        _subject, body = _nn(
            parse_notify.build_parse_notify_message(
                {
                    "status": "succeeded",
                    "house": "lxSoftware",
                    "jobId": "job-many",
                    "source": "api",
                    "addedLines": 45,
                    "addedLineSummaries": summaries,
                }
            )
        )
        self.assertIn("Ingested lines:", body)
        self.assertIn("Line 0", body)
        self.assertIn("Line 39", body)
        self.assertNotIn("Line 40", body)
        self.assertIn("… and 5 more", body)

    def test_success_truncates_long_descriptions(self) -> None:
        long_desc = "A" * 200
        _subject, body = _nn(
            parse_notify.build_parse_notify_message(
                {
                    "status": "succeeded",
                    "house": "morrison",
                    "jobId": "job-long-desc",
                    "source": "api",
                    "addedLines": 1,
                    "addedLineSummaries": [
                        {
                            "dateUtc": "2026-11-01T00:00:00.000Z",
                            "type": "income",
                            "description": long_desc,
                            "grossAmount": 10,
                            "currency": "HKD",
                        }
                    ],
                }
            )
        )
        self.assertIn("A" * 119 + "…", body)
        self.assertNotIn("A" * 120, body)

    def test_success_and_more_uses_added_lines_count(self) -> None:
        """Cap note follows Lines added even if a summary row is missing."""
        summaries = [
            {
                "dateUtc": f"2026-01-{(i % 28) + 1:02d}T00:00:00.000Z",
                "type": "expenditure",
                "description": f"Line {i}",
                "grossAmount": float(i + 1),
                "currency": "GBP",
            }
            for i in range(40)
        ]
        _subject, body = _nn(
            parse_notify.build_parse_notify_message(
                {
                    "status": "succeeded",
                    "house": "lxSoftware",
                    "jobId": "job-gap",
                    "source": "api",
                    "addedLines": 45,
                    "addedLineSummaries": summaries,
                }
            )
        )
        self.assertLess(body.index("Lines added:"), body.index("… and 5 more"))

    def test_success_shows_question_mark_for_unknown_amount(self) -> None:
        _subject, body = _nn(
            parse_notify.build_parse_notify_message(
                {
                    "status": "succeeded",
                    "house": "morrison",
                    "jobId": "job-q",
                    "source": "api",
                    "addedLines": 1,
                    "addedLineSummaries": [
                        {
                            "dateUtc": "2026-11-01T00:00:00.000Z",
                            "type": "income",
                            "description": "Odd row",
                            "grossAmount": None,
                            "currency": "HKD",
                        }
                    ],
                }
            )
        )
        self.assertIn("HKD ? · Odd row", body)

    def test_failure_includes_error(self) -> None:
        subject, body = _nn(
            parse_notify.build_parse_notify_message(
                {
                    "status": "failed",
                    "house": "lxSoftware",
                    "jobId": "job-9",
                    "source": "api",
                    "errorMessage": "OpenRouter request failed with status 400",
                    "s3Keys": ["uploads/sub/x/invoice.pdf"],
                }
            )
        )
        self.assertEqual(subject, "[LX Software] Statements: parse failed (LX Software)")
        self.assertLess(body.index("Files:"), body.index("Error:"))
        self.assertIn("Error: OpenRouter request failed with status 400", body)
        self.assertIn("admin upload", body)
        self.assertIn("invoice.pdf", body)

    def test_success_mentions_a_repeated_filename(self) -> None:
        subject, body = _nn(
            parse_notify.build_parse_notify_message(
                {
                    "status": "succeeded",
                    "house": "morrison",
                    "jobId": "job-repeat",
                    "source": "inbound_mail",
                    "addedLines": 2,
                    "s3Keys": ["inbound/morrison/" + ("d" * 32) + "/00_advice-note.pdf"],
                    "duplicateBasenames": ["00_advice-note.pdf"],
                    "duplicateBasenameContent": "same",
                }
            )
        )
        self.assertEqual(subject, "[LX Software] Statements: parse succeeded (The Morrison)")
        self.assertNotIn("(repeated filename)", subject)
        self.assertLess(body.index("Files:"), body.index("Lines added:"))
        self.assertLess(body.index("Lines added:"), body.index("Repeated filename:"))
        self.assertIn("Repeated filename: 00_advice-note.pdf", body)
        self.assertIn("same size and S3 etag", body)
        self.assertIn("Lines added: 2", body)

    def test_success_says_when_the_exact_file_was_skipped(self) -> None:
        _subject, body = _nn(
            parse_notify.build_parse_notify_message(
                {
                    "status": "succeeded",
                    "house": "morrison",
                    "jobId": "job-skip",
                    "source": "inbound_mail",
                    "addedLines": 0,
                    "duplicateBasenames": ["00_advice-note.pdf"],
                    "duplicateBasenameContent": "same",
                    "skippedExistingAssetKeys": ["inbound/morrison/batch/00_advice-note.pdf"],
                }
            )
        )
        self.assertIn("Lines added: 0", body)
        self.assertIn("already linked to a statement line", body)

    def test_success_says_when_the_file_differs(self) -> None:
        _subject, body = _nn(
            parse_notify.build_parse_notify_message(
                {
                    "status": "succeeded",
                    "house": "morrison",
                    "jobId": "job-diff",
                    "source": "api",
                    "addedLines": 1,
                    "duplicateBasenames": ["advice-note.pdf"],
                    "duplicateBasenameContent": "different",
                }
            )
        )
        self.assertIn("differs from the earlier import", body)


class TestSend(unittest.TestCase):
    def tearDown(self) -> None:
        parse_notify.reset_ses_client_for_tests()

    def test_no_send_when_unconfigured(self) -> None:
        ses = MagicMock()
        parse_notify._sesv2 = ses
        with patch.dict("os.environ", {"STATEMENT_PARSE_NOTIFY_EMAIL": ""}, clear=False):
            self.assertFalse(
                parse_notify.notify_parse_job_outcome({"status": "succeeded", "jobId": "j", "house": "hillmarton"})
            )
        ses.send_email.assert_not_called()

    def test_sends_simple_email(self) -> None:
        ses = MagicMock()
        parse_notify._sesv2 = ses
        env = {
            "STATEMENT_PARSE_NOTIFY_EMAIL": "ops@example.com",
            "STATEMENT_PARSE_NOTIFY_FROM": "statements@inbound.lx-software.com",
        }
        with patch.dict("os.environ", env, clear=False), patch("http_common._log_event") as logged:
            self.assertTrue(
                parse_notify.notify_parse_job_outcome(
                    {
                        "status": "failed",
                        "jobId": "j1",
                        "house": "hillmarton",
                        "source": "inbound_mail",
                        "errorMessage": "rate limited",
                        "s3Keys": ["inbound/hillmarton/" + ("c" * 32) + "/00_stmt.pdf"],
                    }
                )
            )
        ses.send_email.assert_called_once()
        kwargs = ses.send_email.call_args.kwargs
        self.assertEqual(kwargs["FromEmailAddress"], "statements@inbound.lx-software.com")
        self.assertEqual(kwargs["Destination"]["ToAddresses"], ["ops@example.com"])
        from email import policy
        from email.parser import BytesParser

        raw = kwargs["Content"]["Raw"]["Data"]
        parsed = BytesParser(policy=policy.default).parsebytes(raw)
        self.assertIn("failed", str(parsed["Subject"]))
        self.assertEqual(parsed["From"], "LX Software Statements <statements@inbound.lx-software.com>")
        self.assertTrue(str(parsed["X-LX-Mail"]).startswith("lx.statements.parse-result;"))
        sent = [call.kwargs for call in logged.call_args_list]
        self.assertIn({"job_id": "j1"}, [{k: row.get(k) for k in ("job_id",)} for row in sent])
        self.assertTrue(any(row.get("tag") == "parse_job_notify_sent" and row.get("job_id") == "j1" for row in sent))
        self.assertNotIn("ops@example.com", str(sent))

    def test_ses_error_does_not_raise(self) -> None:
        ses = MagicMock()
        ses.send_email.side_effect = RuntimeError("sandbox")
        parse_notify._sesv2 = ses
        with patch.dict(
            "os.environ",
            {"STATEMENT_PARSE_NOTIFY_EMAIL": "ops@example.com"},
            clear=False,
        ):
            self.assertFalse(
                parse_notify.notify_parse_job_outcome({"status": "succeeded", "jobId": "j", "house": "morrison"})
            )


class TestWorkerNotifyHook(unittest.TestCase):
    def test_quiet_wrapper_swallows_errors(self) -> None:
        import parse_jobs

        with patch("parse_notify.notify_parse_job_outcome", side_effect=RuntimeError("boom")):
            parse_jobs._notify_parse_job_quietly({"status": "failed", "jobId": "x", "house": "hillmarton"})


class TestAddedLineSummaries(unittest.TestCase):
    def test_keeps_row_when_amount_is_missing(self) -> None:
        import parse_statement as parse_statement_mod

        out = parse_statement_mod._added_line_summaries(
            [
                {
                    "dateUtc": "2026-11-01T00:00:00.000Z",
                    "type": "income",
                    "description": "No amount",
                    "grossAmount": None,
                    "currency": "HKD",
                }
            ]
        )
        self.assertEqual(len(out), 1)
        self.assertIsNone(out[0]["grossAmount"])
        self.assertEqual(out[0]["description"], "No amount")

    def test_does_not_coerce_string_amounts(self) -> None:
        import parse_statement as parse_statement_mod

        out = parse_statement_mod._added_line_summaries(
            [
                {
                    "dateUtc": "2026-11-01T00:00:00.000Z",
                    "type": "income",
                    "description": "Text amount",
                    "grossAmount": "12.5",
                    "currency": "HKD",
                }
            ]
        )
        self.assertEqual(len(out), 1)
        self.assertIsNone(out[0]["grossAmount"])


if __name__ == "__main__":
    unittest.main()

from typing import TypeVar

_T = TypeVar("_T")


def _nn(value: _T | None) -> _T:
    assert value is not None
    return value
