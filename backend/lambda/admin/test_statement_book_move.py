"""Move an expenditure line between editable statement books."""

from __future__ import annotations

import json
import unittest
from typing import Any
from unittest.mock import patch

from test_support import FakeTable, install_aws_stubs

install_aws_stubs()

import runtime  # noqa: E402
from ddb_convert import _from_ddb_nested  # noqa: E402
from http_call import http_call  # noqa: E402
from statement_book_move import MoveExpenseError, move_statement_expense  # noqa: E402

ENV = {
    "RECORDS_TABLE_NAME": "records-test",
    "AUDIT_LOG_TABLE_NAME": "audit-test",
    "ASSETS_BUCKET_NAME": "assets-test",
}

EXPENSE = {
    "id": "lx-2",
    "dateUtc": "2026-05-08T00:00:00.000Z",
    "type": "expenditure",
    "description": "Company secretary annual fee",
    "netAmount": 3800,
    "vat": 0,
    "grossAmount": 3800,
    "currency": "HKD",
    "sourceAssetKeys": ["uploads/admin-sub/fee.pdf"],
}
GAIN = {
    "id": "lx-1",
    "dateUtc": "2026-05-01T00:00:00.000Z",
    "type": "income",
    "description": "Consulting",
    "netAmount": 48000,
    "vat": 0,
    "grossAmount": 48000,
    "currency": "HKD",
}


def _store(table: FakeTable, book: str, lines: list[dict[str, Any]], *, rev: str | None = None) -> None:
    item: dict[str, Any] = {
        "pk": f"FINANCE#book#{book}",
        "sk": "STATE",
        "defaultCurrency": "HKD",
        "float": {"amount": 12, "currency": "HKD"},
        "lines": lines,
    }
    if rev is not None:
        item["rev"] = rev
    table.put_item(Item=item)


def _lines(table: FakeTable, book: str) -> list[dict[str, Any]]:
    item = table.items.get((f"FINANCE#book#{book}", "STATE"))
    if not item:
        return []
    nested = _from_ddb_nested(item)
    return list(nested["lines"])


class MoveExpenseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.table = FakeTable()
        _store(self.table, "lxSoftware", [GAIN, EXPENSE])
        _store(self.table, "siuTinDei", [])

    def test_moves_expense_to_an_empty_finding_alpha_book(self) -> None:
        result = move_statement_expense(self.table, "lxSoftware", "findingAlpha", "lx-2")
        self.assertEqual(result["line"]["description"], "Company secretary annual fee")
        self.assertEqual(result["line"]["sourceAssetKeys"], ["uploads/admin-sub/fee.pdf"])
        self.assertEqual([line["id"] for line in _lines(self.table, "lxSoftware")], ["lx-1"])
        moved = _lines(self.table, "findingAlpha")
        self.assertEqual(moved[0]["id"], "lx-2")
        self.assertEqual(moved[0]["grossAmount"], 3800)
        self.assertEqual(
            _from_ddb_nested(self.table.items[("FINANCE#book#lxSoftware", "STATE")])["float"]["amount"], 12
        )

    def test_moves_expense_onto_siu_tin_dei(self) -> None:
        move_statement_expense(self.table, "lxSoftware", "siuTinDei", "lx-2")
        self.assertEqual([line["id"] for line in _lines(self.table, "siuTinDei")], ["lx-2"])
        self.assertEqual([line["id"] for line in _lines(self.table, "lxSoftware")], ["lx-1"])

    def test_refuses_a_gain(self) -> None:
        with self.assertRaises(MoveExpenseError) as caught:
            move_statement_expense(self.table, "lxSoftware", "findingAlpha", "lx-1")
        self.assertEqual(caught.exception.status, 400)
        self.assertIn("Only an expense", str(caught.exception))
        self.assertEqual([line["id"] for line in _lines(self.table, "lxSoftware")], ["lx-1", "lx-2"])

    def test_refuses_evolve_sprouts(self) -> None:
        _store(self.table, "evolveSprouts", [EXPENSE])
        with self.assertRaises(MoveExpenseError) as caught:
            move_statement_expense(self.table, "evolveSprouts", "lxSoftware", "lx-2")
        self.assertEqual(caught.exception.status, 403)
        self.assertIn("Evolve Sprouts", str(caught.exception))
        with self.assertRaises(MoveExpenseError) as caught_dest:
            move_statement_expense(self.table, "lxSoftware", "evolveSprouts", "lx-2")
        self.assertEqual(caught_dest.exception.status, 403)

    def test_missing_line_and_duplicate_id(self) -> None:
        with self.assertRaises(MoveExpenseError) as missing:
            move_statement_expense(self.table, "lxSoftware", "findingAlpha", "missing")
        self.assertEqual(missing.exception.status, 404)
        _store(self.table, "findingAlpha", [EXPENSE])
        with self.assertRaises(MoveExpenseError) as duplicate:
            move_statement_expense(self.table, "lxSoftware", "findingAlpha", "lx-2")
        self.assertEqual(duplicate.exception.status, 409)

    def test_same_book_and_unknown_book(self) -> None:
        with self.assertRaises(MoveExpenseError) as same:
            move_statement_expense(self.table, "lxSoftware", "lxSoftware", "lx-2")
        self.assertEqual(same.exception.status, 400)
        with self.assertRaises(MoveExpenseError) as house:
            move_statement_expense(self.table, "hillmarton", "lxSoftware", "lx-2")
        self.assertEqual(house.exception.status, 400)
        self.assertIn("Finding Alpha", str(house.exception))

    def test_a_failed_transaction_leaves_both_books(self) -> None:
        def fail(_ops: list[dict[str, Any]]) -> None:
            from statement_book_move import ClientError

            body = {
                "Error": {"Code": "TransactionCanceledException", "Message": "conflict"},
                "CancellationReasons": [{"Code": "ConditionalCheckFailed"}, {"Code": "None"}],
            }
            exc = ClientError(body, "TransactWriteItems")
            exc.response = body  # type: ignore[attr-defined]
            raise exc

        self.table.transact_write = fail
        with self.assertRaises(MoveExpenseError) as caught:
            move_statement_expense(self.table, "lxSoftware", "siuTinDei", "lx-2")
        self.assertEqual(caught.exception.status, 409)
        self.assertEqual([line["id"] for line in _lines(self.table, "lxSoftware")], ["lx-1", "lx-2"])
        self.assertEqual(_lines(self.table, "siuTinDei"), [])

        def conflict(_ops: list[dict[str, Any]]) -> None:
            from statement_book_move import ClientError

            body = {
                "Error": {"Code": "TransactionCanceledException", "Message": "conflict"},
                "CancellationReasons": [{"Code": "TransactionConflict"}, {"Code": "None"}],
            }
            exc = ClientError(body, "TransactWriteItems")
            exc.response = body  # type: ignore[attr-defined]
            raise exc

        self.table.transact_write = conflict
        with self.assertRaises(MoveExpenseError) as raced:
            move_statement_expense(self.table, "lxSoftware", "findingAlpha", "lx-2")
        self.assertEqual(raced.exception.status, 409)

    def test_refuses_a_book_that_already_has_a_revision(self) -> None:
        _store(self.table, "lxSoftware", [GAIN, EXPENSE], rev="1")
        with self.assertRaises(MoveExpenseError) as caught:
            move_statement_expense(self.table, "lxSoftware", "findingAlpha", "lx-2")
        self.assertEqual(caught.exception.status, 409)
        self.assertEqual([line["id"] for line in _lines(self.table, "lxSoftware")], ["lx-1", "lx-2"])
        self.assertNotIn(("FINANCE#book#findingAlpha", "STATE"), self.table.items)


class MoveExpenseHttpTests(unittest.TestCase):
    def setUp(self) -> None:
        self.table = FakeTable()
        _store(self.table, "lxSoftware", [GAIN, EXPENSE])
        patcher = patch.object(runtime, "_ddb")
        mock_ddb = patcher.start()
        self.addCleanup(patcher.stop)
        mock_ddb.Table.return_value = self.table
        env = patch.dict("os.environ", ENV, clear=False)
        env.start()
        self.addCleanup(env.stop)

    @staticmethod
    def _event(path: str, method: str = "GET", body: dict | None = None) -> dict:
        event: dict[str, Any] = {
            "requestContext": {
                "http": {"method": method, "path": path},
                "requestId": "req-move-1",
                "authorizer": {"jwt": {"claims": {"sub": "admin-sub", "cognito:groups": "[admin]"}}},
            }
        }
        if body is not None:
            event["body"] = json.dumps(body)
        return event

    def test_get_finding_alpha_starts_empty(self) -> None:
        out = http_call(self._event("/v1/admin/finding-alpha"), None)
        self.assertEqual(out["statusCode"], 200)
        self.assertEqual(json.loads(out["body"])["data"]["lines"], [])

    def test_post_moves_the_line(self) -> None:
        out = http_call(
            self._event(
                "/v1/admin/finance/move-expense",
                method="POST",
                body={"from": "lxSoftware", "to": "findingAlpha", "lineId": "lx-2"},
            ),
            None,
        )
        self.assertEqual(out["statusCode"], 200)
        body = json.loads(out["body"])
        self.assertEqual(body["from"], "lxSoftware")
        self.assertEqual(body["line"]["id"], "lx-2")
        self.assertEqual([line["id"] for line in _lines(self.table, "findingAlpha")], ["lx-2"])
        self.assertEqual([line["id"] for line in _lines(self.table, "lxSoftware")], ["lx-1"])
