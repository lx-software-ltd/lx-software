"""House Finance sheet versions: append on change, hide on delete, read back."""

from __future__ import annotations

import json
import os
import unittest
import uuid
from typing import Any
from unittest.mock import patch

from test_support import FakeTable, install_aws_stubs

install_aws_stubs()

import finance_history  # noqa: E402
import runtime  # noqa: E402
from ddb_convert import _from_ddb_nested, _to_ddb_nested  # noqa: E402
from finance_history import CONFLICT_MESSAGE, PERCENTS_ID, _canon  # noqa: E402
from finance_store import _finance_sheet_ddb_key  # noqa: E402
from http_call import http_call  # noqa: E402

ENV = {
    "RECORDS_TABLE_NAME": "records-test",
    "AUDIT_LOG_TABLE_NAME": "audit-test",
    "ASSETS_BUCKET_NAME": "assets-test",
}
CUSTOM_ID = "__custom__" + str(uuid.UUID("11111111-1111-4111-8111-111111111111"))


def _admin(path: str, method: str = "GET", body: dict | None = None, query: dict | None = None) -> dict:
    event: dict[str, Any] = {
        "requestContext": {
            "http": {"method": method, "path": path},
            "requestId": "req-fin-1",
            "authorizer": {"jwt": {"claims": {"sub": "admin-sub", "cognito:groups": "[admin]"}}},
        }
    }
    if body is not None:
        event["body"] = json.dumps(body)
    if query is not None:
        event["queryStringParameters"] = query
    return event


def _partner(path: str, method: str = "GET", key_ctx: dict | None = None, query: dict | None = None) -> dict:
    event: dict[str, Any] = {
        "requestContext": {
            "http": {"method": method, "path": path},
            "requestId": "req-fin-1",
            "authorizer": {"lambda": key_ctx or {"keyId": "k1", "scopes": ["finance"]}},
        }
    }
    if query is not None:
        event["queryStringParameters"] = query
    return event


def _income(amount: float = 100, row_id: str = "i1") -> dict:
    return {
        "incomeRecords": [
            {
                "id": row_id,
                "category": "Salary",
                "description": "Pay",
                "amount": amount,
                "currency": "HKD",
                "amountPeriod": "month",
            }
        ]
    }


def _expense(tax: float = 0) -> dict:
    return {
        "expenseRecords": [
            {
                "id": "e1",
                "category": "Utility",
                "description": "Power",
                "amount": 50,
                "currency": "HKD",
                "isAllocate": False,
            }
        ],
        "expenseIncomeAllocationPercents": {
            "taxOnIncomePercent": tax,
            "investmentOnIncomePercent": 0,
            "savingOnIncomePercent": 0,
        },
    }


def _investment(amount: float = 100) -> dict:
    return {
        "investmentRecords": [
            {
                "id": "x1",
                "category": "ETF",
                "assetType": "Liquid",
                "provider": "Broker",
                "principalAmount": amount,
                "currency": "HKD",
            }
        ]
    }


SHEETS = {
    "income": ("/v1/admin/finance/income", _income()),
    "expenses": ("/v1/admin/finance/expenses", _expense()),
    "investments": ("/v1/admin/finance/investments", _investment()),
    "savings": (
        "/v1/admin/finance/savings",
        {
            "savingsRecords": [
                {
                    "id": "s1",
                    "deposit": "Bank",
                    "assetType": "Fixed",
                    "description": "",
                    "value": 100,
                    "currency": "HKD",
                }
            ]
        },
    ),
    "pension": (
        "/v1/admin/finance/pension",
        {"pensionRecords": [{"id": "p1", "fund": "Fund", "description": "", "value": 100, "currency": "HKD"}]},
    ),
    "accounts": (
        "/v1/admin/finance/accounts",
        {
            "accountRecords": [
                {
                    "id": "a1",
                    "description": "Cash",
                    "accountType": "Bank Account",
                    "billingCycleDay": 1,
                    "recordedValue": 100,
                    "currency": "HKD",
                }
            ]
        },
    ),
    "liabilities": (
        "/v1/admin/finance/liabilities",
        {
            "liabilityRecords": [
                {
                    "id": "l1",
                    "description": "Loan",
                    "liabilityType": "Loan",
                    "outstandingBalance": 100,
                    "currency": "HKD",
                }
            ]
        },
    ),
    "allocations": (
        "/v1/admin/finance/allocations",
        {
            "allocationRecords": [
                {"expenseId": CUSTOM_ID, "description": "Custom", "currency": "HKD", "accumulatedAmount": 10}
            ]
        },
    ),
}


