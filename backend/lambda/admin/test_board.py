"""Unit tests for the Executive Board (no AWS or network calls)."""

from __future__ import annotations

import json
import re
import sys
import types
import unittest
from datetime import datetime, timedelta, timezone
from typing import Any, cast
from unittest.mock import MagicMock, patch


class _StubBotoCoreError(Exception):
    pass


class _StubClientError(_StubBotoCoreError):
    pass


class _StubConfig:
    def __init__(self, **kwargs: Any) -> None:
        for key, value in kwargs.items():
            setattr(self, key, value)


class _ExceptionsModule(types.ModuleType):
    BotoCoreError: type[Exception]
    ClientError: type[Exception]


class _ConfigModule(types.ModuleType):
    Config: type[_StubConfig]


class _BotocoreModule(types.ModuleType):
    __path__: list[str]
    exceptions: _ExceptionsModule
    config: _ConfigModule


def _install_botocore_config_stub() -> None:
    """Make the test ``botocore`` stub importable as a package (``botocore.config``)."""
    if "botocore.config" in sys.modules and hasattr(sys.modules["botocore.config"], "Config"):
        return
    botocore = sys.modules.get("botocore")
    if not isinstance(botocore, _BotocoreModule):
        botocore = _BotocoreModule("botocore")
        sys.modules["botocore"] = botocore
    botocore.__path__ = []
    config = _ConfigModule("botocore.config")
    config.Config = _StubConfig
    botocore.config = config
    sys.modules["botocore.config"] = config


def _install_stubs() -> None:
    if "boto3" not in sys.modules or not isinstance(sys.modules["boto3"], MagicMock):
        sys.modules["boto3"] = MagicMock()
    if "botocore.exceptions" not in sys.modules:
        exceptions = _ExceptionsModule("botocore.exceptions")
        exceptions.BotoCoreError = _StubBotoCoreError
        exceptions.ClientError = _StubClientError
        botocore = _BotocoreModule("botocore")
        botocore.exceptions = exceptions
        sys.modules["botocore"] = botocore
        sys.modules["botocore.exceptions"] = exceptions
    else:
        exc_mod = sys.modules["botocore.exceptions"]
        if not hasattr(exc_mod, "BotoCoreError"):
            if isinstance(exc_mod, _ExceptionsModule):
                exc_mod.BotoCoreError = _StubBotoCoreError
            else:
                cast(Any, exc_mod).BotoCoreError = _StubBotoCoreError
    _install_botocore_config_stub()


_install_stubs()

from botocore.exceptions import ClientError  # noqa: E402

# 12:00 HKT — outside default quiet hours [22, 8]. CI around 14:00 UTC is 22:00 HKT
# and otherwise flakes hold-window tests (quiet shift pushes executeAt past 24h).
BOARD_DAYTIME_UTC = datetime(2026, 9, 11, 4, 0, tzinfo=timezone.utc)


class _FrozenBoardDateTime(datetime):
    @classmethod
    def now(cls, tz=None):
        return BOARD_DAYTIME_UTC if tz is None else BOARD_DAYTIME_UTC.astimezone(tz)


def freeze_board_daytime(test_case: unittest.TestCase, *module_names: str) -> None:
    """Pin datetime.now in hold / quiet-hour modules so those tests ignore wall clock."""
    for name in module_names or ("board_holds", "board_policy"):
        patcher = patch(f"{name}.datetime", _FrozenBoardDateTime)
        patcher.start()
        test_case.addCleanup(patcher.stop)


import board_actions  # noqa: E402
import board_budget  # noqa: E402
import board_chat  # noqa: E402
import board_meeting  # noqa: E402
import board_personas  # noqa: E402
import board_store  # noqa: E402
import openrouter_client  # noqa: E402
import openrouter_message  # noqa: E402
from board_routes import validate_settings  # noqa: E402
from contract_constants import BOARD_KEY  # noqa: E402
from http_call import http_call  # noqa: E402

# ---------------------------------------------------------------------------
# In-memory DynamoDB table
# ---------------------------------------------------------------------------


