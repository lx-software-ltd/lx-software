"""Review fixes for House Finance sheet history."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from typing import Any
from unittest.mock import patch

from test_support import FakeTable, install_aws_stubs

install_aws_stubs()

import finance_history  # noqa: E402
import runtime  # noqa: E402
from ddb_convert import _from_ddb_nested, _to_ddb_nested  # noqa: E402
from finance_history import CONFLICT_MESSAGE, PARTIAL_MESSAGE, _duplicate_record_id  # noqa: E402
from finance_store import _finance_sheet_ddb_key  # noqa: E402
from http_call import http_call  # noqa: E402
from http_common import _encode_cursor  # noqa: E402

ENV = {
    "RECORDS_TABLE_NAME": "records-test",
    "AUDIT_LOG_TABLE_NAME": "audit-test",
    "ASSETS_BUCKET_NAME": "assets-test",
}
LAMBDA = os.path.dirname(os.path.abspath(__file__))


def _admin(path: str, method: str = "GET", body: dict | None = None, query: dict | None = None) -> dict:
    event: dict[str, Any] = {
        "requestContext": {
            "http": {"method": method, "path": path},
            "requestId": "req-fin-fix",
            "authorizer": {"jwt": {"claims": {"sub": "admin-sub", "cognito:groups": "[admin]"}}},
        }
    }
    if body is not None:
        event["body"] = json.dumps(body)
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


class _Spy(FakeTable):
    def __init__(self) -> None:
        super().__init__()
        self.gets: list[dict[str, Any]] = []
        self.queries: list[dict[str, Any]] = []

    def get_item(self, Key: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
        self.gets.append(kwargs)
        return super().get_item(Key, **kwargs)

    def query(self, **kwargs: Any) -> dict[str, Any]:
        self.queries.append(kwargs)
        return super().query(**kwargs)


class FinanceHistoryFixTests(unittest.TestCase):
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

    def _call(self, event: dict) -> tuple[int, dict]:
        out = http_call(event)
        body = json.loads(out["body"]) if out.get("body") else {}
        return out["statusCode"], body

    def _put(self, body: dict, table: FakeTable | None = None) -> dict:
        if table is not None:
            self._bind(table)
        status, payload = self._call(_admin("/v1/admin/finance/income", "PUT", body))
        self.assertEqual(status, 200, payload)
        return payload

    def _history(self, **query: Any) -> dict:
        status, payload = self._call(_admin("/v1/admin/finance/history", query={"sheet": "income", **query}))
        self.assertEqual(status, 200, payload)
        return payload

    def test_a_lost_revision_does_not_overwrite_the_newer_sheet(self) -> None:
        planted = FakeTable()
        attempts = {"n": 0}
        inner = planted.transact_write

        def wrapped(ops: list) -> None:
            attempts["n"] += 1
            key = _finance_sheet_ddb_key("income")
            planted.items[FakeTable._key(key)] = {
                **key,
                **_to_ddb_nested({"records": [{"id": "other", "amount": 1}], "rev": 9}),
            }
            inner(ops)

        planted.transact_write = wrapped
        self._bind(planted)
        status, payload = self._call(_admin("/v1/admin/finance/income", "PUT", _income()))
        self.assertEqual(status, 409)
        self.assertEqual(payload["message"], CONFLICT_MESSAGE)
        self.assertEqual(attempts["n"], 1)
        stored = _from_ddb_nested(planted.items[FakeTable._key(_finance_sheet_ddb_key("income"))])
        self.assertEqual(stored["records"][0]["id"], "other")

    def test_duplicate_ids_are_rejected_for_every_sheet(self) -> None:
        labels = {
            "income": "incomeRecords",
            "expenses": "expenseRecords",
            "investments": "investmentRecords",
            "savings": "savingsRecords",
            "pension": "pensionRecords",
            "accounts": "accountRecords",
            "liabilities": "liabilityRecords",
            "allocations": "allocationRecords",
        }
        for slug, label in labels.items():
            field = "expenseId" if slug == "allocations" else "id"
            message = _duplicate_record_id(slug, [{field: "same"}, {field: "same"}], field)
            self.assertEqual(message, f"{label}[1].{field} is duplicated")
        duplicate = _income()
        duplicate["incomeRecords"].append(dict(duplicate["incomeRecords"][0]))
        status, payload = self._call(_admin("/v1/admin/finance/income", "PUT", duplicate))
        self.assertEqual(status, 400)
        self.assertIn("duplicated", payload["message"])
        self.assertNotIn(FakeTable._key(_finance_sheet_ddb_key("income")), self.table.items)

    def test_a_noop_on_an_unrevisioned_sheet_stamps_rev(self) -> None:
        self._put(_income())
        key = FakeTable._key(_finance_sheet_ddb_key("income"))
        stored = dict(self.table.items[key])
        stored.pop("rev")
        self.table.put_item(Item=stored)
        before = [item for item in self.table.items if item[0] == "FINHIST#income"]
        self._put(_income())
        after = [item for item in self.table.items if item[0] == "FINHIST#income"]
        self.assertEqual(after, before)
        self.assertEqual(_from_ddb_nested(self.table.items[key])["rev"], 1)

    def test_a_full_page_has_no_extra_cursor_and_a_foreign_cursor_is_rejected(self) -> None:
        self._put(_income(100))
        self._put(_income(180))
        full = self._history(limit="10")
        self.assertGreaterEqual(len(full["items"]), 2)
        self.assertNotIn("nextCursor", full)
        first = self._history(limit="1")
        self.assertIn("nextCursor", first)
        foreign = _encode_cursor({"pk": "FINHIST#expenses", "sk": "0000000001#e1"})
        status, payload = self._call(_admin("/v1/admin/finance/history", query={"sheet": "income", "cursor": foreign}))
        self.assertEqual(status, 400)
        self.assertIn("cursor", payload["message"])
        sheet_cursor = _encode_cursor({"pk": "FINHIST#income", "sk": "0000000001#i1"})
        status, _payload = self._call(
            _admin(
                "/v1/admin/finance/history",
                query={"sheet": "income", "recordId": "i1", "cursor": sheet_cursor},
            )
        )
        self.assertEqual(status, 400)

    def test_sheet_history_reads_are_consistent_and_a_record_query_is_not(self) -> None:
        spy = _Spy()
        self._put(_income(), spy)
        spy.gets.clear()
        spy.queries.clear()
        self._history()
        self.assertTrue(any(call.get("ConsistentRead") is True for call in spy.gets))
        self.assertTrue(spy.queries)
        self.assertTrue(all(call.get("ConsistentRead") is True for call in spy.queries))
        spy.queries.clear()
        self._history(recordId="i1")
        self.assertTrue(spy.queries)
        self.assertNotIn("ConsistentRead", spy.queries[0])
        self.assertEqual(spy.queries[0].get("IndexName"), "gsi1")

    def test_a_second_chunk_conflict_says_part_of_the_save_landed(self) -> None:
        flaky = FakeTable()
        inner = flaky.transact_write

        def wrapped(ops: list) -> None:
            if ops[0]["item"].get("rev") == 2:
                body = {
                    "Error": {"Code": "TransactionCanceledException", "Message": "conflict"},
                    "CancellationReasons": [{"Code": "ConditionalCheckFailed"}, {"Code": "None"}],
                }
                exc = finance_history.ClientError(body, "TransactWriteItems")
                exc.response = body  # type: ignore[attr-defined]
                raise exc
            inner(ops)

        flaky.transact_write = wrapped
        rows = [_income(number + 1, f"i{number:03d}")["incomeRecords"][0] for number in range(100)]
        self._bind(flaky)
        status, payload = self._call(_admin("/v1/admin/finance/income", "PUT", {"incomeRecords": rows}))
        self.assertEqual(status, 409)
        self.assertEqual(payload["message"], PARTIAL_MESSAGE)
        state = _from_ddb_nested(flaky.items[FakeTable._key(_finance_sheet_ddb_key("income"))])
        self.assertEqual(state["rev"], 1)
        self.assertEqual(len(state["records"]), 99)

    def test_commit_dynamo_serializes_and_classifies_cancellations(self) -> None:
        script = r"""