class _FlakyTable(FakeTable):
    def __init__(self, fails: int, reason: str = "TransactionConflict") -> None:
        super().__init__()
        self.fails = fails
        self.attempts = 0
        inner = self.transact_write

        def wrapped(ops: list) -> None:
            self.attempts += 1
            if self.attempts <= self.fails:
                body = {
                    "Error": {"Code": "TransactionCanceledException", "Message": "conflict"},
                    "CancellationReasons": [{"Code": reason}, {"Code": "None"}],
                }
                exc = finance_history.ClientError(body, "TransactWriteItems")
                exc.response = body  # type: ignore[attr-defined]
                raise exc
            inner(ops)

        self.transact_write = wrapped


class FinanceHistoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.table = FakeTable()
        self._bind(self.table)

    def _bind(self, table: FakeTable) -> None:
        patcher = patch.object(runtime, "_ddb")
        mock = patcher.start()
        self.addCleanup(patcher.stop)
        mock.Table.return_value = table
        env = patch.dict(os.environ, ENV, clear=False)
        env.start()
        self.addCleanup(env.stop)

    def _call(self, event: dict, *, raw: bool = False) -> tuple[int, dict]:
        out = http_call(event, raw=raw)
        body = json.loads(out["body"]) if out.get("body") else {}
        return out["statusCode"], body

    def _put(self, path: str, body: dict) -> dict:
        status, payload = self._call(_admin(path, "PUT", body))
        self.assertEqual(status, 200, payload)
        return payload

    def _history(self, sheet: str, **query: Any) -> dict:
        status, payload = self._call(_admin("/v1/admin/finance/history", query={"sheet": sheet, **query}))
        self.assertEqual(status, 200, payload)
        return payload

    def _versions(self, sheet: str) -> list[dict]:
        rows = [_from_ddb_nested(item) for item in self.table.items.values() if item.get("pk") == f"FINHIST#{sheet}"]
        return sorted(rows, key=lambda row: (int(row["revision"]), str(row["recordId"])))

    def test_each_sheet_records_one_create_and_ignores_the_same_save(self) -> None:
        for sheet, (path, body) in SHEETS.items():
            with self.subTest(sheet=sheet):
                self.table.items.clear()
                self._put(path, body)
                first = self._history(sheet, limit=200)
                self.assertGreaterEqual(len(first["items"]), 1)
                self.assertTrue(all(item["action"] == "created" for item in first["items"]))
                self.assertEqual(first["revision"], 1)
                again = json.loads(json.dumps(body).replace(": 100", ": 100.0"))
                self._put(path, again)
                second = self._history(sheet, limit=200)
                self.assertEqual(len(second["items"]), len(first["items"]))
                self.assertEqual(second["revision"], first["revision"])

    def test_row_order_is_not_a_change_and_a_delete_stays_in_history(self) -> None:
        first = _income(100, "i1")["incomeRecords"][0]
        second = _income(40, "i2")["incomeRecords"][0]
        second["description"] = "Bonus"
        self._put("/v1/admin/finance/income", {"incomeRecords": [first, second]})
        self._put("/v1/admin/finance/income", {"incomeRecords": [second, first]})
        self.assertEqual(len(self._versions("income")), 2)
        self._put("/v1/admin/finance/income", {"incomeRecords": [first]})
        status, overview = self._call(_admin("/v1/admin/finance"))
        self.assertEqual(status, 200)
        self.assertEqual([row["id"] for row in overview["incomeRecords"]], ["i1"])
        deleted = [row for row in self._versions("income") if row["action"] == "deleted"]
        self.assertEqual(len(deleted), 1)
        self.assertEqual(deleted[0]["recordId"], "i2")
        self.assertNotIn("record", deleted[0])

    def test_expense_percent_change_and_allocation_delete(self) -> None:
        self._put("/v1/admin/finance/expenses", _expense(0))
        self._put("/v1/admin/finance/expenses", _expense(12.5))
        updated = [row for row in self._history("expenses", limit=20)["items"] if row["action"] == "updated"]
        self.assertEqual(len(updated), 1)
        self.assertEqual(updated[0]["recordId"], PERCENTS_ID)
        change = updated[0]["changes"]["taxOnIncomePercent"]
        self.assertEqual(float(change["from"]), 0.0)
        self.assertEqual(float(change["to"]), 12.5)
        self._put("/v1/admin/finance/allocations", SHEETS["allocations"][1])
        self._put("/v1/admin/finance/allocations", {"allocationRecords": []})
        actions = [row["action"] for row in self._versions("allocations")]
        self.assertEqual(actions, ["created", "deleted"])
        self.assertEqual(self._versions("allocations")[0]["record"]["expenseId"], CUSTOM_ID)

    def test_untracked_sheet_baselines_the_stored_row(self) -> None:
        seed = _investment(100)["investmentRecords"][0]
        self.table.put_item(Item={**_finance_sheet_ddb_key("investments"), **_to_ddb_nested({"records": [seed]})})
        changed = dict(seed)
        changed["principalAmount"] = 250
        self._put("/v1/admin/finance/investments", {"investmentRecords": [changed]})
        found = [(row["action"], row["revision"]) for row in self._versions("investments")]
        self.assertEqual(found, [("baseline", 0), ("updated", 1)])

    def test_replay_matches_the_current_rows_including_a_resync(self) -> None:
        self._put("/v1/admin/finance/investments", _investment(100))
        key = _finance_sheet_ddb_key("investments")
        stored = _from_ddb_nested(self.table.items[FakeTable._key(key)])
        stored.pop("rev", None)
        stored.pop("pk", None)
        stored.pop("sk", None)
        stored["records"][0]["principalAmount"] = 150
        self.table.put_item(Item={**key, **_to_ddb_nested(stored)})
        self._put("/v1/admin/finance/investments", _investment(200))
        versions = self._versions("investments")
        sources = [(row["revision"], row["source"]) for row in versions]
        self.assertIn((2, "resync"), sources)
        self.assertIn((3, "admin-api"), sources)
        folded: dict[str, dict] = {}
        for row in versions:
            if row["action"] == "deleted":
                folded.pop(row["recordId"], None)
            elif isinstance(row.get("record"), dict):
                folded[row["recordId"]] = {
                    name: _canon(value) for name, value in row["record"].items() if name != "lastUpdated"
                }
        status, overview = self._call(_admin("/v1/admin/finance"))
        self.assertEqual(status, 200)
        current = {
            row["id"]: {name: _canon(value) for name, value in row.items() if name != "lastUpdated"}
            for row in overview["investmentRecords"]
        }
        self.assertEqual(folded, current)
        self.assertEqual(folded["x1"]["principalAmount"], 200)

    def test_one_hundred_creates_span_two_revisions(self) -> None:
        rows = []
        for number in range(100):
            row = _income(number + 1, f"i{number:03d}")["incomeRecords"][0]
            rows.append(row)
        self._put("/v1/admin/finance/income", {"incomeRecords": rows})
        versions = self._versions("income")
        self.assertEqual({row["revision"] for row in versions}, {1, 2})
        self.assertEqual(len(versions), 100)
        folded = {row["recordId"]: row["record"]["id"] for row in versions}
        self.assertEqual(len(folded), 100)

    def test_a_transient_conflict_retries_and_a_lost_revision_returns_409(self) -> None:
        flaky = _FlakyTable(2)
        self._bind(flaky)
        self._put("/v1/admin/finance/income", _income())
        self.assertEqual(flaky.attempts, 3)
        blocked = _FlakyTable(3, "ConditionalCheckFailed")
        self._bind(blocked)
        status, payload = self._call(_admin("/v1/admin/finance/income", "PUT", _income()))
        self.assertEqual(status, 409)
        self.assertEqual(payload["message"], CONFLICT_MESSAGE)
        self.assertEqual(blocked.attempts, 1)
        self.assertNotIn(FakeTable._key(_finance_sheet_ddb_key("income")), blocked.items)

    def test_history_query_filters_order_and_pages(self) -> None:
        self._put("/v1/admin/finance/investments", _investment(100))
        self._put("/v1/admin/finance/investments", _investment(180))
        status, bad = self._call(_admin("/v1/admin/finance/history", query={"sheet": "houses"}))
        self.assertEqual(status, 400)
        self.assertIn("sheet", bad["message"])
        rejected = (
            {"limit": "0"},
            {"since": "yesterday"},
            {"since": "2026-12-01T00:00:00Z", "until": "2026-01-01T00:00:00Z"},
            {"cursor": "%%%"},
        )
        for bad_query in rejected:
            status, _payload = self._call(
                _admin("/v1/admin/finance/history", query={"sheet": "investments", **bad_query})
            )
            self.assertEqual(status, 400, bad_query)
        one = self._history("investments", recordId="x1", afterRevision=0)
        self.assertTrue(all(item["recordId"] == "x1" and item["revision"] > 0 for item in one["items"]))
        changed = one["items"][0]["changedAt"]
        window = self._history("investments", since=changed, until=changed)
        self.assertGreaterEqual(len(window["items"]), 1)
        self.assertEqual(self._history("investments", since="2099-01-01T00:00:00Z")["items"], [])
        desc = self._history("investments", order="desc")
        self.assertGreaterEqual(desc["items"][0]["revision"], desc["items"][-1]["revision"])
        seen: list[dict] = []
        cursor = None
        for _page in range(10):
            page_query: dict[str, Any] = {"limit": 1}
            if cursor:
                page_query["cursor"] = cursor
            page = self._history("investments", **page_query)
            seen.extend(page["items"])
            cursor = page.get("nextCursor")
            if not cursor:
                break
        self.assertEqual(len(seen), len(self._versions("investments")))
        status, raw = self._call(
            _admin("/v1/admin/finance/history", query={"sheet": "investments", "limit": "1"}), raw=True
        )
        self.assertEqual(status, 200)
        self.assertIn("record_id", raw["items"][0])
        self.assertIn("changed_at", raw["items"][0])
        self.assertIn("next_cursor", raw)
        self.assertIn("principal_amount", raw["items"][0]["record"])

    def test_partner_read_and_record_scan(self) -> None:
        self._put("/v1/admin/finance/investments", _investment())
        status, body = self._call(_partner("/v1/partner/finance/history", query={"sheet": "investments"}))
        self.assertEqual(status, 200)
        self.assertEqual(body["sheet"], "investments")
        status, legacy = self._call(
            _partner(
                "/v1/partner/finance/history", key_ctx={"keyId": "k1", "scope": "read"}, query={"sheet": "investments"}
            )
        )
        self.assertEqual(status, 200)
        self.assertEqual(legacy["revision"], body["revision"])
        status, _denied = self._call(
            _partner(
                "/v1/partner/finance/history",
                key_ctx={"keyId": "k1", "scopes": ["lxsoftware-linkedin"]},
                query={"sheet": "investments"},
            )
        )
        self.assertEqual(status, 404)
        status, denied = self._call(
            _partner("/v1/partner/finance/history", method="PUT", query={"sheet": "investments"})
        )
        self.assertEqual(status, 403)
        self.assertEqual(denied["reason"], "not_allowlisted")
        status, _records = self._call(_admin("/v1/admin/records"))
        self.assertEqual(status, 200)
        scan = self.table.scan_calls[-1]
        self.assertIn(":finhist", scan["FilterExpression"])
        self.assertEqual(scan["ExpressionAttributeValues"][":finhist"], "FINHIST#")


if __name__ == "__main__":
    unittest.main()