class FakeTable:
    def __init__(self) -> None:
        self.items: dict[tuple[str, str], dict[str, Any]] = {}
        self.scan_calls: list[dict[str, Any]] = []

    @staticmethod
    def _key(item: dict[str, Any]) -> tuple[str, str]:
        return (str(item["pk"]), str(item["sk"]))

    def get_item(self, Key: dict[str, Any], **_: Any) -> dict[str, Any]:
        item = self.items.get(self._key(Key))
        return {"Item": dict(item)} if item else {}

    def put_item(
        self,
        Item: dict[str, Any],
        ConditionExpression: str | None = None,
        ExpressionAttributeNames: dict[str, str] | None = None,
        ExpressionAttributeValues: dict[str, Any] | None = None,
        **_: Any,
    ) -> dict:
        key = self._key(Item)
        if ConditionExpression and not self._evaluate(
            ConditionExpression,
            self.items.get(key) or {},
            ExpressionAttributeNames or {},
            ExpressionAttributeValues or {},
        ):
            raise self._conditional_error()
        self.items[key] = dict(Item)
        return {}

    def delete_item(
        self,
        Key: dict[str, Any],
        ConditionExpression: str | None = None,
        ExpressionAttributeNames: dict[str, str] | None = None,
        ExpressionAttributeValues: dict[str, Any] | None = None,
        **_: Any,
    ) -> dict:
        key = self._key(Key)
        item = self.items.get(key)
        if ConditionExpression is not None and not self._evaluate(
            ConditionExpression,
            item or {},
            ExpressionAttributeNames or {},
            ExpressionAttributeValues or {},
        ):
            raise self._conditional_error()
        if item is not None:
            self.items.pop(key, None)
        return {}

    def query(
        self,
        KeyConditionExpression: str,
        ExpressionAttributeValues: dict[str, Any],
        IndexName: str | None = None,
        ScanIndexForward: bool = True,
        Limit: int | None = None,
        ExclusiveStartKey: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        pk_attr, sk_attr = ("gsi1pk", "gsi1sk") if IndexName == "gsi1" else ("pk", "sk")
        clauses = [c.strip() for c in KeyConditionExpression.split(" AND ")]
        pk_value = None
        prefix = None
        lower_bounds: dict[str, Any] = {}
        for clause in clauses:
            m = re.fullmatch(r"(\w+) = (:\w+)", clause)
            if m:
                pk_value = ExpressionAttributeValues[m.group(2)]
                continue
            m = re.fullmatch(r"begins_with\((\w+), (:\w+)\)", clause)
            if m:
                prefix = ExpressionAttributeValues[m.group(2)]
                continue
            m = re.fullmatch(r"(\w+) >= (:\w+)", clause)
            if m:
                lower_bounds[m.group(1)] = ExpressionAttributeValues[m.group(2)]

        def _above(row: dict[str, Any]) -> bool:
            for attr, bound in lower_bounds.items():
                left = row.get(attr, "")
                if isinstance(bound, (int, float)) and not isinstance(bound, bool):
                    try:
                        if float(left) < float(bound):
                            return False
                    except (TypeError, ValueError):
                        return False
                elif str(left) < str(bound):
                    return False
            return True

        rows = [
            dict(i)
            for i in self.items.values()
            if i.get(pk_attr) == pk_value
            and (prefix is None or str(i.get(sk_attr, "")).startswith(prefix))
            and _above(i)
        ]
        rows.sort(key=lambda i: str(i.get(sk_attr, "")), reverse=not ScanIndexForward)
        if ExclusiveStartKey:
            skipped = False
            rest: list[dict[str, Any]] = []
            for row in rows:
                if not skipped:
                    same_index = row.get(pk_attr) == ExclusiveStartKey.get(pk_attr) and row.get(
                        sk_attr
                    ) == ExclusiveStartKey.get(sk_attr)
                    same_item = row.get("pk") == ExclusiveStartKey.get("pk") and row.get("sk") == ExclusiveStartKey.get(
                        "sk"
                    )
                    if same_index and (ExclusiveStartKey.get("pk") is None or same_item):
                        skipped = True
                    continue
                rest.append(row)
            rows = rest
        last_key = None
        if Limit is not None and len(rows) > Limit:
            last = rows[Limit - 1]
            last_key = {k: last[k] for k in ("pk", "sk") if k in last}
            if IndexName == "gsi1":
                last_key["gsi1pk"] = last.get("gsi1pk")
                last_key["gsi1sk"] = last.get("gsi1sk")
            rows = rows[:Limit]
        out: dict[str, Any] = {"Items": rows}
        if last_key:
            out["LastEvaluatedKey"] = last_key
        return out

    def scan(self, **kwargs: Any) -> dict[str, Any]:
        self.scan_calls.append(kwargs)
        rows = list(self.items.values())
        filt = kwargs.get("FilterExpression")
        values = kwargs.get("ExpressionAttributeValues") or {}
        if isinstance(filt, str) and "NOT begins_with" in filt:
            prefixes = [str(v) for v in values.values()]
            rows = [r for r in rows if not any(str(r["pk"]).startswith(p) for p in prefixes)]
        elif isinstance(filt, str) and "begins_with(pk," in filt.replace(" ", ""):
            prefix = str(values.get(":asset") or next(iter(values.values()), ""))
            rows = [r for r in rows if str(r["pk"]).startswith(prefix)]
        return {"Items": [dict(r) for r in rows[: kwargs.get("Limit", 50)]]}

    def update_item(
        self,
        Key: dict[str, Any],
        UpdateExpression: str,
        ExpressionAttributeValues: dict[str, Any],
        ConditionExpression: str | None = None,
        ExpressionAttributeNames: dict[str, str] | None = None,
    ) -> dict:
        key = self._key(Key)
        stored = self.items.get(key)
        subject = dict(stored) if stored is not None else {}
        names = ExpressionAttributeNames or {}
        for value in ExpressionAttributeValues.values():
            # boto3 resource + DynamoDB reject Python float; Decimal/int are ok.
            if type(value) is float:
                raise TypeError("Float types are not supported. Use Decimal types instead.")
        if ConditionExpression and not self._evaluate(ConditionExpression, subject, names, ExpressionAttributeValues):
            raise self._conditional_error()
        item = dict(stored) if stored is not None else {"pk": Key["pk"], "sk": Key["sk"]}
        for section in re.split(r"\b(?=SET\b|ADD\b)", UpdateExpression):
            section = section.strip()
            if section.startswith("SET"):
                for assignment in section[3:].split(","):
                    attr, value = [p.strip() for p in assignment.split("=")]
                    item[names.get(attr, attr)] = ExpressionAttributeValues[value]
            elif section.startswith("ADD"):
                for addition in section[3:].split(","):
                    attr, value = addition.strip().split()
                    attr = names.get(attr, attr)
                    current = item.get(attr, 0)
                    item[attr] = current + ExpressionAttributeValues[value]
        self.items[key] = item
        return {}

    @staticmethod
    def _evaluate(expr: str, item: dict[str, Any], names: dict[str, str], values: dict[str, Any]) -> bool:
        """Evaluate the subset of DynamoDB condition expressions the code under test uses.

        Grammar: ``OR`` < ``AND`` < ``NOT`` < comparison / function / parenthesised group.
        A comparison involving a missing attribute (``None``) is false, matching DynamoDB.
        """
        tokens = re.findall(r"#\w+|:\w+|<>|<=|>=|[<>=(),]|\w+", expr)
        pos = 0

        def peek() -> str | None:
            return tokens[pos] if pos < len(tokens) else None

        def take() -> str:
            nonlocal pos
            tok = tokens[pos]
            pos += 1
            return tok

        def expect(tok: str) -> None:
            got = take()
            if got != tok:
                raise ValueError(f"expected {tok!r}, got {got!r} in {expr!r}")

        def attr_name(tok: str) -> str:
            return names[tok] if tok.startswith("#") else tok

        def operand() -> Any:
            tok = take()
            if tok.isdigit():
                return int(tok)
            if tok.startswith(":"):
                return values[tok]
            return item.get(attr_name(tok))

        def compare(op: str, left: Any, right: Any) -> bool:
            if op == "=":
                return left == right
            if op == "<>":
                return left != right
            if left is None or right is None:
                return False
            try:
                return {"<": left < right, ">": left > right, "<=": left <= right, ">=": left >= right}[op]
            except TypeError:
                return False

        def primary() -> bool:
            tok = peek()
            if tok == "(":
                take()
                result = or_expr()
                expect(")")
                return result
            if tok == "NOT":
                take()
                return not primary()
            if tok in ("attribute_exists", "attribute_not_exists"):
                take()
                expect("(")
                present = attr_name(take()) in item
                expect(")")
                return present if tok == "attribute_exists" else not present
            if tok == "begins_with":
                take()
                expect("(")
                subject = operand()
                expect(",")
                prefix = operand()
                expect(")")
                return isinstance(subject, str) and isinstance(prefix, str) and subject.startswith(prefix)
            left = operand()
            if peek() in ("=", "<>", "<", ">", "<=", ">="):
                return compare(take(), left, operand())
            return bool(left)

        def and_expr() -> bool:
            result = primary()
            while peek() == "AND":
                take()
                result = primary() and result
            return result

        def or_expr() -> bool:
            result = and_expr()
            while peek() == "OR":
                take()
                result = and_expr() or result
            return result

        result = or_expr()
        if pos != len(tokens):
            raise ValueError(f"unexpected trailing tokens in {expr!r}")
        return result

    @staticmethod
    def _conditional_error() -> ClientError:
        response = {"Error": {"Code": "ConditionalCheckFailedException"}}
        err = ClientError(response, "ConditionalWrite")
        if not getattr(err, "response", None):
            err.response = response
        return err


# ---------------------------------------------------------------------------
# OpenRouter fake
# ---------------------------------------------------------------------------


class _FakeResp:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False


def _completion(content: Any) -> bytes:
    text = content if isinstance(content, str) else json.dumps(content)
    return json.dumps(
        {
            "model": "test/model",
            "choices": [{"message": {"role": "assistant", "content": text}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150, "cost": 0.01},
        }
    ).encode("utf-8")


class FakeOpenRouter:
    """Answers each prompt kind with a plausible payload and records requests."""

    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []

    def __call__(self, req, timeout=None):  # noqa: ARG002
        # A catalogue read has no body. Answering it as a chat would spend a scripted turn.
        if not getattr(req, "data", None):
            return _FakeResp(b'{"data":{"reasoning":{"mandatory":false}}}')
        body = json.loads(req.data.decode("utf-8"))
        self.requests.append(body)
        user = next((m["content"] for m in reversed(body["messages"]) if m["role"] == "user"), "")
        if "Draft the agenda" in user:
            return _FakeResp(
                _completion(
                    {
                        "items": [
                            {"title": "Launch date", "question": "When do we go live?", "whyNow": "Runway."},
                            {"title": "Take rate", "question": "What take rate?", "whyNow": "Revenue."},
                            {"title": "Providers", "question": "How many providers first?", "whyNow": "Supply."},
                        ]
                    }
                )
            )
        if "For EACH agenda item" in user:
            system = body["messages"][0]["content"]
            who = re.search(r"You are (.+?), ", system).group(1) if "You are " in system else "x"
            return _FakeResp(
                _completion(
                    {
                        "items": [
                            {
                                "agendaIndex": 1,
                                "position": f"{who} says ship a closed beta in six weeks.",
                                "risks": ["Scope creep"],
                                "proposedActions": [
                                    {
                                        "title": f"{who}: pick the beta launch date",
                                        "detail": "Put a date in the calendar.",
                                        "priority": "now",
                                        "effort": "S",
                                        "dueInDays": 3,
                                        "metric": "Date published.",
                                    }
                                ],
                            }
                        ]
                    }
                )
            )
        if "most consequential disagreements" in user:
            return _FakeResp(
                _completion(
                    {
                        "conflicts": [
                            {
                                "topic": "Beta scope",
                                "summary": "CTO and CPO disagree on scope.",
                                "askedOf": ["cto", "cpo"],
                                "question": "What is the minimum?",
                            }
                        ]
                    }
                )
            )
        if "The chair asks you specifically" in user:
            return _FakeResp(_completion("I concede: keep the beta to search plus booking requests."))
        if "Write the minutes" in user:
            return _FakeResp(
                _completion(
                    {
                        "headline": "Ship a closed beta in six weeks.",
                        "discussion": [{"agendaIndex": 1, "summary": "Agreed on beta.", "consensus": "agree"}],
                        "decisions": [{"text": "Closed beta in six weeks", "proposedBy": "ceo", "rationale": "Runway"}],
                        "risks": [{"text": "Provider supply too thin", "owner": "coo", "severity": "high"}],
                        "actions": [
                            {
                                "title": "Pick the beta launch date",
                                "detail": "Calendar it.",
                                "persona": "ceo",
                                "assignee": "founder",
                                "priority": "now",
                                "effort": "S",
                                "dueInDays": 3,
                                "metric": "Date set",
                            },
                            {
                                "title": "Call 10 activity providers",
                                "detail": "Book calls.",
                                "persona": "coo",
                                "assignee": "prospector",
                                "priority": "now",
                                "effort": "M",
                                "dueInDays": 7,
                                "metric": "10 calls",
                            },
                            {
                                "title": "Draft privacy notice",
                                "detail": "PDPO.",
                                "persona": "ciso",
                                "priority": "now",
                                "effort": "M",
                                "dueInDays": 14,
                                "metric": "Published",
                            },
                            {
                                "title": "Set pricing experiment",
                                "detail": "Two tiers.",
                                "persona": "cfo",
                                "priority": "now",
                                "effort": "S",
                                "dueInDays": 10,
                                "metric": "Live",
                            },
                            {
                                "title": "Publish the launch waitlist page",
                                "detail": "Landing page.",
                                "persona": "cmo",
                                "priority": "next",
                                "effort": "S",
                                "dueInDays": 14,
                                "metric": "50 sign-ups",
                            },
                        ],
                        "questionsForOwner": ["How much can you spend on ads?"],
                    }
                )
            )
        return _FakeResp(
            _completion(
                'Focus on providers first.\nSUGGEST_MEETING: {"mode": "deepDive", "topic": "Provider onboarding"}'
            )
        )


# ---------------------------------------------------------------------------
# Base fixture
# ---------------------------------------------------------------------------


class BoardTestCase(unittest.TestCase):
    def setUp(self) -> None:
        import runtime

        self.table = FakeTable()
        patcher_ddb = patch.object(runtime, "_ddb")
        mock_ddb = patcher_ddb.start()
        self.addCleanup(patcher_ddb.stop)
        mock_ddb.Table.return_value = self.table
        env = {
            "RECORDS_TABLE_NAME": "records-test",
            "AUDIT_LOG_TABLE_NAME": "audit-test",
            "ASSETS_BUCKET_NAME": "assets-test",
            # Inert while the bucket is set (the bucket wins). Tests that pop
            # ASSETS_BUCKET_NAME use this flag for the in-memory blob store.
            "BOARD_BLOBS_IN_MEMORY": "1",
            "OPENROUTER_API_KEY": "sk-test",
            "BOARD_CHAT_MODEL": "",
            "BOARD_MEETING_MODEL": "",
            "BOARD_DEEP_DIVE_MODEL": "",
        }
        patcher_env = patch.dict("os.environ", env, clear=False)
        patcher_env.start()
        self.addCleanup(patcher_env.stop)
        # Context packs probe the public site. Tests that need the real probe
        # set allow_site_probe on the class.
        if not getattr(self, "allow_site_probe", False):
            import board_web_live

            probe = patch.object(board_web_live, "_probe", return_value=None)
            probe.start()
            self.addCleanup(probe.stop)
        for var in ("AWS_LAMBDA_FUNCTION_NAME", "PARSE_WORKER_FUNCTION_NAME", "GITHUB_READ_TOKEN_SECRET_ARN"):
            patcher = patch.dict("os.environ", {}, clear=False)
            patcher.start()
            self.addCleanup(patcher.stop)
            import os

            os.environ.pop(var, None)
        self.openrouter = FakeOpenRouter()
        patcher_http = patch("openrouter_client.urlrequest.urlopen", self.openrouter)
        patcher_http.start()
        self.addCleanup(patcher_http.stop)
        patcher_sleep = patch("openrouter_client.time.sleep", lambda *_: None)
        patcher_sleep.start()
        self.addCleanup(patcher_sleep.stop)
        openrouter_client.reset_api_key_cache_for_tests()

    @staticmethod
    def event(path: str, method: str = "GET", body: dict | None = None, query: str = "") -> dict:
        ev: dict[str, Any] = {
            "requestContext": {
                "http": {"method": method, "path": path},
                "requestId": "req-board-1",
                "authorizer": {"jwt": {"claims": {"sub": "admin-sub", "cognito:groups": "[admin]"}}},
            },
            "rawQueryString": query,
        }
        if body is not None:
            ev["body"] = json.dumps(body)
        return ev

    def call(self, path: str, method: str = "GET", body: dict | None = None, query: str = "") -> tuple[int, Any]:
        out = http_call(self.event(path, method, body, query), None)
        return out["statusCode"], json.loads(out["body"])


# ---------------------------------------------------------------------------
# Personas and charter
# ---------------------------------------------------------------------------


class TestPersonas(unittest.TestCase):
    def test_roster_has_eight_fixed_roles(self) -> None:
        roster = board_personas.effective_roster({})
        self.assertEqual([p["id"] for p in roster], ["ceo", "cfo", "coo", "cpo", "cto", "cio", "ciso", "cmo"])
        for p in roster:
            self.assertTrue(p["vision"] and p["mission"] and p["mandate"])
            self.assertFalse(any(p["isOverridden"].values()))

    def test_override_wins_and_changes_hash(self) -> None:
        base = board_personas.effective_roster({})
        cto_default = next(p for p in base if p["id"] == "cto")
        roster = board_personas.effective_roster(
            {"cto": {"mandate": "Ship the Flutter app first.", "displayName": "Ada"}}
        )
        cto = next(p for p in roster if p["id"] == "cto")
        self.assertEqual(cto["mandate"], "Ship the Flutter app first.")
        self.assertEqual(cto["displayName"], "Ada")
        self.assertEqual(cto["vision"], cto_default["vision"])
        self.assertTrue(cto["isOverridden"]["mandate"])
        self.assertFalse(cto["isOverridden"]["vision"])
        self.assertNotEqual(cto["profileHash"], cto_default["profileHash"])

    def test_system_prompt_quotes_charter_fields_verbatim(self) -> None:
        roster = board_personas.effective_roster(
            {"cmo": {"vision": "VISION-X", "mission": "MISSION-Y", "mandate": "MANDATE-Z"}}
        )
        cmo = next(p for p in roster if p["id"] == "cmo")
        prompt = board_personas.render_system_prompt(cmo, {"vision": "Company V", "mission": "Company M"})
        self.assertIn("Your vision: VISION-X", prompt)
        self.assertIn("Your mission: MISSION-Y", prompt)
        self.assertIn("Your mandate: MANDATE-Z", prompt)
        self.assertIn("Company vision: Company V", prompt)
        self.assertIn("Company mission: Company M", prompt)
        self.assertIn(board_personas.BOOKS_OF_RECORD, prompt)
        self.assertIn(board_personas.ANALYTICS_OF_RECORD, prompt)
        self.assertIn("finance_aging_report", prompt)
        self.assertIn("finance_cash_snapshot", prompt)
        self.assertIn("web_sessions", prompt)
        self.assertIn("QuickBooks", prompt)
        self.assertIn("GA4 console", prompt)
        self.assertIn("a free directory of children's activities in Hong Kong", prompt)
        self.assertIn("no app and no booking", prompt)

    def test_context_pack_receivables_name_the_product_database(self) -> None:
        import board_context

        text = board_context.render_context_pack({"receivables": {"outstandingHkd": 10, "overdue": 2}})
        self.assertIn("not QuickBooks/Xero", text)
        self.assertIn("finance_aging_report", text)

    def test_validate_override_rejects_long_and_non_string(self) -> None:
        with self.assertRaises(ValueError):
            board_personas.validate_member_override({"vision": "x" * 2001})
        with self.assertRaises(ValueError):
            board_personas.validate_member_override({"mandate": 12})
        self.assertEqual(board_personas.validate_member_override({"vision": "   "}), {})


class TestSettingsValidation(unittest.TestCase):
    def test_settings_validation(self) -> None:
        current = board_store.default_settings()
        out = validate_settings(
            {"schedule": {"morningEnabled": True}, "dailyBudgetUsd": 7.5, "models": {"chat": "x/y"}},
            current,
        )
        self.assertTrue(out["schedule"]["morningEnabled"])
        self.assertFalse(out["schedule"]["eveningEnabled"])
        self.assertEqual(out["dailyBudgetUsd"], 7.5)
        self.assertEqual(out["models"]["chat"], "x/y")
        with self.assertRaises(ValueError):
            validate_settings({"defaultChair": "intern"}, current)
        with self.assertRaises(ValueError):
            validate_settings({"dailyBudgetUsd": 1000}, current)


# ---------------------------------------------------------------------------
# Routes: overview, charter, members, brief, settings
# ---------------------------------------------------------------------------


class TestBoardRoutes(BoardTestCase):
    def test_overview_lists_members_and_defaults(self) -> None:
        status, body = self.call("/v1/admin/siutindei/board")
        self.assertEqual(status, 200)
        self.assertEqual(len(body["members"]), 8)
        self.assertEqual(body["settings"]["defaultChair"], "ceo")
        self.assertEqual(body["openActionCount"], 0)
        self.assertEqual(body["usageToday"]["budgetUsd"], 15.0)
        self.assertEqual(body["pendingApprovalCount"], 0)
        self.assertTrue(body["toolsEnabled"])
        self.assertEqual(body["settings"]["tools"]["globalMode"], "propose")
        self.assertEqual(body["settings"]["tools"]["matrix"]["github"]["cto"], "act")

    def test_member_put_and_reset(self) -> None:
        status, body = self.call(
            "/v1/admin/siutindei/board/members/cto",
            "PUT",
            {"mandate": "Own the Flutter release.", "displayName": "Ada"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(body["member"]["mandate"], "Own the Flutter release.")
        self.assertTrue(body["member"]["isOverridden"]["mandate"])
        _, overview = self.call("/v1/admin/siutindei/board")
        cto = next(m for m in overview["members"] if m["id"] == "cto")
        self.assertEqual(cto["displayName"], "Ada")
        status, body = self.call("/v1/admin/siutindei/board/members/cto", "DELETE")
        self.assertEqual(status, 200)
        self.assertFalse(body["member"]["isOverridden"]["mandate"])

    def test_member_unknown_and_validation(self) -> None:
        status, _ = self.call("/v1/admin/siutindei/board/members/intern", "PUT", {"mandate": "x"})
        self.assertEqual(status, 404)
        status, body = self.call("/v1/admin/siutindei/board/members/cfo", "PUT", {"vision": "x" * 3000})
        self.assertEqual(status, 400)
        self.assertIn("2000", body["message"])

    def test_charter_brief_settings_roundtrip(self) -> None:
        status, body = self.call("/v1/admin/siutindei/board/charter", "PUT", {"vision": "V", "mission": "M"})
        self.assertEqual(status, 200)
        self.assertEqual(body["charter"]["vision"], "V")
        status, body = self.call("/v1/admin/siutindei/board/brief", "PUT", {"markdown": "# Brief\nWe are pre-launch."})
        self.assertEqual(status, 200)
        self.assertEqual(body["brief"]["omittedChars"], 0)
        self.assertNotIn("warning", body["brief"])
        status, body = self.call(
            "/v1/admin/siutindei/board/settings",
            "PUT",
            {"schedule": {"eveningEnabled": True}, "shareFinanceSummary": True},
        )
        self.assertEqual(status, 200)
        self.assertTrue(body["settings"]["schedule"]["eveningEnabled"])
        _, overview = self.call("/v1/admin/siutindei/board")
        self.assertEqual(overview["charter"]["mission"], "M")
        self.assertIn("pre-launch", overview["brief"]["markdown"])
        self.assertTrue(overview["settings"]["shareFinanceSummary"])

    def test_a_long_brief_is_saved_in_full_and_warns(self) -> None:
        markdown = ("Directory. " * 2000) + "NEWEST DIRECTIVE"
        status, body = self.call("/v1/admin/siutindei/board/brief", "PUT", {"markdown": markdown})
        self.assertEqual(status, 200)
        self.assertGreater(body["brief"]["omittedChars"], 0)
        self.assertIn("The board reads the first 12,000 characters.", body["brief"]["warning"])
        self.assertIn("left out", body["brief"]["warning"])
        self.assertEqual(body["brief"]["markdown"], markdown.strip())
        _, overview = self.call("/v1/admin/siutindei/board")
        self.assertTrue(overview["brief"]["markdown"].endswith("NEWEST DIRECTIVE"))
        self.assertNotIn("warning", overview["brief"])

    def test_updates_post_and_list(self) -> None:
        status, _ = self.call("/v1/admin/siutindei/board/updates", "POST", {"text": "Signed two providers."})
        self.assertEqual(status, 201)
        status, body = self.call("/v1/admin/siutindei/board/updates")
        self.assertEqual(status, 200)
        self.assertEqual(body["updates"][0]["text"], "Signed two providers.")

    def test_records_scan_excludes_board_rows(self) -> None:
        self.call("/v1/admin/siutindei/board/brief", "PUT", {"markdown": "secret strategy"})
        self.table.put_item(Item={"pk": "RECORD#1", "sk": "A"})
        self.table.put_item(Item={"pk": "PARSE_JOB#j1", "sk": "META", "status": "failed"})
        status, body = self.call("/v1/admin/records")
        self.assertEqual(status, 200)
        pks = [i["pk"] for i in body["items"]]
        self.assertIn("RECORD#1", pks)
        self.assertFalse(any(pk.startswith("BOARD#") for pk in pks))
        self.assertFalse(any(pk.startswith("PARSE_JOB#") for pk in pks))
        self.assertIn("NOT begins_with(pk, :board)", self.table.scan_calls[-1]["FilterExpression"])
        self.assertEqual(self.table.scan_calls[-1]["ExpressionAttributeValues"][":board"], "BOARD#")
        self.assertEqual(self.table.scan_calls[-1]["ExpressionAttributeValues"][":openrouter"], "OPENROUTER#")
        self.assertEqual(self.table.scan_calls[-1]["ExpressionAttributeValues"][":parsejob"], "PARSE_JOB#")
        self.assertEqual(self.table.scan_calls[-1]["ExpressionAttributeValues"][":linkedin"], "LINKEDIN#")
        self.assertEqual(self.table.scan_calls[-1]["ExpressionAttributeValues"][":resume"], "RESUME#")
        self.assertIn("NOT begins_with(pk, :parsejob)", self.table.scan_calls[-1]["FilterExpression"])
        self.assertIn("NOT begins_with(pk, :linkedin)", self.table.scan_calls[-1]["FilterExpression"])
        self.assertIn("NOT begins_with(pk, :resume)", self.table.scan_calls[-1]["FilterExpression"])

    def test_assets_list_returns_indexed_asset_rows(self) -> None:
        from assets import asset_index_attributes

        self.table.put_item(Item={"pk": "RECORD#1", "sk": "A"})
        self.table.put_item(Item={"pk": "PARSE_JOB#j1", "sk": "META", "status": "failed"})
        asset_path = "inbound/hillmarton/" + ("a" * 32) + "/00_stmt.pdf"
        uploaded = "2026-03-01T00:00:00.000Z"
        self.table.put_item(
            Item={
                "pk": f"ASSET#{asset_path}",
                "sk": "META",
                "fileName": "stmt.pdf",
                "house": "hillmarton",
                "size": 12,
                "uploadedAt": uploaded,
                **asset_index_attributes(asset_path, uploaded),
            }
        )
        self.table.put_item(Item={"pk": "ASSET#uploads/admin-sub/unindexed.pdf", "sk": "META", "size": 1})
        status, body = self.call("/v1/admin/assets")
        self.assertEqual(status, 200)
        pks = [i["pk"] for i in body["items"]]
        self.assertEqual(pks, [f"ASSET#{asset_path}"])
        self.assertNotIn("gsi1pk", body["items"][0])
        self.assertEqual(self.table.scan_calls, [])

    def test_openrouter_usage_endpoint_groups_by_app(self) -> None:
        import openrouter_usage

        openrouter_usage.add_usage_day(
            self.table,
            service=openrouter_client.SERVICE_EXECUTIVE_BOARD,
            owner="siuTinDei",
            usage={"promptTokens": 10, "completionTokens": 2, "totalTokens": 12, "cost": 0.5},
            date_iso="2026-09-02",
        )
        openrouter_usage.add_usage_day(
            self.table,
            service=openrouter_client.SERVICE_STATEMENT_PARSER,
            owner="lxSoftware",
            usage={"promptTokens": 4, "completionTokens": 1, "totalTokens": 5, "cost": 0.2},
            date_iso="2026-09-03",
        )
        status, body = self.call("/v1/admin/openrouter/usage", query="from=2026-09-01&to=2026-09-08")
        self.assertEqual(status, 200)
        self.assertEqual(body["payer"]["id"], "lxSoftware")
        self.assertAlmostEqual(body["total"]["cost"], 0.7)
        by_id = {app["id"]: app for app in body["apps"]}
        self.assertAlmostEqual(by_id["executive-board"]["cost"], 0.5)
        self.assertAlmostEqual(by_id["statement-parser"]["cost"], 0.2)
        self.assertIn("evolvesprouts", by_id)
        self.table.put_item(Item={"pk": "RECORD#1", "sk": "A"})
        _, records = self.call("/v1/admin/records")
        pks = [i["pk"] for i in records["items"]]
        self.assertIn("RECORD#1", pks)
        self.assertFalse(any(str(pk).startswith("OPENROUTER#") for pk in pks))

    def test_non_admin_forbidden(self) -> None:
        ev = self.event("/v1/admin/siutindei/board")
        ev["requestContext"]["authorizer"]["jwt"]["claims"]["cognito:groups"] = "[viewer]"
        out = http_call(ev, None)
        self.assertEqual(out["statusCode"], 403)


# ---------------------------------------------------------------------------
# Chat
# ---------------------------------------------------------------------------


class TestChat(BoardTestCase):
    def test_message_roundtrip_with_inline_worker(self) -> None:
        self.call("/v1/admin/siutindei/board/members/ceo", "PUT", {"mandate": "MANDATE-VERBATIM"})
        status, body = self.call("/v1/admin/siutindei/board/chat/ceo", "POST", {"text": "What should I do first?"})
        self.assertEqual(status, 202)
        job_id = body["jobId"]
        status, job = self.call(f"/v1/admin/siutindei/board/chat/ceo/jobs/{job_id}")
        self.assertEqual(status, 200)
        self.assertEqual(job["status"], "succeeded")
        self.assertEqual(job["message"]["role"], "assistant")
        self.assertEqual(job["message"]["suggestedMeeting"], {"mode": "deepDive", "topic": "Provider onboarding"})
        self.assertNotIn("SUGGEST_MEETING", job["message"]["text"])
        status, thread = self.call("/v1/admin/siutindei/board/chat/ceo")
        self.assertEqual([m["role"] for m in thread["messages"]], ["user", "assistant"])
        system_prompt = self.openrouter.requests[0]["messages"][0]["content"]
        self.assertIn("Your mandate: MANDATE-VERBATIM", system_prompt)
        self.assertIn("CONTEXT DATA", self.openrouter.requests[0]["messages"][1]["content"])
        self.assertEqual(self.openrouter.requests[0]["provider"]["data_collection"], "deny")
        usage = board_store.load_usage_day(self.table)
        self.assertEqual(usage["calls"], 1)
        self.assertAlmostEqual(usage["cost"], 0.01)
        import openrouter_usage

        ledger = openrouter_usage.list_usage(
            self.table, from_day=openrouter_usage.utc_today(), to_day=openrouter_usage.utc_today()
        )
        by_id = {app["id"]: app for app in ledger["apps"]}
        self.assertEqual(ledger["payer"]["id"], "lxSoftware")
        self.assertAlmostEqual(by_id["executive-board"]["cost"], 0.01)
        self.assertEqual(by_id["executive-board"]["owners"][0]["id"], "siuTinDei")
        self.assertAlmostEqual(ledger["total"]["cost"], 0.01)

    def test_budget_exhausted_refuses_new_messages(self) -> None:
        self.call("/v1/admin/siutindei/board/settings", "PUT", {"dailyBudgetUsd": 0.5})
        board_store.add_usage_day(self.table, {"promptTokens": 1, "completionTokens": 1, "totalTokens": 2, "cost": 0.6})
        status, body = self.call("/v1/admin/siutindei/board/chat/cfo", "POST", {"text": "hi"})
        self.assertEqual(status, 429)
        self.assertIn("budget", body["message"].lower())

    def test_clear_thread(self) -> None:
        self.call("/v1/admin/siutindei/board/chat/cmo", "POST", {"text": "hello"})
        status, body = self.call("/v1/admin/siutindei/board/chat/cmo", "DELETE")
        self.assertEqual(status, 200)
        self.assertEqual(body["removed"], 2)
        _, thread = self.call("/v1/admin/siutindei/board/chat/cmo")
        self.assertEqual(thread["messages"], [])

    def test_extract_suggested_meeting_tolerates_bad_json(self) -> None:
        text, suggestion = board_chat.extract_suggested_meeting("Reply\nSUGGEST_MEETING: {not json}")
        self.assertIsNone(suggestion)
        self.assertEqual(text, "Reply")

    def test_a_stored_status_loop_is_hidden_and_not_sent_back(self) -> None:
        loop = "\n\n".join(["Go.", "Final.", "OK.", "Writing."] * 3)
        board_store.add_chat_message(self.table, "cto", role="assistant", text=loop)
        status, thread = self.call("/v1/admin/siutindei/board/chat/cto")
        self.assertEqual(status, 200)
        self.assertEqual(thread["messages"][0]["text"], board_chat.STATUS_CHATTER_REPLY)
        self.assertNotIn("Go.", thread["messages"][0]["text"])
        status, body = self.call(
            "/v1/admin/siutindei/board/chat/cto", "POST", {"text": "What is blocking the booking flow?"}
        )
        self.assertEqual(status, 202)
        sent = [m.get("content") or "" for m in self.openrouter.requests[-1]["messages"]]
        self.assertFalse(any("Go." in item and "Writing." in item for item in sent))
        _, job = self.call(f"/v1/admin/siutindei/board/chat/cto/jobs/{body['jobId']}")
        self.assertEqual(job["message"]["text"], "Focus on providers first.")

    def test_a_cut_off_loop_and_the_resend_line_are_not_sent_back(self) -> None:
        cut_off = "Go.\n\nFinal.\n\nOK.\n\nWriting." * 5 + "\n\nWri"
        board_store.add_chat_message(self.table, "cio", role="assistant", text=cut_off)
        board_store.add_chat_message(self.table, "cio", role="assistant", text=board_chat.STATUS_CHATTER_REPLY)
        _, thread = self.call("/v1/admin/siutindei/board/chat/cio")
        self.assertEqual(
            [m["text"] for m in thread["messages"]],
            [board_chat.STATUS_CHATTER_REPLY, board_chat.STATUS_CHATTER_REPLY],
        )
        status, body = self.call(
            "/v1/admin/siutindei/board/chat/cio", "POST", {"text": "What is blocking the booking flow?"}
        )
        self.assertEqual(status, 202)
        sent = [
            m.get("content") or "" for m in self.openrouter.requests[-1]["messages"] if m.get("role") == "assistant"
        ]
        self.assertEqual(sent, [])
        _, job = self.call(f"/v1/admin/siutindei/board/chat/cio/jobs/{body['jobId']}")
        self.assertEqual(job["message"]["text"], "Focus on providers first.")

    def test_a_reasoning_trace_is_dropped_and_asked_again(self) -> None:
        real = self.openrouter
        state = {"n": 0}

        def call(req, timeout=None):
            if not getattr(req, "data", None):
                return real(req, timeout)
            body = json.loads(req.data.decode("utf-8"))
            user = next((m["content"] for m in reversed(body["messages"]) if m["role"] == "user"), "")
            if "directory page" not in user and "answer only" not in user:
                return real(req, timeout)
            self.openrouter.requests.append(body)
            state["n"] += 1
            if state["n"] == 1:
                payload = {
                    "model": "test/model",
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "",
                                "reasoning": "weighing the split for a long time",
                            }
                        }
                    ],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20, "cost": 0.01},
                }
                return _FakeResp(json.dumps(payload).encode("utf-8"))
            return _FakeResp(_completion("Ship the directory page."))

        with patch("openrouter_client.urlrequest.urlopen", call):
            status, body = self.call(
                "/v1/admin/siutindei/board/chat/ceo", "POST", {"text": "What should the directory page say?"}
            )
        self.assertEqual(status, 202)
        _, job = self.call(f"/v1/admin/siutindei/board/chat/ceo/jobs/{body['jobId']}")
        self.assertEqual(job["message"]["text"], "Ship the directory page.")
        self.assertNotIn("weighing the split", job["message"]["text"])
        self.assertGreaterEqual(state["n"], 2)
        retry = self.openrouter.requests[-1]
        last_user = next(m["content"] for m in reversed(retry["messages"]) if m["role"] == "user")
        self.assertIn("reasoning", last_user)
        self.assertNotIn("weighing the split", last_user)

    def test_a_second_reasoning_trace_is_stored_as_empty(self) -> None:
        real = self.openrouter

        def call(req, timeout=None):
            if not getattr(req, "data", None):
                return real(req, timeout)
            body = json.loads(req.data.decode("utf-8"))
            user = next((m["content"] for m in reversed(body["messages"]) if m["role"] == "user"), "")
            if "still thinking" not in user and "answer only" not in user:
                return real(req, timeout)
            payload = {
                "model": "test/model",
                "choices": [
                    {"message": {"role": "assistant", "content": "", "reasoning": "private deliberation trace"}}
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20, "cost": 0.01},
            }
            return _FakeResp(json.dumps(payload).encode("utf-8"))

        with patch("openrouter_client.urlrequest.urlopen", call):
            status, body = self.call("/v1/admin/siutindei/board/chat/cfo", "POST", {"text": "still thinking out loud"})
        self.assertEqual(status, 202)
        _, job = self.call(f"/v1/admin/siutindei/board/chat/cfo/jobs/{body['jobId']}")
        self.assertEqual(job["message"]["text"], "(empty reply)")
        self.assertNotIn("private deliberation", job["message"]["text"])

    def test_a_reasoning_retry_keeps_the_tool_results(self) -> None:
        from types import SimpleNamespace

        import board_tools_core

        messages = [{"role": "user", "content": "File the approval"}]
        board_tools_core.finish_loop(
            [
                {"role": "user", "content": "File the approval"},
                {
                    "role": "tool",
                    "tool_call_id": "call-1",
                    "content": '{"approvalId": "ap-1", "status": "pending_approval"}',
                },
            ],
            text="",
            usage={},
            model="test/model",
        )
        result = SimpleNamespace(
            text="",
            usage={"promptTokens": 1, "completionTokens": 1, "totalTokens": 2, "cost": 0},
            model="test/model",
            completion=SimpleNamespace(
                raw={"choices": [{"message": {"content": "", "reasoning": "private deliberation trace"}}]}
            ),
        )
        seen: dict[str, Any] = {}

        def fake(**kwargs: Any) -> Any:
            seen.update(kwargs)
            return SimpleNamespace(
                raw={"choices": [{"message": {"content": "Filed for approval."}}]},
                usage={"promptTokens": 1, "completionTokens": 1, "totalTokens": 2, "cost": 0},
            )

        with patch.object(board_budget, "board_completion", side_effect=fake):
            text, _usage = board_chat._drop_reasoning_trace(self.table, {}, messages, result)
        self.assertEqual(text, "Filed for approval.")
        self.assertIn("tool", [message["role"] for message in seen["messages"]])
        self.assertIn("already ran", seen["messages"][-1]["content"])
        self.assertNotIn("private deliberation", json.dumps(seen["messages"]))
        self.assertNotIn("tools", seen)