import json
import os
os.environ["RECORDS_TABLE_NAME"] = "records-test"
os.environ["AWS_DEFAULT_REGION"] = "us-east-1"
os.environ["AWS_EC2_METADATA_DISABLED"] = "true"
import boto3
import finance_history as fh
from botocore.exceptions import ClientError

class Sent(Exception):
    pass

ops = [
    fh._state_op("income", [{"id": "i1", "amount": 100.5, "isTax": False}], None, 1, None),
    fh._version_op(
        "income", 1,
        {"action": "created", "recordId": "i1", "record": {"id": "i1", "amount": 100.5}},
        "user:s", "admin-api", "r1", "2026-12-03T00:00:00.000Z",
    ),
    fh._state_op("income", [], None, 2, 1),
]
table = boto3.resource(
    "dynamodb", region_name="us-east-1", aws_access_key_id="test", aws_secret_access_key="test"
).Table("records-test")
bodies = []

def capture(request, **kwargs):
    bodies.append(json.loads(request.body))
    raise Sent()

table.meta.client.meta.events.register("before-send.dynamodb.TransactWriteItems", capture)
try:
    fh._commit(table, ops)
except Sent:
    pass
sent = bodies[0]["TransactItems"]
state = sent[0]["Put"]
assert state["TableName"] == "records-test", state
assert state["Item"]["pk"] == {"S": "FINANCE#sheet#income"}, state["Item"]["pk"]
assert state["Item"]["sk"] == {"S": "STATE"}, state["Item"]["sk"]
assert state["Item"]["rev"] == {"N": "1"}, state["Item"]["rev"]
row = state["Item"]["records"]["L"][0]["M"]
assert row["amount"] == {"N": "100.5"}, row
assert row["isTax"] == {"BOOL": False}, row
assert state["ConditionExpression"] == "attribute_not_exists(rev)"
assert "ExpressionAttributeValues" not in state
version = sent[1]["Put"]
assert version["Item"]["pk"] == {"S": "FINHIST#income"}, version["Item"]["pk"]
assert version["Item"]["gsi1sk"] == {"S": "0000000001"}, version["Item"]["gsi1sk"]
assert version["Item"]["revision"] == {"N": "1"}, version["Item"]["revision"]
assert version["ConditionExpression"] == "attribute_not_exists(pk)"
assert "ExpressionAttributeValues" not in version
guarded = sent[2]["Put"]
assert guarded["ConditionExpression"] == "rev = :rev"
assert guarded["ExpressionAttributeValues"] == {":rev": {"N": "1"}}, guarded

