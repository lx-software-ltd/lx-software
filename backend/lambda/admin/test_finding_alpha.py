"""Finding Alpha statement book routes (no AWS calls)."""

from __future__ import annotations

import json
import sys
import types
import unittest
from unittest.mock import MagicMock, patch


def _install_stubs() -> None:
    mock_boto = MagicMock()
    sys.modules["boto3"] = mock_boto

    class _Exceptions(types.ModuleType):
        ClientError: type[Exception]

    class _Botocore(types.ModuleType):
        exceptions: _Exceptions

    class ClientError(Exception):
        pass

    exceptions = _Exceptions("botocore.exceptions")
    exceptions.ClientError = ClientError
    botocore = _Botocore("botocore")
    botocore.exceptions = exceptions
    sys.modules["botocore"] = botocore
    sys.modules["botocore.exceptions"] = exceptions


_install_stubs()

from http_call import http_call  # noqa: E402


class TestFindingAlphaRoutes(unittest.TestCase):
    def setUp(self) -> None:
        import runtime

        self.table = MagicMock()
        self.table.get_item.return_value = {}
        patcher_ddb = patch.object(runtime, "_ddb")
        mock_ddb = patcher_ddb.start()
        self.addCleanup(patcher_ddb.stop)
        mock_ddb.Table.return_value = self.table
        patcher_env = patch.dict(
            "os.environ",
            {
                "RECORDS_TABLE_NAME": "records-test",
                "AUDIT_LOG_TABLE_NAME": "audit-test",
                "ASSETS_BUCKET_NAME": "assets-test",
            },
        )
        patcher_env.start()
        self.addCleanup(patcher_env.stop)

    @staticmethod
    def _event(path: str, method: str = "GET", body: dict | None = None) -> dict:
        event: dict = {
            "requestContext": {
                "http": {"method": method, "path": path},
                "requestId": "req-fa-1",
                "authorizer": {
                    "jwt": {
                        "claims": {
                            "sub": "admin-sub",
                            "cognito:groups": "[admin]",
                        }
                    }
                },
            },
            "rawQueryString": "",
        }
        if body is not None:
            event["body"] = json.dumps(body)
        return event

    def test_get_returns_empty_book(self) -> None:
        out = http_call(self._event("/v1/admin/findingalpha"), None)
        self.assertEqual(out["statusCode"], 200)
        data = json.loads(out["body"])["data"]
        self.assertEqual(data["defaultCurrency"], "HKD")
        self.assertEqual(data["lines"], [])

    def test_hyphenated_slug_is_not_the_book(self) -> None:
        out = http_call(self._event("/v1/admin/finding-alpha"), None)
        self.assertEqual(out["statusCode"], 404)

    def test_put_stores_the_book_key(self) -> None:
        body = {
            "defaultCurrency": "USD",
            "float": {"amount": 0, "currency": "USD"},
            "lines": [
                {
                    "id": "a",
                    "dateUtc": "2026-05-08T12:00:00.000Z",
                    "type": "expenditure",
                    "description": "Market data",
                    "netAmount": 10,
                    "vat": 0,
                    "grossAmount": 10,
                    "currency": "HKD",
                }
            ],
        }
        out = http_call(self._event("/v1/admin/findingalpha", method="PUT", body=body), None)
        self.assertEqual(out["statusCode"], 200)
        data = json.loads(out["body"])["data"]
        self.assertEqual(data["defaultCurrency"], "HKD")
        self.assertEqual(data["lines"][0]["type"], "expenditure")
        book_puts = [
            c.kwargs["Item"]
            for c in self.table.put_item.call_args_list
            if c.kwargs.get("Item", {}).get("pk") == "FINANCE#book#findingAlpha"
        ]
        self.assertEqual(len(book_puts), 1)


if __name__ == "__main__":
    unittest.main()