class TestStatusChatter(unittest.TestCase):
    def test_a_repeated_status_cycle_is_dropped_and_a_real_answer_is_kept(self) -> None:
        cycle = ["Go.", "Final.", "OK.", "Writing."]
        loop = "\n\n".join(cycle * 3)
        self.assertEqual(openrouter_message.visible_chat_text(loop), "")
        self.assertTrue(openrouter_message.is_status_chatter(loop))
        self.assertEqual(
            openrouter_message.visible_chat_text(loop + "\n\nThe booking flow is blocked on issue 42."),
            "The booking flow is blocked on issue 42.",
        )
        self.assertEqual(
            openrouter_message.visible_chat_text("Go. Final. OK. Writing. " * 3),
            "",
        )
        self.assertEqual(openrouter_message.visible_chat_text("Go.Final.OK.Writing." * 3), "")
        self.assertEqual(
            openrouter_message.visible_chat_text("OK. The site is still in pre-launch."),
            "OK. The site is still in pre-launch.",
        )
        self.assertEqual(
            openrouter_message.visible_chat_text("We should go. Final numbers look fine."),
            "We should go. Final numbers look fine.",
        )
        self.assertFalse(openrouter_message.is_status_chatter("We should go. Final numbers look fine."))

    def test_tool_replay_drops_a_status_word_and_keeps_a_sentence(self) -> None:
        self.assertIsNone(openrouter_message.replay_content("Go.", with_tools=True))
        self.assertIsNone(openrouter_message.replay_content("OK.", with_tools=True))
        self.assertEqual(openrouter_message.replay_content("Go.", with_tools=False), "Go.")
        self.assertEqual(
            openrouter_message.replay_content("I'll check the open issues.", with_tools=True),
            "I'll check the open issues.",
        )
        self.assertEqual(
            openrouter_message.replay_content("I'll check the open issues. Go.", with_tools=True),
            "I'll check the open issues.",
        )
        self.assertIsNone(openrouter_message.replay_content("Okay, writing.", with_tools=True))
        self.assertIsNone(openrouter_message.replay_content("Done.", with_tools=True))
        self.assertEqual(
            openrouter_message.replay_content("Plan:\n- step one\n- step two\nOK.", with_tools=True),
            "Plan:\n- step one\n- step two",
        )
        fence = "```\nkeep\nOK.\nthis\n```"
        self.assertEqual(openrouter_message.replay_content(fence, with_tools=True), "```\nkeep\nthis\n```")

    def test_a_cut_off_cycle_and_shorter_wording_are_chatter(self) -> None:
        cut_off = "Go.\n\nFinal.\n\nOK.\n\nWriting." * 5 + "\n\nWri"
        self.assertEqual(openrouter_message.visible_chat_text(cut_off), "")
        self.assertTrue(openrouter_message.is_status_chatter(cut_off))
        self.assertEqual(board_chat.present_assistant_text(cut_off), board_chat.STATUS_CHATTER_REPLY)
        self.assertEqual(openrouter_message.visible_chat_text("Go.Final.OK.Writing.Wri"), "")
        for chatter in ("Go. Final. OK.", "Okay, writing.", "Done. Proceed. OK. Writing.", "Go. Final."):
            self.assertEqual(openrouter_message.visible_chat_text(chatter), "", chatter)
            self.assertTrue(openrouter_message.is_status_chatter(chatter), chatter)
        self.assertEqual(openrouter_message.visible_chat_text("OK."), "OK.")
        self.assertEqual(openrouter_message.visible_chat_text("Done."), "Done.")
        self.assertEqual(
            openrouter_message.visible_chat_text("Okay, writing the notes."),
            "Okay, writing the notes.",
        )
        self.assertEqual(
            openrouter_message.visible_chat_text("Done. The deploy finished. Proceed with the rollout."),
            "Done. The deploy finished. Proceed with the rollout.",
        )
        self.assertEqual(
            openrouter_message.visible_chat_text("OK. Go. The site is still in pre-launch."),
            "OK. Go. The site is still in pre-launch.",
        )

    def test_removing_a_cycle_keeps_the_original_separators(self) -> None:
        cycle = "\n\n".join(["Go.", "Final.", "OK.", "Writing."])
        table = "| a | b |\n|---|---|\n| 1 | 2 |"
        self.assertEqual(openrouter_message.visible_chat_text(f"{table}\n\n{cycle}"), table)
        paragraphs = "Alpha stays put.\n\nBeta stays put."
        self.assertEqual(openrouter_message.visible_chat_text(f"{paragraphs}\n\n{cycle}"), paragraphs)
        self.assertEqual(
            openrouter_message.visible_chat_text(f"One. Two.\n\n{cycle}"),
            "One. Two.",
        )
        fence = "```\nkeep this\nline\n```"
        self.assertEqual(openrouter_message.visible_chat_text(f"{fence}\n\nGo.\n\nFinal.\n\nOK."), fence)
        self.assertEqual(
            openrouter_message.visible_chat_text("Go. Final. OK. The booking flow is blocked on issue 42."),
            "The booking flow is blocked on issue 42.",
        )