class Client:
    def __init__(self, fail):
        self.fail = fail
    def transact_write_items(self, **kwargs):
        raise self.fail

class Table:
    def __init__(self, client):
        self.meta = type("Meta", (), {"client": client})()

def canceled(reasons):
    return ClientError(
        {"Error": {"Code": "TransactionCanceledException", "Message": "x"}, "CancellationReasons": reasons},
        "TransactWriteItems",
    )

def expect(fail, kind):
    try:
        fh._commit(Table(Client(fail)), ops)
    except fh.FinanceSheetConflict as exc:
        got = "transient" if exc.transient else "conflict"
    except ClientError:
        got = "error"
    else:
        got = "ok"
    if got != kind:
        raise SystemExit(f"expected {kind}, got {got}")

expect(canceled([{"Code": "ConditionalCheckFailed"}, {"Code": "None"}]), "conflict")
expect(canceled([{"Code": "TransactionConflict"}, {"Code": "None"}]), "transient")
expect(canceled([{"Code": "ThrottlingError"}, {"Code": "None"}]), "error")
expect(ClientError({"Error": {"Code": "ValidationException", "Message": "bad"}}, "TransactWriteItems"), "error")
message = ClientError(
    {"Error": {"Code": "TransactionCanceledException", "Message": "cancelled [ConditionalCheckFailed, None]"}},
    "TransactWriteItems",
)
expect(message, "conflict")
print("ok")
"""
        completed = subprocess.run(
            [sys.executable, "-c", script],
            cwd=LAMBDA,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("ok", completed.stdout)


if __name__ == "__main__":
    unittest.main()