# ---------------------------------------------------------------------------
# Meetings and actions
# ---------------------------------------------------------------------------


class TestMeetings(BoardTestCase):
    def test_standup_runs_all_phases_inline(self) -> None:
        status, body = self.call("/v1/admin/siutindei/board/meetings", "POST", {"mode": "standup"})
        self.assertEqual(status, 202)
        meeting_id = body["meetingId"]
        status, body = self.call(f"/v1/admin/siutindei/board/meetings/{meeting_id}")
        self.assertEqual(status, 200)
        meeting = body["meeting"]
        self.assertEqual(meeting["status"], "succeeded")
        self.assertEqual(meeting["phase"], "done")
        self.assertEqual(len(meeting["agenda"]), 3)
        self.assertEqual(meeting["minutes"]["headline"], "Ship a closed beta in six weeks.")
        phases = [t["phase"] for t in body["turns"]]
        self.assertEqual(phases.count("agenda"), 1)
        self.assertEqual(phases.count("positions"), 3)
        self.assertEqual(phases.count("synthesis"), 1)
        self.assertNotIn("challenge", phases)
        self.assertAlmostEqual(meeting["usage"]["cost"], 0.05)
        absent = {row["id"]: row["reason"] for row in meeting["minutes"]["absent"]}
        self.assertEqual(set(absent), {"cfo", "cpo", "cto", "cio", "ciso"})
        self.assertEqual(absent["cfo"], "Cost is inside the cap.")
        self.assertIn("nothing is sent", meeting["minutes"]["questionsForOwner"][0])
        self.assertIn("How much can you spend on ads?", meeting["minutes"]["questionsForOwner"][0])
        # Minutes cap "now" actions at three; the fourth is demoted.
        priorities = [a["priority"] for a in meeting["minutes"]["actions"]]
        self.assertEqual(priorities.count("now"), 3)
        self.assertEqual(len(meeting["createdActionIds"]), 5)
        status, actions = self.call("/v1/admin/siutindei/board/actions", query="status=open")
        self.assertEqual(len(actions["actions"]), 5)
        self.assertEqual(actions["actions"][0]["priority"], "now")
        # Staff is off, so "prospector" is not an active seat: every action stays with the founder.
        self.assertEqual([a["assignee"] for a in actions["actions"]], [""] * 5)
        self.assertEqual(len(board_store.load_decision_log(self.table)), 1)
        minutes_request = next(
            r for r in self.openrouter.requests if "Write the minutes" in r["messages"][-1]["content"]
        )
        self.assertEqual(minutes_request["model"], "openai/gpt-4.1-mini")
        self.assertEqual(minutes_request["models"], ["anthropic/claude-sonnet-4"])
        spoken = [t for t in body["turns"] if t.get("kind") != "tool"]
        self.assertTrue(spoken)
        self.assertEqual({t.get("model") for t in spoken}, {"test/model"})
        prompt = minutes_request["messages"][-1]["content"]
        self.assertIn("Who can take an action:", prompt)
        self.assertIn("No staff seats are active", prompt)
        self.assertIn('"assignee": "active seat id | persona id | founder"', prompt)
        # Every persona was briefed with its own system prompt and the context pack.
        position_requests = [
            r for r in self.openrouter.requests if "For EACH agenda item" in r["messages"][-1]["content"]
        ]
        self.assertEqual(len(position_requests), 3)
        self.assertTrue(all("FACT SHEET" in r["messages"][1]["content"] for r in position_requests))
        self.assertTrue(all("CONTEXT DATA" not in r["messages"][1]["content"] for r in position_requests))
        self.assertTrue(all("tools" not in r for r in position_requests))
        self.assertLess(meeting["promptTokenEstimate"], 300_000)

    def test_one_member_timeout_does_not_fail_the_standup(self) -> None:
        from openrouter_client import OpenRouterError

        real = board_meeting._call  # noqa: SLF001

        def flaky(table, doc, *, messages, **kwargs):
            system = messages[0]["content"] if messages else ""
            if "(CMO)" in system and kwargs.get("tag") == "board_meeting_position":
                raise OpenRouterError("OpenRouter request timed out: wall-clock budget exhausted")
            return real(table, doc, messages=messages, **kwargs)

        with patch.object(board_meeting, "_call", side_effect=flaky):
            status, body = self.call("/v1/admin/siutindei/board/meetings", "POST", {"mode": "standup"})
        self.assertEqual(status, 202)
        _, body = self.call(f"/v1/admin/siutindei/board/meetings/{body['meetingId']}")
        meeting = body["meeting"]
        self.assertEqual(meeting["status"], "succeeded")
        positions = [t for t in body["turns"] if t["phase"] == "positions"]
        self.assertEqual(len(positions), 3)
        cmo = next(t for t in positions if t["personaId"] == "cmo")
        self.assertEqual(cmo["text"], board_meeting.POSITION_SKIPPED_TEXT)
        self.assertIn("wall-clock", cmo["data"]["skipped"])
        self.assertTrue(all(t["personaId"] == "cmo" or "closed beta" in t["text"] for t in positions))

    def test_every_member_timing_out_fails_the_standup(self) -> None:
        from openrouter_client import OpenRouterError

        def dead(table, doc, *, messages, **kwargs):  # noqa: ARG001
            raise OpenRouterError("OpenRouter request timed out: wall-clock budget exhausted")

        with patch.object(board_meeting, "_call", side_effect=dead):
            status, body = self.call("/v1/admin/siutindei/board/meetings", "POST", {"mode": "standup"})
        self.assertEqual(status, 202)
        _, body = self.call(f"/v1/admin/siutindei/board/meetings/{body['meetingId']}")
        self.assertEqual(body["meeting"]["status"], "failed")
        self.assertIn("wall-clock", body["meeting"]["errorMessage"])

    def test_deep_dive_requires_topic_and_runs_challenge(self) -> None:
        status, body = self.call("/v1/admin/siutindei/board/meetings", "POST", {"mode": "deepDive"})
        self.assertEqual(status, 400)
        status, body = self.call(
            "/v1/admin/siutindei/board/meetings", "POST", {"mode": "deepDive", "topic": "Provider onboarding"}
        )
        self.assertEqual(status, 202)
        _, body = self.call(f"/v1/admin/siutindei/board/meetings/{body['meetingId']}")
        phases = [t["phase"] for t in body["turns"]]
        self.assertEqual(phases.count("challenge"), 3)  # chair summary + two rebuttals
        self.assertEqual(body["meeting"]["agenda"][0]["title"], "Provider onboarding")
        self.assertEqual(body["meeting"]["status"], "succeeded")

    def test_second_meeting_reaffirms_duplicate_actions(self) -> None:
        self.call("/v1/admin/siutindei/board/meetings", "POST", {"mode": "standup"})
        _, first = self.call("/v1/admin/siutindei/board/actions", query="status=open")
        self.assertEqual(len(first["actions"]), 5)
        status, body = self.call("/v1/admin/siutindei/board/meetings", "POST", {"mode": "standup"})
        self.assertEqual(status, 202)
        _, meeting = self.call(f"/v1/admin/siutindei/board/meetings/{body['meetingId']}")
        self.assertEqual(meeting["meeting"]["createdActionIds"], [])
        self.assertEqual(len(meeting["meeting"]["reaffirmedActionIds"]), 5)
        _, second = self.call("/v1/admin/siutindei/board/actions", query="status=open")
        self.assertEqual(len(second["actions"]), 5)
        self.assertEqual(len(second["actions"][0]["reaffirmedByMeetingIds"]), 1)

    def test_a_dismissed_action_is_not_opened_again(self) -> None:
        self.call("/v1/admin/siutindei/board/meetings", "POST", {"mode": "standup"})
        _, first = self.call("/v1/admin/siutindei/board/actions", query="status=open")
        target = next(a for a in first["actions"] if a["title"] == "Pick the beta launch date")
        self.call(f"/v1/admin/siutindei/board/actions/{target['actionId']}", "PUT", {"status": "dismissed"})
        status, body = self.call("/v1/admin/siutindei/board/meetings", "POST", {"mode": "standup"})
        self.assertEqual(status, 202)
        _, meeting = self.call(f"/v1/admin/siutindei/board/meetings/{body['meetingId']}")
        self.assertEqual(meeting["meeting"]["createdActionIds"], [])
        self.assertEqual(len(meeting["meeting"]["reaffirmedActionIds"]), 4)
        import board_context

        roster = board_personas.effective_roster(board_store.load_member_overrides(self.table))
        pack = board_context.build_context_pack(self.table, board_store.load_settings(self.table), roster=roster)
        self.assertIn("Do not open this again; it was dismissed.", pack["text"])
        self.assertIn("Pick the beta launch date", pack["text"])

    def test_array_positions_are_kept_and_garbage_is_not_stored(self) -> None:
        real = self.openrouter

        def call(req, timeout=None):
            if not getattr(req, "data", None):
                return real(req, timeout)
            body = json.loads(req.data.decode("utf-8"))
            user = next((m["content"] for m in reversed(body["messages"]) if m["role"] == "user"), "")
            system = body["messages"][0]["content"]
            if "For EACH agenda item" not in user and "could not be read as positions" not in user:
                return real(req, timeout)
            if "(CMO)" in system:
                return _FakeResp(
                    _completion(
                        [
                            {
                                "agendaIndex": 1,
                                "position": "Publish the directory page.",
                                "risks": [],
                                "proposedActions": [
                                    {
                                        "title": "Publish the directory page",
                                        "detail": "Ship the page.",
                                        "priority": "now",
                                        "effort": "S",
                                    }
                                ],
                            }
                        ]
                    )
                )
            if "(COO)" in system:
                return _FakeResp(_completion("NOT JSON {{{ garbage-token-xyz"))
            return real(req, timeout)

        with patch("openrouter_client.urlrequest.urlopen", call):
            status, body = self.call("/v1/admin/siutindei/board/meetings", "POST", {"mode": "standup"})
        self.assertEqual(status, 202)
        _, meeting = self.call(f"/v1/admin/siutindei/board/meetings/{body['meetingId']}")
        self.assertEqual(meeting["meeting"]["status"], "succeeded")
        positions = [t for t in meeting["turns"] if t["phase"] == "positions"]
        cmo = next(t for t in positions if t["personaId"] == "cmo")
        coo = next(t for t in positions if t["personaId"] == "coo")
        self.assertIn("Publish the directory page", cmo["text"])
        self.assertNotIn("[", cmo["text"][:1])
        self.assertEqual(cmo["data"]["items"][0]["proposedActions"][0]["title"], "Publish the directory page")
        self.assertIn("No position.", coo["text"])
        self.assertNotIn("garbage-token-xyz", coo["text"])
        self.assertNotIn("garbage-token-xyz", json.dumps(coo["data"]))

    def _openrouter_when(self, replies: list[tuple[str, Any]]):
        real = self.openrouter

        def call(req, timeout=None):
            if not getattr(req, "data", None):
                return real(req, timeout)
            body = json.loads(req.data.decode("utf-8"))
            user = next((m["content"] for m in reversed(body["messages"]) if m["role"] == "user"), "")
            for needle, content in replies:
                if needle in user:
                    self.openrouter.requests.append(body)
                    return _FakeResp(_completion(content))
            return real(req, timeout)

        return call

    def test_an_array_agenda_runs_the_standup(self) -> None:
        agenda = [
            {"title": "Launch date", "question": "When do we go live?", "whyNow": "Runway."},
            {"title": "Pricing", "question": "What take rate?", "whyNow": "Revenue."},
            {"title": "Providers", "question": "How many providers first?", "whyNow": "Supply."},
        ]
        with patch("openrouter_client.urlrequest.urlopen", self._openrouter_when([("Draft the agenda", agenda)])):
            status, body = self.call("/v1/admin/siutindei/board/meetings", "POST", {"mode": "standup"})
        self.assertEqual(status, 202)
        _, meeting = self.call(f"/v1/admin/siutindei/board/meetings/{body['meetingId']}")
        self.assertEqual(meeting["meeting"]["status"], "succeeded")
        self.assertEqual([item["title"] for item in meeting["meeting"]["agenda"]], [item["title"] for item in agenda])
        agenda_calls = [r for r in self.openrouter.requests if "Draft the agenda" in r["messages"][-1]["content"]]
        self.assertEqual(len(agenda_calls), 1)

    def test_an_array_challenge_runs_the_deep_dive(self) -> None:
        conflicts = [
            {
                "topic": "Beta scope",
                "summary": "CTO and CPO disagree on scope.",
                "askedOf": ["cto", "cpo"],
                "question": "What is the minimum?",
            }
        ]
        with patch(
            "openrouter_client.urlrequest.urlopen",
            self._openrouter_when([("most consequential disagreements", conflicts)]),
        ):
            status, body = self.call(
                "/v1/admin/siutindei/board/meetings", "POST", {"mode": "deepDive", "topic": "Provider onboarding"}
            )
        self.assertEqual(status, 202)
        _, meeting = self.call(f"/v1/admin/siutindei/board/meetings/{body['meetingId']}")
        self.assertEqual(meeting["meeting"]["status"], "succeeded")
        self.assertEqual([t["phase"] for t in meeting["turns"]].count("challenge"), 3)

    def test_minutes_that_are_an_array_are_asked_once(self) -> None:
        minutes = {"headline": "Ship a closed beta in six weeks.", "actions": []}
        with patch(
            "openrouter_client.urlrequest.urlopen",
            self._openrouter_when(
                [
                    ("could not be used", minutes),
                    ("Write the minutes", [{"headline": "not an object"}, {"headline": "a second one"}]),
                ]
            ),
        ):
            status, body = self.call("/v1/admin/siutindei/board/meetings", "POST", {"mode": "standup"})
        self.assertEqual(status, 202)
        _, meeting = self.call(f"/v1/admin/siutindei/board/meetings/{body['meetingId']}")
        self.assertEqual(meeting["meeting"]["status"], "succeeded")
        self.assertEqual(meeting["meeting"]["minutes"]["headline"], "Ship a closed beta in six weeks.")
        asked = [
            r
            for r in self.openrouter.requests
            if any("Write the minutes" in m.get("content", "") for m in r["messages"])
        ]
        self.assertEqual(len(asked), 2)
        self.assertEqual(asked[1]["messages"][-2]["role"], "assistant")
        self.assertIn("not an object", asked[1]["messages"][-2]["content"])

    def test_minutes_that_stay_an_array_fail_the_meeting(self) -> None:
        with patch(
            "openrouter_client.urlrequest.urlopen",
            self._openrouter_when(
                [
                    ("could not be used", [{"headline": "not an object"}, {"headline": "a second one"}]),
                    ("Write the minutes", [{"headline": "not an object"}, {"headline": "a second one"}]),
                ]
            ),
        ):
            status, body = self.call("/v1/admin/siutindei/board/meetings", "POST", {"mode": "standup"})
        self.assertEqual(status, 202)
        _, meeting = self.call(f"/v1/admin/siutindei/board/meetings/{body['meetingId']}")
        self.assertEqual(meeting["meeting"]["status"], "failed")
        self.assertIn("not an object", meeting["meeting"]["errorMessage"])
        self.assertIn("headline", meeting["meeting"]["errorMessage"])

    def test_minutes_cut_off_at_the_limit_are_asked_again_with_room(self) -> None:
        real = self.openrouter
        cut = '[ {\n  "headline": "Day 8 post-launch: batch-one emails unconfirmed, three founder answers needed this w'

        def call(req, timeout=None):
            if not getattr(req, "data", None):
                return real(req, timeout)
            body = json.loads(req.data.decode("utf-8"))
            if not any("Write the minutes" in str(m.get("content") or "") for m in body["messages"]):
                return real(req, timeout)
            self.openrouter.requests.append(body)
            if len([m for m in body["messages"] if m["role"] == "assistant"]) == 0:
                payload = json.loads(_completion(cut))
                payload["choices"][0]["finish_reason"] = "length"
                return _FakeResp(json.dumps(payload).encode("utf-8"))
            return _FakeResp(_completion({"headline": "Ship a closed beta in six weeks.", "actions": []}))

        with patch("openrouter_client.urlrequest.urlopen", call):
            status, body = self.call("/v1/admin/siutindei/board/meetings", "POST", {"mode": "standup"})
        self.assertEqual(status, 202)
        _, meeting = self.call(f"/v1/admin/siutindei/board/meetings/{body['meetingId']}")
        self.assertEqual(meeting["meeting"]["status"], "succeeded")
        self.assertEqual(meeting["meeting"]["minutes"]["headline"], "Ship a closed beta in six weeks.")
        asked = [
            r
            for r in self.openrouter.requests
            if any("Write the minutes" in m.get("content", "") for m in r["messages"])
        ]
        self.assertEqual([r["max_tokens"] for r in asked], [4000, board_budget.CUT_OFF_RETRY_TOKENS])
        self.assertIn("cut off", asked[1]["messages"][-1]["content"])

    def test_a_misnamed_agenda_list_runs_the_standup(self) -> None:
        agenda = {
            "agenda": [
                {"title": "Launch date", "question": "When do we go live?", "whyNow": "Runway."},
                {"title": "Pricing", "question": "What take rate?", "whyNow": "Revenue."},
                {"title": "Providers", "question": "How many providers first?", "whyNow": "Supply."},
            ]
        }
        with patch("openrouter_client.urlrequest.urlopen", self._openrouter_when([("Draft the agenda", agenda)])):
            status, body = self.call("/v1/admin/siutindei/board/meetings", "POST", {"mode": "standup"})
        self.assertEqual(status, 202)
        _, meeting = self.call(f"/v1/admin/siutindei/board/meetings/{body['meetingId']}")
        self.assertEqual(meeting["meeting"]["status"], "succeeded")
        self.assertEqual(
            [item["title"] for item in meeting["meeting"]["agenda"]],
            [item["title"] for item in agenda["agenda"]],
        )
        agenda_calls = [
            r
            for r in self.openrouter.requests
            if any("Draft the agenda" in m.get("content", "") for m in r["messages"])
        ]
        self.assertEqual(len(agenda_calls), 1)

    def test_an_empty_agenda_is_asked_once(self) -> None:
        good = {
            "items": [
                {"title": "Launch date", "question": "When do we go live?", "whyNow": "Runway."},
                {"title": "Pricing", "question": "What take rate?", "whyNow": "Revenue."},
                {"title": "Providers", "question": "How many providers first?", "whyNow": "Supply."},
            ]
        }
        with patch(
            "openrouter_client.urlrequest.urlopen",
            self._openrouter_when([("could not be used", good), ("Draft the agenda", [])]),
        ):
            status, body = self.call("/v1/admin/siutindei/board/meetings", "POST", {"mode": "standup"})
        self.assertEqual(status, 202)
        _, meeting = self.call(f"/v1/admin/siutindei/board/meetings/{body['meetingId']}")
        self.assertEqual(meeting["meeting"]["status"], "succeeded")
        self.assertEqual(meeting["meeting"]["agenda"][0]["title"], "Launch date")
        asked = [
            r
            for r in self.openrouter.requests
            if any("Draft the agenda" in m.get("content", "") for m in r["messages"])
        ]
        self.assertEqual(len(asked), 2)
        self.assertNotIn('""', asked[1]["messages"][-1]["content"])

    def test_prose_before_an_agenda_array_is_read(self) -> None:
        agenda = [
            {"title": "Launch date", "question": "When do we go live?", "whyNow": "Runway."},
            {"title": "Pricing", "question": "What take rate?", "whyNow": "Revenue."},
            {"title": "Providers", "question": "How many providers first?", "whyNow": "Supply."},
        ]
        with patch(
            "openrouter_client.urlrequest.urlopen",
            self._openrouter_when([("Draft the agenda", "Here is the agenda.\n" + json.dumps(agenda))]),
        ):
            status, body = self.call("/v1/admin/siutindei/board/meetings", "POST", {"mode": "standup"})
        self.assertEqual(status, 202)
        _, meeting = self.call(f"/v1/admin/siutindei/board/meetings/{body['meetingId']}")
        self.assertEqual(meeting["meeting"]["status"], "succeeded")
        self.assertEqual([item["title"] for item in meeting["meeting"]["agenda"]], [item["title"] for item in agenda])

    def test_agenda_prose_keeps_the_reply_on_the_meeting(self) -> None:
        prose = "I would rather discuss pricing in prose."
        with patch(
            "openrouter_client.urlrequest.urlopen",
            self._openrouter_when([("could not be used", prose), ("Draft the agenda", prose)]),
        ):
            status, body = self.call("/v1/admin/siutindei/board/meetings", "POST", {"mode": "standup"})
        self.assertEqual(status, 202)
        _, meeting = self.call(f"/v1/admin/siutindei/board/meetings/{body['meetingId']}")
        self.assertEqual(meeting["meeting"]["status"], "failed")
        error = meeting["meeting"]["errorMessage"]
        self.assertIn("not valid JSON", error)
        self.assertIn("pricing", error)
        self.assertNotIn("not an object", error)

    def test_a_misnamed_conflict_list_runs_the_deep_dive(self) -> None:
        conflicts = {
            "disagreements": [
                {
                    "topic": "Beta scope",
                    "summary": "CTO and CPO disagree on scope.",
                    "askedOf": ["cto", "cpo"],
                    "question": "What is the minimum?",
                }
            ]
        }
        with patch(
            "openrouter_client.urlrequest.urlopen",
            self._openrouter_when([("most consequential disagreements", conflicts)]),
        ):
            status, body = self.call(
                "/v1/admin/siutindei/board/meetings", "POST", {"mode": "deepDive", "topic": "Provider onboarding"}
            )
        self.assertEqual(status, 202)
        _, meeting = self.call(f"/v1/admin/siutindei/board/meetings/{body['meetingId']}")
        self.assertEqual(meeting["meeting"]["status"], "succeeded")
        self.assertEqual([t["phase"] for t in meeting["turns"]].count("challenge"), 3)

    def test_action_status_and_note_update(self) -> None:
        self.call("/v1/admin/siutindei/board/meetings", "POST", {"mode": "standup"})
        _, body = self.call("/v1/admin/siutindei/board/actions")
        action_id = body["actions"][0]["actionId"]
        status, body = self.call(
            f"/v1/admin/siutindei/board/actions/{action_id}", "PUT", {"status": "done", "note": "Done Monday"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(body["action"]["status"], "done")
        self.assertEqual(body["action"]["note"], "Done Monday")
        status, _ = self.call(f"/v1/admin/siutindei/board/actions/{action_id}", "PUT", {"status": "bogus"})
        self.assertEqual(status, 400)
        _, listing = self.call("/v1/admin/siutindei/board/actions", query="status=open")
        self.assertEqual(len(listing["actions"]), 4)

    def test_cancel_running_meeting(self) -> None:
        doc = {
            "meetingId": "m1",
            "status": "running",
            "mode": "standup",
            "phase": "positions",
            "phaseState": "running",
            "createdAt": board_store.now_iso(),
            "updatedAt": board_store.now_iso(),
        }
        board_store.put_meeting(self.table, doc)
        status, body = self.call("/v1/admin/siutindei/board/meetings/m1/cancel", "POST")
        self.assertEqual(status, 200)
        self.assertEqual(body["meeting"]["status"], "cancelled")
        status, _ = self.call("/v1/admin/siutindei/board/meetings", "POST", {"mode": "standup"})
        self.assertEqual(status, 202, "a cancelled meeting must not block a new one")

    def test_running_meeting_blocks_second_start(self) -> None:
        board_store.put_meeting(
            self.table,
            {
                "meetingId": "m2",
                "status": "running",
                "mode": "standup",
                "phase": "agenda",
                "createdAt": board_store.now_iso(),
                "updatedAt": board_store.now_iso(),
            },
        )
        status, body = self.call("/v1/admin/siutindei/board/meetings", "POST", {"mode": "standup"})
        self.assertEqual(status, 409)
        self.assertIn("already running", body["message"])

    def test_stale_running_meeting_is_marked_failed(self) -> None:
        board_store.put_meeting(
            self.table,
            {
                "meetingId": "old",
                "status": "running",
                "mode": "standup",
                "phase": "positions",
                "createdAt": "2020-01-01T00:00:00.000Z",
                "updatedAt": "2020-01-01T00:00:00.000Z",
            },
        )
        _, body = self.call("/v1/admin/siutindei/board/meetings/old")
        self.assertEqual(body["meeting"]["status"], "failed")
        self.assertIn("stalled", body["meeting"]["errorMessage"])

    def test_phase_claim_is_idempotent(self) -> None:
        board_store.put_meeting(
            self.table,
            {
                "meetingId": "m3",
                "status": "running",
                "mode": "standup",
                "phase": "agenda",
                "phaseState": "pending",
                "createdAt": board_store.now_iso(),
                "updatedAt": board_store.now_iso(),
            },
        )
        self.assertTrue(
            board_store.claim_meeting_phase(
                self.table, "m3", expected_phase="agenda", stale_before_iso="2000-01-01T00:00:00.000Z"
            )
        )
        self.assertFalse(
            board_store.claim_meeting_phase(
                self.table, "m3", expected_phase="agenda", stale_before_iso="2000-01-01T00:00:00.000Z"
            )
        )
        self.assertFalse(
            board_store.claim_meeting_phase(
                self.table, "m3", expected_phase="positions", stale_before_iso="2000-01-01T00:00:00.000Z"
            )
        )

    def test_schedule_trigger_respects_settings(self) -> None:
        tuesday = datetime(2026, 12, 15, 6, 0, tzinfo=timezone(timedelta(hours=8)))
        with patch("board_cycle.clock", return_value=tuesday):
            http_call({"internal": "board_meeting", "slot": "morning"}, None)
            self.assertEqual(board_store.list_meetings(self.table), [])
            self.call("/v1/admin/siutindei/board/settings", "PUT", {"schedule": {"morningEnabled": True}})
            http_call({"internal": "board_meeting", "slot": "morning"}, None)
            meetings = board_store.list_meetings(self.table)
            self.assertEqual(len(meetings), 1)
            self.assertEqual(meetings[0]["trigger"], "schedule:morning")
            self.assertEqual(meetings[0]["status"], "succeeded")
            self.assertEqual(meetings[0]["purpose"], "")
            http_call({"internal": "board_meeting", "slot": "evening"}, None)
            self.assertEqual(len(board_store.list_meetings(self.table)), 1)

    def test_monday_morning_is_the_strategy_review(self) -> None:
        monday = datetime(2026, 12, 14, 6, 0, tzinfo=timezone(timedelta(hours=8)))
        self.call(
            "/v1/admin/siutindei/board/settings",
            "PUT",
            {"schedule": {"morningEnabled": True, "eveningEnabled": True}},
        )
        with patch("board_cycle.clock", return_value=monday):
            http_call({"internal": "board_meeting", "slot": "morning"}, None)
            http_call({"internal": "board_meeting", "slot": "evening"}, None)
        meetings = {str(row.get("trigger")): row for row in board_store.list_meetings(self.table)}
        self.assertEqual(meetings["schedule:morning"]["mode"], "deepDive")
        self.assertEqual(meetings["schedule:morning"]["purpose"], "strategy")
        self.assertEqual(meetings["schedule:morning"]["topic"], "Weekly strategy review")
        self.assertEqual(meetings["schedule:morning"]["status"], "succeeded")
        self.assertEqual(meetings["schedule:evening"]["purpose"], "")
        self.assertNotEqual(meetings["schedule:evening"]["mode"], "deepDive")

    def test_schedule_trigger_ignores_other_board_key(self) -> None:
        tuesday = datetime(2026, 12, 15, 6, 0, tzinfo=timezone(timedelta(hours=8)))
        self.call("/v1/admin/siutindei/board/settings", "PUT", {"schedule": {"morningEnabled": True}})
        with patch("board_cycle.clock", return_value=tuesday):
            http_call(
                {"internal": "board_meeting", "slot": "morning", "boardKey": "lxSoftware"},
                None,
            )
            self.assertEqual(board_store.list_meetings(self.table), [])
            http_call(
                {"internal": "board_meeting", "slot": "morning", "boardKey": BOARD_KEY},
                None,
            )
            self.assertEqual(len(board_store.list_meetings(self.table)), 1)

    def test_a_position_retry_shows_the_bad_reply_without_tools(self) -> None:
        real = self.openrouter

        def call(req, timeout=None):
            if not getattr(req, "data", None):
                return real(req, timeout)
            body = json.loads(req.data.decode("utf-8"))
            self.openrouter.requests.append(body)
            system = body["messages"][0]["content"]
            user = next((m["content"] for m in reversed(body["messages"]) if m["role"] == "user"), "")
            if "(COO)" not in system:
                return real(req, timeout)
            if "could not be read as positions" in user:
                self.assertNotIn("tools", body)
                assistant = [m["content"] for m in body["messages"] if m.get("role") == "assistant"]
                self.assertTrue(assistant)
                self.assertIn("[", assistant[-1])
                return _FakeResp(
                    _completion({"items": [{"agendaIndex": 1, "position": "Recovered after the bad reply."}]})
                )
            if "For EACH agenda item" in user:
                return _FakeResp(_completion('["ship it"]'))
            return real(req, timeout)

        with patch("openrouter_client.urlrequest.urlopen", call):
            status, body = self.call("/v1/admin/siutindei/board/meetings", "POST", {"mode": "standup"})
        self.assertEqual(status, 202)
        _, body = self.call(f"/v1/admin/siutindei/board/meetings/{body['meetingId']}")
        positions = [t for t in body["turns"] if t["phase"] == "positions" and t.get("kind") != "tool"]
        coo = next(t for t in positions if t["personaId"] == "coo")
        self.assertIn("Recovered after the bad reply.", coo["text"])
        self.assertNotIn("ship it", coo["text"])


class TestBoardKeyRouting(unittest.TestCase):
    def test_missing_or_blank_board_key_is_this_board(self) -> None:
        self.assertTrue(board_store.event_targets_this_board(None))
        self.assertTrue(board_store.event_targets_this_board({}))
        self.assertTrue(board_store.event_targets_this_board({"boardKey": ""}))
        self.assertTrue(board_store.event_targets_this_board({"boardKey": BOARD_KEY}))
        self.assertFalse(board_store.event_targets_this_board({"boardKey": "lxSoftware"}))


class TestNormalizers(unittest.TestCase):
    def test_normalize_minutes_defaults_unknown_persona_to_chair(self) -> None:
        minutes = board_meeting.normalize_minutes(
            {
                "headline": "H",
                "actions": [
                    {"title": "Do X", "persona": "intern", "priority": "urgent", "effort": "XL", "dueInDays": "soon"}
                ],
                "risks": [{"text": "R", "owner": "nobody", "severity": "extreme"}],
            },
            agenda=[{"title": "A", "question": "Q"}],
            persona_ids={"ceo", "cto"},
            default_persona="ceo",
        )
        self.assertEqual(minutes["actions"][0]["persona"], "ceo")
        self.assertEqual(minutes["actions"][0]["priority"], "next")
        self.assertEqual(minutes["actions"][0]["effort"], "M")
        self.assertIsNone(minutes["actions"][0]["dueInDays"])
        self.assertEqual(minutes["risks"][0]["severity"], "medium")

    def test_normalize_minutes_keeps_only_valid_assignees(self) -> None:
        minutes = board_meeting.normalize_minutes(
            {
                "actions": [
                    {"title": "Founder decides", "assignee": "founder"},
                    {"title": "Seat works", "assignee": " Prospector "},
                    {"title": "Inactive seat", "assignee": "architect"},
                    {"title": "Executive works", "assignee": "cfo"},
                    {"title": "Unknown", "assignee": "intern"},
                    {"title": "Missing"},
                ]
            },
            agenda=[],
            persona_ids={"ceo", "cfo"},
            default_persona="ceo",
            active_seat_ids={"prospector"},
        )
        by_title = {a["title"]: a.get("assignee") for a in minutes["actions"]}
        self.assertEqual(
            by_title,
            {
                "Founder decides": None,
                "Seat works": "prospector",
                "Inactive seat": None,
                "Executive works": "cfo",
                "Unknown": None,
                "Missing": None,
            },
        )

    def test_similarity(self) -> None:
        self.assertEqual(board_actions.similarity("Pick the beta launch date", "pick the beta launch date!"), 1.0)
        self.assertGreaterEqual(
            board_actions.similarity("Pick the beta launch date", "Pick the beta launch date now"), 0.8
        )
        self.assertLess(board_actions.similarity("Pick the beta launch date", "Call ten providers"), 0.3)

    def test_normalize_agenda_inserts_topic_first(self) -> None:
        items = board_meeting.normalize_agenda(
            [{"title": "Pricing", "question": "What take rate?"}], topic="Provider onboarding"
        )
        self.assertEqual(items[0]["title"], "Provider onboarding")
        self.assertEqual(items[1]["title"], "Pricing")

    def test_usage_normalization(self) -> None:
        usage = openrouter_client.normalize_usage({"prompt_tokens": 10, "completion_tokens": 5, "cost": 0.001})
        self.assertEqual(usage["totalTokens"], 15)
        total = openrouter_client.add_usage(usage, usage)
        self.assertEqual(total["promptTokens"], 20)
        self.assertAlmostEqual(total["cost"], 0.002)

    def test_parse_json_object_text_tolerates_prose(self) -> None:
        parsed = openrouter_client.parse_json_object_text('Sure! ```json\n{"a": 1}\n``` done')
        self.assertEqual(parsed, {"a": 1})
        with self.assertRaises(openrouter_client.OpenRouterError):
            openrouter_client.parse_json_object_text("no json here")
        with self.assertRaises(openrouter_client.OpenRouterError):
            openrouter_client.parse_json_object_text('[{"agendaIndex": 1, "position": "Ship it."}]')

    def test_position_parser_accepts_an_array_and_a_positions_key(self) -> None:
        import board_meeting_positions

        array = board_meeting_positions.settle(
            '[{"agendaIndex": 1, "position": "Ship it.", "proposedActions": [{"title": "Publish the page"}]}]',
            agenda_len=1,
        )
        self.assertEqual(array["items"][0]["position"], "Ship it.")
        self.assertEqual(array["items"][0]["proposedActions"][0]["title"], "Publish the page")
        named = board_meeting_positions.settle(
            '{"positions": [{"agendaIndex": 1, "position": "Wait."}]}',
            agenda_len=1,
        )
        self.assertEqual(named["items"][0]["position"], "Wait.")
        empty = board_meeting_positions.settle('{"items": []}', agenda_len=2)
        self.assertEqual([item["position"] for item in empty["items"]], ["No position.", "No position."])
        strings = {"n": 0}

        def again_strings(error: str) -> str:
            strings["n"] += 1
            self.assertIn("position", error)
            return '{"items": [{"agendaIndex": 1, "position": "Recovered from strings."}]}'

        recovered_strings = board_meeting_positions.settle('["ship it", "wait"]', agenda_len=1, again=again_strings)
        self.assertEqual(strings["n"], 1)
        self.assertEqual(recovered_strings["items"][0]["position"], "Recovered from strings.")

        def again(error: str) -> str:
            self.assertNotIn("garbage-token-xyz", error)
            return '{"items": [{"agendaIndex": 1, "position": "Recovered."}]}'

        recovered = board_meeting_positions.settle("NOT JSON {{{ garbage-token-xyz", agenda_len=1, again=again)
        self.assertEqual(recovered["items"][0]["position"], "Recovered.")
        none = board_meeting_positions.settle("still no", agenda_len=2, again=lambda _error: "nope")
        self.assertEqual([item["position"] for item in none["items"]], ["No position.", "No position."])
        self.assertNotIn("still no", json.dumps(none))
        follow = board_meeting_positions.followup(
            [{"role": "user", "content": "For EACH agenda item"}],
            '["ship it"]',
            "The reply had no position text",
        )
        self.assertEqual(follow[-2], {"role": "assistant", "content": '["ship it"]'})
        self.assertIn("previous reply", follow[-1]["content"])

    def test_parse_json_object_text_drops_think_blocks(self) -> None:
        parsed = openrouter_client.parse_json_object_text(
            '<think>\nLet me plan this.\n</think>\n```json\n{"a": 1}\n```'
        )
        self.assertEqual(parsed, {"a": 1})
        self.assertEqual(openrouter_client.strip_reasoning_blocks('<think>never closed {"a": 1}'), "")
        with self.assertRaises(openrouter_client.OpenRouterError):
            openrouter_client.parse_json_object_text('<think>still thinking about {"a": 1}')

    def test_parse_json_object_text_repairs_raw_newlines_in_strings(self) -> None:
        parsed = openrouter_client.parse_json_object_text('{\n  "body": "line one\nline two",\n  "ok": true\n}')
        self.assertEqual(parsed["body"], "line one\nline two")
        self.assertTrue(parsed["ok"])

    def test_extract_message_text_reads_output_text_and_reasoning(self) -> None:
        self.assertEqual(
            openrouter_client.extract_message_text(
                {
                    "choices": [
                        {
                            "message": {
                                "content": [{"type": "output_text", "text": '{"a":1}'}],
                            }
                        }
                    ]
                }
            ),
            '{"a":1}',
        )
        self.assertEqual(
            openrouter_client.extract_message_text(
                {
                    "choices": [
                        {
                            "message": {
                                "content": "",
                                "reasoning": '{"a":1}',
                            }
                        }
                    ]
                }
            ),
            '{"a":1}',
        )


class TestBoardModelFallbacks(unittest.TestCase):
    def test_fallback_models_skip_primary_and_include_stack_defaults(self) -> None:
        with patch.dict(
            "os.environ",
            {"BOARD_CHAT_MODEL": "", "BOARD_MEETING_MODEL": "", "BOARD_DEEP_DIVE_MODEL": ""},
            clear=False,
        ):
            self.assertEqual(
                board_budget.fallback_models_for("deepseek/deepseek-chat"),
                ["openai/gpt-4.1-mini", "anthropic/claude-sonnet-4"],
            )
            self.assertEqual(
                board_budget.fallback_models_for("openai/gpt-4.1-mini"),
                ["anthropic/claude-sonnet-4"],
            )
            self.assertEqual(
                board_budget.fallback_models_for(
                    "deepseek/deepseek-chat",
                    {"models": {"chat": "google/gemini-2.5-flash", "standup": "deepseek/deepseek-chat"}},
                ),
                ["google/gemini-2.5-flash", "anthropic/claude-sonnet-4", "openai/gpt-4.1-mini"],
            )


class TestAssets(BoardTestCase):
    def _put_asset(self, key: str, uploaded_at: str, **extra: Any) -> None:
        from assets import asset_index_attributes

        item = {
            "pk": f"ASSET#{key}",
            "sk": "META",
            "fileName": key.rsplit("/", 1)[-1],
            "uploadedAt": uploaded_at,
            "size": 8,
            **asset_index_attributes(key, uploaded_at),
        }
        item.update(extra)
        self.table.put_item(Item=item)

    def test_assets_list_pages_newest_first(self) -> None:
        self.table.put_item(Item={"pk": "RECORD#1", "sk": "A"})
        for i in range(51):
            self._put_asset(
                f"uploads/admin-sub/file-{i:02d}.pdf",
                f"2024-01-01T00:00:00.{i:03d}Z",
            )
        status, body = self.call("/v1/admin/assets")
        self.assertEqual(status, 200)
        self.assertEqual(len(body["items"]), 50)
        self.assertEqual(body["items"][0]["fileName"], "file-50.pdf")
        self.assertEqual(body["items"][-1]["fileName"], "file-01.pdf")
        self.assertTrue(body["nextCursor"])
        status, page2 = self.call("/v1/admin/assets", query=f"cursor={body['nextCursor']}")
        self.assertEqual(status, 200)
        self.assertEqual([row["fileName"] for row in page2["items"]], ["file-00.pdf"])
        self.assertIsNone(page2["nextCursor"])
        self.assertEqual(self.table.scan_calls, [])

    def test_assets_list_fills_house_from_inbound_key(self) -> None:
        key = "inbound/siuTinDei/" + ("b" * 32) + "/00_stmt.pdf"
        self._put_asset(key, "2026-04-01T00:00:00.000Z", house="")
        # house="" is stored; presentation treats a blank house as missing.
        status, body = self.call("/v1/admin/assets")
        self.assertEqual(status, 200)
        self.assertEqual(body["items"][0]["house"], "siuTinDei")
        self.assertEqual(body["items"][0]["fileName"], "00_stmt.pdf")

    def test_asset_meta_by_key_reads_unindexed_row(self) -> None:
        key = "uploads/admin-sub/old.pdf"
        self.table.put_item(Item={"pk": f"ASSET#{key}", "sk": "META", "fileName": "old.pdf", "size": 3})
        status, body = self.call("/v1/admin/assets", query=f"key={key}")
        self.assertEqual(status, 200)
        self.assertEqual(body["item"]["fileName"], "old.pdf")
        self.assertNotIn("gsi1pk", body["item"])
        missing, missing_body = self.call("/v1/admin/assets", query="key=uploads/admin-sub/missing.pdf")
        self.assertEqual(missing, 404)
        self.assertEqual(missing_body["message"], "Asset not found")
        bad, bad_body = self.call("/v1/admin/assets", query="key=../secret")
        self.assertEqual(bad, 400)
        self.assertEqual(bad_body["message"], "key is required")

    def test_asset_confirm_stamps_index(self) -> None:
        import runtime

        key = "uploads/admin-sub/stmt.pdf"
        head = {
            "ContentLength": 12,
            "ETag": '"abc"',
            "LastModified": datetime(2026, 3, 1, tzinfo=timezone.utc),
        }
        with patch.object(runtime._s3, "head_object", return_value=head):
            status, body = self.call(
                "/v1/admin/assets/confirm",
                "POST",
                {"key": key, "house": "hillmarton", "sha256": "aa", "size": 12},
            )
        self.assertEqual(status, 201)
        stored = self.table.items[(f"ASSET#{key}", "META")]
        self.assertEqual(stored["gsi1pk"], "ASSET")
        self.assertEqual(stored["gsi1sk"], f"2026-03-01T00:00:00.000Z#{key}")
        self.assertNotIn("gsi1pk", body["item"])
        self.assertEqual(body["item"]["house"], "hillmarton")
        listed, page = self.call("/v1/admin/assets")
        self.assertEqual(listed, 200)
        self.assertEqual(page["items"][0]["pk"], f"ASSET#{key}")

    def test_backfill_asset_index_stamps_missing_rows(self) -> None:
        from asset_backfill import backfill_asset_index

        inbound = "inbound/hillmarton/" + ("c" * 32) + "/00_stmt.pdf"
        upload = "uploads/admin-sub/boiler.pdf"
        self.table.put_item(Item={"pk": f"ASSET#{inbound}", "sk": "META", "size": 4})
        self.table.put_item(
            Item={
                "pk": f"ASSET#{upload}",
                "sk": "META",
                "uploadedAt": "2020-05-01T00:00:00.000Z",
                "fileName": "boiler.pdf",
            }
        )
        self.table.put_item(Item={"pk": "ASSET#uploads/admin-sub/skip.pdf", "sk": "OTHER"})
        self.table.put_item(Item={"pk": "RECORD#1", "sk": "A"})
        dry = backfill_asset_index(self.table, dry_run=True, house_by_key={upload: "morrison"})
        self.assertEqual(dry["pending"], 2)
        self.assertEqual(dry["updated"], 0)
        self.assertTrue(dry["dryRun"])
        self.assertNotIn("gsi1pk", self.table.items[(f"ASSET#{inbound}", "META")])
        applied = backfill_asset_index(self.table, dry_run=False, house_by_key={upload: "morrison"})
        self.assertEqual(applied["updated"], 2)
        self.assertEqual(applied["pending"], 0)
        inbound_row = self.table.items[(f"ASSET#{inbound}", "META")]
        self.assertEqual(inbound_row["gsi1pk"], "ASSET")
        self.assertEqual(inbound_row["house"], "hillmarton")
        self.assertEqual(inbound_row["fileName"], "00_stmt.pdf")
        self.assertNotIn("uploadedAt", inbound_row)
        self.assertTrue(str(inbound_row["gsi1sk"]).startswith("1970-01-01T00:00:00.000Z#"))
        upload_row = self.table.items[(f"ASSET#{upload}", "META")]
        self.assertEqual(upload_row["house"], "morrison")
        self.assertEqual(upload_row["uploadedAt"], "2020-05-01T00:00:00.000Z")
        self.assertTrue(str(upload_row["gsi1sk"]).startswith("2020-05-01T00:00:00.000Z#"))
        self.assertNotIn("gsi1pk", self.table.items[("ASSET#uploads/admin-sub/skip.pdf", "OTHER")])
        again = backfill_asset_index(self.table, dry_run=False, house_by_key={})
        self.assertEqual(again["updated"], 0)
        self.assertEqual(again["pending"], 0)
        status, body = self.call("/v1/admin/assets")
        self.assertEqual(status, 200)
        names = {row["fileName"] for row in body["items"]}
        self.assertEqual(names, {"00_stmt.pdf", "boiler.pdf"})

    def test_backfill_reads_s3_last_modified_and_skips_a_deleted_row(self) -> None:
        from asset_backfill import backfill_asset_index

        present = "uploads/admin-sub/kept.pdf"
        missing = "uploads/admin-sub/gone-object.pdf"
        deleted = "uploads/admin-sub/deleted-row.pdf"
        when = datetime(2019, 6, 1, tzinfo=timezone.utc)

        class _Heads:
            def head_object(self, **kwargs: Any) -> dict[str, Any]:
                if kwargs["Key"] == missing:
                    err = ClientError({"Error": {"Code": "404"}}, "HeadObject")
                    err.response = {"Error": {"Code": "404"}}  # type: ignore[attr-defined]
                    raise err
                return {"LastModified": when}

        class _DropBeforeUpdate(FakeTable):
            def update_item(
                self,
                Key: dict[str, Any],
                UpdateExpression: str,
                ExpressionAttributeValues: dict[str, Any],
                ConditionExpression: str | None = None,
                ExpressionAttributeNames: dict[str, str] | None = None,
            ) -> dict:
                if str(Key.get("pk") or "").endswith("deleted-row.pdf"):
                    self.items.pop((Key["pk"], Key["sk"]), None)
                return super().update_item(
                    Key,
                    UpdateExpression,
                    ExpressionAttributeValues,
                    ConditionExpression,
                    ExpressionAttributeNames,
                )

        table = _DropBeforeUpdate()
        table.put_item(Item={"pk": f"ASSET#{present}", "sk": "META", "size": 1})
        table.put_item(Item={"pk": f"ASSET#{missing}", "sk": "META", "size": 1})
        table.put_item(Item={"pk": f"ASSET#{deleted}", "sk": "META", "size": 1})
        result = backfill_asset_index(table, dry_run=False, house_by_key={}, s3_client=_Heads(), bucket="assets-test")
        self.assertEqual(result["updated"], 2)
        self.assertEqual(result["skipped"], 1)
        kept = table.items[(f"ASSET#{present}", "META")]
        self.assertEqual(kept["uploadedAt"], "2019-06-01T00:00:00.000Z")
        self.assertTrue(str(kept["gsi1sk"]).startswith("2019-06-01T00:00:00.000Z#"))
        gone = table.items[(f"ASSET#{missing}", "META")]
        self.assertNotIn("uploadedAt", gone)
        self.assertTrue(str(gone["gsi1sk"]).startswith("1970-01-01T00:00:00.000Z#"))
        self.assertNotIn((f"ASSET#{deleted}", "META"), table.items)

    def test_assets_list_filters_past_the_first_page(self) -> None:
        for i in range(60):
            self._put_asset(
                f"uploads/admin-sub/file-{i:02d}.pdf",
                f"2024-01-01T00:00:{i:02d}.000Z",
                house="morrison",
            )
        self._put_asset("uploads/admin-sub/needle.pdf", "2020-01-01T00:00:00.000Z", house="hillmarton")
        status, body = self.call("/v1/admin/assets", query="q=needle")
        self.assertEqual(status, 200)
        self.assertEqual([row["fileName"] for row in body["items"]], ["needle.pdf"])
        status, labelled = self.call("/v1/admin/assets", query="q=32%20Hill")
        self.assertEqual(status, 200)
        self.assertEqual([row["fileName"] for row in labelled["items"]], ["needle.pdf"])

    def test_assets_list_rejects_a_table_scan_cursor(self) -> None:
        from http_common import _encode_cursor

        stale = _encode_cursor({"pk": "ASSET#uploads/admin-sub/old.pdf", "sk": "META"})
        status, body = self.call("/v1/admin/assets", query=f"cursor={stale}")
        self.assertEqual(status, 400)
        self.assertEqual(body["message"], "cursor expired")

    def test_records_omits_asset_index_attributes(self) -> None:
        self._put_asset("uploads/admin-sub/visible.pdf", "2024-02-02T00:00:00.000Z", house="hillmarton")
        status, body = self.call("/v1/admin/records")
        self.assertEqual(status, 200)
        asset = next(row for row in body["items"] if row["pk"].endswith("visible.pdf"))
        self.assertNotIn("gsi1pk", asset)
        self.assertNotIn("gsi1sk", asset)
        self.assertEqual(asset["fileName"], "visible.pdf")

    def test_parse_index_keeps_the_stored_upload_time(self) -> None:
        from finance_store import _persist_asset_meta_after_parse

        key = "uploads/admin-sub/old.pdf"

        class _Table:
            def __init__(self, item: dict[str, Any] | None) -> None:
                self.item = item
                self.values: dict[str, Any] | None = None

            def get_item(self, Key: dict[str, Any]) -> dict[str, Any]:
                del Key
                return {"Item": dict(self.item)} if self.item else {}

            def update_item(self, **kwargs: Any) -> dict[str, Any]:
                self.values = kwargs["ExpressionAttributeValues"]
                return {}

        head = {
            "LastModified": datetime(2026, 1, 1, tzinfo=timezone.utc),
            "ContentLength": 4,
            "ETag": '"e"',
        }
        stored = _Table({"uploadedAt": "2018-04-01T00:00:00.000Z", "fileName": "old.pdf"})
        _persist_asset_meta_after_parse(
            table=stored, s3_key=key, house="hillmarton", head=head, file_name="old.pdf", request_id="r"
        )
        assert stored.values is not None
        self.assertTrue(stored.values[":gsk"].startswith("2018-04-01T00:00:00.000Z#"))
        fresh = _Table(None)
        _persist_asset_meta_after_parse(
            table=fresh, s3_key=key, house="hillmarton", head=head, file_name="old.pdf", request_id="r"
        )
        assert fresh.values is not None
        self.assertTrue(fresh.values[":gsk"].startswith("2026-01-01T00:00:00.000Z#"))


if __name__ == "__main__":
    unittest.main()
