"""Unit tests for OpenRouter client attribution and per-service keys."""

from __future__ import annotations

import io
import json
import sys
import types
import unittest
from email.message import Message
from typing import Any
from unittest.mock import MagicMock, patch
from urllib import error as urlerror


def _install_stubs() -> None:
    if "boto3" not in sys.modules:
        sys.modules["boto3"] = MagicMock()
    if "botocore" not in sys.modules:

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

import openrouter_client  # noqa: E402
import openrouter_fallback  # noqa: E402


class _FakeResp:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False


def _header(headers: dict[str, str], name: str) -> str | None:
    want = name.lower()
    for key, value in headers.items():
        if key.lower() == want:
            return value
    return None


class TestOpenRouterAttribution(unittest.TestCase):
    def setUp(self) -> None:
        openrouter_client.reset_api_key_cache_for_tests()

    def test_http_header_value_replaces_em_dash(self) -> None:
        self.assertEqual(
            openrouter_client._http_header_value("LX Admin — Statement parser"),
            "LX Admin - Statement parser",
        )
        encoded = openrouter_client._http_header_value("LX Admin — Statement parser").encode("latin-1")
        self.assertEqual(encoded, b"LX Admin - Statement parser")

    def test_board_headers_and_user(self) -> None:
        captured: dict[str, Any] = {}

        def fake_urlopen(req, timeout=None):  # noqa: ARG001
            captured["headers"] = dict(req.headers)
            captured["body"] = json.loads(req.data.decode("utf-8"))
            return _FakeResp(
                json.dumps(
                    {
                        "model": "m",
                        "choices": [{"message": {"role": "assistant", "content": "ok"}}],
                        "usage": {"prompt_tokens": 1, "completion_tokens": 1, "cost": 0.002},
                    }
                ).encode("utf-8")
            )

        with (
            patch("openrouter_client.urlrequest.urlopen", fake_urlopen),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-env"}, clear=False),
        ):
            completion = openrouter_client.chat_completion(
                messages=[{"role": "user", "content": "hi"}],
                model="m",
                secrets_client=None,
                timeout=5,
                service=openrouter_client.SERVICE_EXECUTIVE_BOARD,
                owner="siuTinDei",
            )

        headers = captured["headers"]
        self.assertEqual(_header(headers, "X-OpenRouter-Title"), "LX Admin - Executive Board")
        self.assertEqual(
            _header(headers, "HTTP-Referer"),
            "https://admin.lx-software.com/siutindei/board",
        )
        self.assertEqual(_header(headers, "X-OpenRouter-App-Visibility"), "hidden")
        body = captured["body"]
        self.assertEqual(body["user"], "executive-board:siuTinDei")
        self.assertEqual(body["usage"], {"include": True})
        self.assertNotIn("reasoning", body)
        self.assertAlmostEqual(completion.cost_usd, 0.002)

    def test_reasoning_knob_is_sent_only_when_asked(self) -> None:
        captured: dict[str, Any] = {}

        def fake_urlopen(req, timeout=None):  # noqa: ARG001
            captured["body"] = json.loads(req.data.decode("utf-8"))
            return _FakeResp(
                json.dumps(
                    {
                        "model": "m",
                        "choices": [{"message": {"role": "assistant", "content": "{}"}, "finish_reason": "stop"}],
                    }
                ).encode("utf-8")
            )

        with (
            patch("openrouter_client.urlrequest.urlopen", fake_urlopen),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-env"}, clear=False),
        ):
            completion = openrouter_client.chat_completion(
                messages=[{"role": "user", "content": "hi"}],
                model="m",
                secrets_client=None,
                timeout=5,
                json_mode=True,
                reasoning={"enabled": False, "exclude": True},
            )
        body = captured["body"]
        self.assertEqual(body["reasoning"], {"enabled": False, "exclude": True})
        self.assertEqual(body["response_format"], {"type": "json_object"})
        self.assertEqual(completion.finish_reason, "stop")

    def test_json_secret_picks_per_service_key(self) -> None:
        secrets = MagicMock()
        secrets.get_secret_value.return_value = {
            "SecretString": json.dumps(
                {
                    "openrouter_api_key": "sk-shared",
                    "statement-parser": "sk-parser",
                    "executive-board": "sk-board",
                }
            )
        }
        with patch.dict(
            "os.environ",
            {
                "OPENROUTER_API_KEY_SECRET_ARN": "arn:aws:secretsmanager:eu-west-1:1:secret:x",  # nosec B105
                "OPENROUTER_API_KEY": "",
            },
            clear=False,
        ):
            parser_key = openrouter_client.resolve_api_key(secrets, service=openrouter_client.SERVICE_STATEMENT_PARSER)
            board_key = openrouter_client.resolve_api_key(secrets, service=openrouter_client.SERVICE_EXECUTIVE_BOARD)
        self.assertEqual(parser_key, "sk-parser")
        self.assertEqual(board_key, "sk-board")

    def test_json_secret_requires_named_key_for_catalog_app(self) -> None:
        secrets = MagicMock()
        secrets.get_secret_value.return_value = {"SecretString": json.dumps({"openrouter_api_key": "sk-shared"})}
        with patch.dict(
            "os.environ",
            {
                "OPENROUTER_API_KEY_SECRET_ARN": "arn:aws:secretsmanager:eu-west-1:1:secret:x",  # nosec B105
                "OPENROUTER_API_KEY": "",
            },
            clear=False,
        ):
            with self.assertRaises(openrouter_client.OpenRouterError) as ctx:
                openrouter_client.resolve_api_key(secrets, service=openrouter_client.SERVICE_EXECUTIVE_BOARD)
        self.assertIn("executive-board", str(ctx.exception))

    def test_plain_string_secret_rejected_for_catalog_app(self) -> None:
        secrets = MagicMock()
        secrets.get_secret_value.return_value = {"SecretString": "sk-plain"}
        with patch.dict(
            "os.environ",
            {
                "OPENROUTER_API_KEY_SECRET_ARN": "arn:aws:secretsmanager:eu-west-1:1:secret:x",  # nosec B105
                "OPENROUTER_API_KEY": "",
            },
            clear=False,
        ):
            with self.assertRaises(openrouter_client.OpenRouterError) as ctx:
                openrouter_client.resolve_api_key(secrets, service=openrouter_client.SERVICE_STATEMENT_PARSER)
        self.assertIn("statement-parser", str(ctx.exception))

    def test_unknown_service_falls_back_to_shared_key(self) -> None:
        secrets = MagicMock()
        secrets.get_secret_value.return_value = {"SecretString": json.dumps({"openrouter_api_key": "sk-shared"})}
        with patch.dict(
            "os.environ",
            {
                "OPENROUTER_API_KEY_SECRET_ARN": "arn:aws:secretsmanager:eu-west-1:1:secret:x",  # nosec B105
                "OPENROUTER_API_KEY": "",
            },
            clear=False,
        ):
            key = openrouter_client.resolve_api_key(secrets, service="ad-hoc-script")
        self.assertEqual(key, "sk-shared")

    def test_catalog_apps_include_sibling_products(self) -> None:
        sprouts = openrouter_client.resolve_app("evolvesprouts")
        self.assertEqual(sprouts.title, "Evolve Sprouts")
        self.assertEqual(sprouts.referer, "https://evolvesprouts.com")
        product = openrouter_client.resolve_app("siutindei")
        resume = openrouter_client.resolve_app("resume")
        findingalpha = openrouter_client.resolve_app("findingalpha")
        self.assertEqual(resume.title, "LX Admin - Resume")
        self.assertEqual(resume.referer, "https://admin.lx-software.com/lx-software?tab=resume")
        self.assertEqual(product.title, "Siu Tin Dei")
        self.assertEqual(product.referer, "https://siutindei.com")
        self.assertEqual(findingalpha.title, "findingalpha")
        self.assertEqual(findingalpha.referer, "https://findingalpha.app")

    def test_resume_requires_its_own_named_key(self) -> None:
        secrets = MagicMock()
        secrets.get_secret_value.return_value = {
            "SecretString": json.dumps({"linkedin": "sk-linkedin", "openrouter_api_key": "sk-shared"})
        }
        with patch.dict(
            "os.environ",
            {
                "OPENROUTER_API_KEY_SECRET_ARN": "arn:aws:secretsmanager:eu-west-1:1:secret:x",  # nosec B105
                "OPENROUTER_API_KEY": "",
            },
            clear=False,
        ):
            openrouter_client._api_key_cache.clear()
            with self.assertRaises(openrouter_client.OpenRouterError) as ctx:
                openrouter_client.resolve_api_key(secrets, service="resume")
            self.assertIn("resume", str(ctx.exception))
            openrouter_client._api_key_cache.clear()
            secrets.get_secret_value.return_value = {
                "SecretString": json.dumps({"resume": "sk-resume", "linkedin": "sk-linkedin"})
            }
            self.assertEqual(
                openrouter_client.resolve_api_key(secrets, service="resume"),
                "sk-resume",
            )
            openrouter_client._api_key_cache.clear()

    def test_post_json_aborts_on_wall_clock_when_the_socket_stays_busy(self) -> None:
        class _Slow:
            def __init__(self) -> None:
                self.closed = False

            def read(self) -> bytes:
                while not self.closed:
                    openrouter_client.time.sleep(0.05)
                return b""

            def close(self) -> None:
                self.closed = True

        def fake_urlopen(req, timeout=None):  # noqa: ARG001
            return _Slow()

        started = openrouter_client._clock()
        with patch("openrouter_client.urlrequest.urlopen", fake_urlopen):
            with self.assertRaises(openrouter_client.OpenRouterError) as ctx:
                openrouter_client.post_json(
                    url="https://openrouter.ai/api/v1/chat/completions",
                    api_key="sk-test",
                    payload={"model": "m"},
                    timeout=30,
                    wall_clock_seconds=1,
                )
        self.assertIn("wall-clock", str(ctx.exception))
        self.assertLess(openrouter_client._clock() - started, 4)

    def test_post_json_without_wall_clock_lets_a_busy_socket_finish(self) -> None:
        """Meetings and chat keep socket-inactivity semantics: a provider that
        keeps sending may run past ``timeout`` and still return its body."""

        class _SlowButAlive:
            def read(self) -> bytes:
                openrouter_client.time.sleep(0.4)
                return json.dumps({"ok": True}).encode("utf-8")

            def close(self) -> None:
                pass

        seen: dict[str, Any] = {}

        def fake_urlopen(req, timeout=None):  # noqa: ARG001
            seen["timeout"] = timeout
            return _SlowButAlive()

        started = openrouter_client._clock()
        with (
            patch("openrouter_client.urlrequest.urlopen", fake_urlopen),
            patch("openrouter_client.threading.Thread", side_effect=AssertionError("no reader thread")),
        ):
            text = openrouter_client.post_json(
                url="https://openrouter.ai/api/v1/chat/completions",
                api_key="sk-test",
                payload={"model": "m"},
                timeout=1,
            )
        self.assertEqual(json.loads(text), {"ok": True})
        self.assertEqual(seen["timeout"], 1)
        self.assertGreaterEqual(openrouter_client._clock() - started, 0.4)

    def test_chat_completion_shares_the_wall_clock_across_the_model_walk(self) -> None:
        seen: list[float | None] = []

        def fake_post_json(**kwargs: Any) -> str:
            seen.append(kwargs.get("wall_clock_seconds"))
            if len(seen) == 1:
                raise openrouter_client.OpenRouterError("rate limited", status=429)
            return json.dumps(
                {
                    "model": "b",
                    "choices": [{"message": {"role": "assistant", "content": "ok"}}],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                }
            )

        secrets = MagicMock()
        with (
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-test"}, clear=False),
            patch("openrouter_client.post_json", side_effect=fake_post_json),
        ):
            completion = openrouter_client.chat_completion(
                messages=[{"role": "user", "content": "hi"}],
                model="a",
                secrets_client=secrets,
                timeout=90,
                fallback_models=["b"],
                wall_clock_seconds=120,
            )
            plain = openrouter_client.chat_completion(
                messages=[{"role": "user", "content": "hi"}],
                model="a",
                secrets_client=secrets,
                timeout=90,
            )
        self.assertEqual(completion.text, "ok")
        self.assertEqual(plain.text, "ok")
        self.assertEqual(len(seen), 3)
        self.assertIsNotNone(seen[0])
        self.assertIsNotNone(seen[1])
        # The first slice fits the 90s loop deadline and keeps a reserve.
        # The fallback is last, so an instant failure still leaves it the
        # full wall clock.
        self.assertLessEqual(_nn(seen[0]), 90)
        self.assertLessEqual(_nn(seen[1]), 120)
        self.assertIsNone(seen[2])

    def test_post_json_success_does_not_read_monotonic(self) -> None:
        """Tool-loop tests patch time.monotonic as a fake clock; do not steal ticks."""

        def fake_urlopen(req, timeout=None):  # noqa: ARG001
            return _FakeResp(json.dumps({"ok": True}).encode("utf-8"))

        with (
            patch("openrouter_client.urlrequest.urlopen", fake_urlopen),
            patch(
                "openrouter_client.time.monotonic",
                side_effect=AssertionError("post_json must not read time.monotonic"),
            ),
        ):
            text = openrouter_client.post_json(
                url="https://openrouter.ai/api/v1/chat/completions",
                api_key="sk-test",
                payload={"model": "m"},
                timeout=5,
            )
        self.assertEqual(json.loads(text), {"ok": True})

    def test_post_json_retries_incomplete_read(self) -> None:
        import http.client

        calls = {"n": 0}
        payload = json.dumps({"ok": True}).encode("utf-8")

        class Boom:
            def read(self) -> bytes:
                raise http.client.IncompleteRead(b"x")

            def __enter__(self):
                return self

            def __exit__(self, *_a):
                return False

        def fake_urlopen(req, timeout=None):  # noqa: ARG001
            calls["n"] += 1
            if calls["n"] == 1:
                return Boom()
            return _FakeResp(payload)

        with (
            patch("openrouter_client.urlrequest.urlopen", fake_urlopen),
            patch("openrouter_client.time.sleep", lambda *_a, **_k: None),
        ):
            text = openrouter_client.post_json(
                url="https://openrouter.ai/api/v1/chat/completions",
                api_key="sk-test",
                payload={"model": "m"},
                timeout=5,
            )
        self.assertEqual(calls["n"], 2)
        self.assertEqual(json.loads(text), {"ok": True})

    def test_post_json_does_not_retry_timeout(self) -> None:
        calls = {"n": 0}

        class Boom:
            def read(self) -> bytes:
                raise TimeoutError("timed out")

            def __enter__(self):
                return self

            def __exit__(self, *_a):
                return False

        def fake_urlopen(req, timeout=None):  # noqa: ARG001
            calls["n"] += 1
            return Boom()

        with (
            patch("openrouter_client.urlrequest.urlopen", fake_urlopen),
            patch("openrouter_client.time.sleep", lambda *_a, **_k: None),
        ):
            with self.assertRaises(openrouter_client.OpenRouterError) as ctx:
                openrouter_client.post_json(
                    url="https://openrouter.ai/api/v1/chat/completions",
                    api_key="sk-test",
                    payload={"model": "m"},
                    timeout=5,
                )
        self.assertEqual(calls["n"], 1)
        self.assertIn("timed out", str(ctx.exception))

    def test_wall_clock_timeout_walks_to_the_next_model(self) -> None:
        seen: list[float | None] = []
        clock = {"now": 1_000.0}

        def fake_post_json(**kwargs: Any) -> str:
            granted = kwargs.get("wall_clock_seconds")
            seen.append(granted)
            if len(seen) == 1:
                # The model uses the whole slice. A slice longer than the
                # 90s loop deadline expires that deadline before the fallback.
                clock["now"] += float(granted or 0)
                raise openrouter_client.OpenRouterError("OpenRouter request timed out: wall-clock budget exhausted")
            return json.dumps(
                {
                    "model": "b",
                    "choices": [{"message": {"role": "assistant", "content": "from-b"}}],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                }
            )

        with (
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-test"}, clear=False),
            patch("openrouter_client.post_json", side_effect=fake_post_json),
            patch("openrouter_client._clock", lambda: clock["now"]),
        ):
            completion = openrouter_client.chat_completion(
                messages=[{"role": "user", "content": "hi"}],
                model="a",
                secrets_client=MagicMock(),
                timeout=90,
                fallback_models=["b"],
                wall_clock_seconds=150,
            )
            lone = openrouter_client.chat_completion(
                messages=[{"role": "user", "content": "hi"}],
                model="a",
                secrets_client=MagicMock(),
                timeout=90,
                wall_clock_seconds=150,
            )
        self.assertEqual(completion.text, "from-b")
        self.assertEqual(completion.model, "b")
        self.assertLessEqual(_nn(seen[0]), 90)
        self.assertGreaterEqual(seen[1] or 0, openrouter_fallback.MIN_MODEL_ATTEMPT_SECONDS)
        self.assertEqual(lone.text, "from-b")
        self.assertEqual(seen[2], 150.0)


class TestOpenRouterFallbacksAndRetries(unittest.TestCase):
    def setUp(self) -> None:
        openrouter_client.reset_api_key_cache_for_tests()

    def test_normalize_fallback_models_excludes_primary_and_caps(self) -> None:
        self.assertEqual(
            openrouter_client.normalize_fallback_models(
                "deepseek/deepseek-chat",
                [
                    "deepseek/deepseek-chat",
                    " openai/gpt-4.1-mini ",
                    "openai/gpt-4.1-mini",
                    "anthropic/claude-sonnet-4",
                    "google/gemini-2.5-flash",
                    "meta-llama/unused",
                ],
            ),
            ["openai/gpt-4.1-mini", "anthropic/claude-sonnet-4", "google/gemini-2.5-flash"],
        )
        self.assertEqual(openrouter_client.normalize_fallback_models("m", None), [])
        self.assertEqual(openrouter_client.normalize_fallback_models("m", ["", "m"]), [])

    def test_chat_completion_sends_fallback_models(self) -> None:
        captured: dict[str, Any] = {}

        def fake_urlopen(req, timeout=None):  # noqa: ARG001
            captured["body"] = json.loads(req.data.decode("utf-8"))
            return _FakeResp(
                json.dumps(
                    {
                        "model": "openai/gpt-4.1-mini",
                        "choices": [{"message": {"role": "assistant", "content": "ok"}}],
                    }
                ).encode("utf-8")
            )

        with (
            patch("openrouter_client.urlrequest.urlopen", fake_urlopen),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-env"}, clear=False),
        ):
            completion = openrouter_client.chat_completion(
                messages=[{"role": "user", "content": "hi"}],
                model="deepseek/deepseek-chat",
                secrets_client=None,
                timeout=5,
                fallback_models=["deepseek/deepseek-chat", "openai/gpt-4.1-mini", "anthropic/claude-sonnet-4"],
            )
        body = captured["body"]
        self.assertEqual(body["model"], "deepseek/deepseek-chat")
        self.assertEqual(body["models"], ["openai/gpt-4.1-mini", "anthropic/claude-sonnet-4"])
        self.assertEqual(completion.model, "openai/gpt-4.1-mini")

    def test_post_json_retries_429_without_mutating_provider(self) -> None:
        error_body = json.dumps(
            {
                "error": {
                    "message": "Provider returned error",
                    "code": 429,
                    "metadata": {
                        "raw": "deepseek/deepseek-chat is temporarily rate-limited upstream.",
                        "provider_name": "StreamLake",
                        "limit_source": "upstream_provider_shared_pool",
                    },
                }
            }
        ).encode("utf-8")
        calls: dict[str, Any] = {"n": 0, "bodies": []}
        errors: list[urlerror.HTTPError] = []

        def fake_urlopen(req, timeout=None):  # noqa: ARG001
            calls["n"] = int(calls["n"]) + 1
            bodies: list = calls["bodies"]  # type: ignore[assignment]
            bodies.append(json.loads(req.data.decode("utf-8")))
            if calls["n"] == 1:
                retry_headers = Message()
                retry_headers["Retry-After"] = "1"
                err = urlerror.HTTPError(
                    req.full_url,
                    429,
                    "Too Many Requests",
                    retry_headers,
                    io.BytesIO(error_body),
                )
                errors.append(err)
                raise err
            return _FakeResp(json.dumps({"ok": True}).encode("utf-8"))

        slept: list[float] = []
        with (
            patch("openrouter_client.urlrequest.urlopen", fake_urlopen),
            patch("openrouter_client.time.sleep", lambda seconds: slept.append(seconds)),
        ):
            text = openrouter_client.post_json(
                url="https://openrouter.ai/api/v1/chat/completions",
                api_key="sk-test",
                payload={"model": "deepseek/deepseek-chat", "provider": {"data_collection": "deny"}},
                timeout=20,
            )
        self.assertEqual(calls["n"], 2)
        bodies = calls["bodies"]
        self.assertEqual(bodies[0]["provider"], {"data_collection": "deny"})
        self.assertEqual(bodies[1]["provider"], {"data_collection": "deny"})
        self.assertEqual(slept, [3.0])
        self.assertEqual(json.loads(text), {"ok": True})
        self.assertTrue(errors)
        self.assertTrue(all(err.fp.closed for err in errors))

    def test_post_json_skips_retry_when_backoff_exceeds_timeout(self) -> None:
        calls = {"n": 0}

        def fake_urlopen(req, timeout=None):  # noqa: ARG001
            calls["n"] += 1
            retry_headers = Message()
            retry_headers["Retry-After"] = "30"
            raise urlerror.HTTPError(
                req.full_url,
                429,
                "Too Many Requests",
                retry_headers,
                io.BytesIO(b'{"error":{"message":"rate limited","code":429}}'),
            )

        with (
            patch("openrouter_client.urlrequest.urlopen", fake_urlopen),
            patch("openrouter_client.time.sleep", lambda *_a, **_k: None),
        ):
            with self.assertRaises(openrouter_client.OpenRouterError) as ctx:
                openrouter_client.post_json(
                    url="https://openrouter.ai/api/v1/chat/completions",
                    api_key="sk-test",
                    payload={"model": "m"},
                    timeout=5,
                    max_retries=2,
                )
        self.assertEqual(calls["n"], 1)
        self.assertEqual(ctx.exception.status, 429)
        self.assertIn("rate limited", str(ctx.exception))

    def test_post_json_gives_up_after_429_retries(self) -> None:
        errors: list[urlerror.HTTPError] = []

        def fake_urlopen(req, timeout=None):  # noqa: ARG001
            err = urlerror.HTTPError(
                req.full_url,
                429,
                "Too Many Requests",
                Message(),
                io.BytesIO(b'{"error":{"message":"rate limited","code":429}}'),
            )
            errors.append(err)
            raise err

        with (
            patch("openrouter_client.urlrequest.urlopen", fake_urlopen),
            patch("openrouter_client.time.sleep", lambda *_a, **_k: None),
        ):
            with self.assertRaises(openrouter_client.OpenRouterError) as ctx:
                openrouter_client.post_json(
                    url="https://openrouter.ai/api/v1/chat/completions",
                    api_key="sk-test",
                    payload={"model": "m"},
                    timeout=5,
                    max_retries=2,
                )
        self.assertEqual(ctx.exception.status, 429)
        self.assertIn("rate limited", str(ctx.exception))
        self.assertTrue(errors)
        self.assertTrue(all(err.fp.closed for err in errors))

    def test_chat_completion_walks_fallback_model_after_429(self) -> None:
        calls: list[dict[str, Any]] = []

        def fake_urlopen(req, timeout=None):  # noqa: ARG001
            body = json.loads(req.data.decode("utf-8"))
            calls.append(body)
            if body.get("model") == "deepseek/deepseek-chat":
                raise urlerror.HTTPError(
                    req.full_url,
                    429,
                    "Too Many Requests",
                    Message(),
                    io.BytesIO(b'{"error":{"message":"rate limited","code":429}}'),
                )
            return _FakeResp(
                json.dumps(
                    {
                        "model": body.get("model"),
                        "choices": [{"message": {"role": "assistant", "content": "ok"}}],
                    }
                ).encode("utf-8")
            )

        with (
            patch("openrouter_client.urlrequest.urlopen", fake_urlopen),
            patch("openrouter_client.time.sleep", lambda *_a, **_k: None),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-env"}, clear=False),
        ):
            completion = openrouter_client.chat_completion(
                messages=[{"role": "user", "content": "hi"}],
                model="deepseek/deepseek-chat",
                secrets_client=None,
                timeout=8,
                max_retries=0,
                fallback_models=["openai/gpt-4.1-mini"],
            )
        self.assertEqual(completion.model, "openai/gpt-4.1-mini")
        self.assertEqual(calls[0]["model"], "deepseek/deepseek-chat")
        self.assertEqual(calls[-1]["model"], "openai/gpt-4.1-mini")

    def test_chat_completion_does_not_walk_on_400(self) -> None:
        calls: list[str] = []

        def fake_post_json(**kwargs: Any) -> str:
            calls.append(str((kwargs.get("payload") or {}).get("model")))
            raise openrouter_client.OpenRouterError("bad request", status=400)

        with (
            patch.object(openrouter_client, "post_json", fake_post_json),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-env"}, clear=False),
        ):
            with self.assertRaises(openrouter_client.OpenRouterError) as ctx:
                openrouter_client.chat_completion(
                    messages=[{"role": "user", "content": "hi"}],
                    model="deepseek/deepseek-chat",
                    secrets_client=None,
                    timeout=8,
                    max_retries=0,
                    fallback_models=["openai/gpt-4.1-mini"],
                )
        self.assertEqual(ctx.exception.status, 400)
        self.assertEqual(calls, ["deepseek/deepseek-chat"])

    def test_chat_completion_does_not_walk_on_500(self) -> None:
        calls: list[str] = []

        def fake_post_json(**kwargs: Any) -> str:
            calls.append(str((kwargs.get("payload") or {}).get("model")))
            raise openrouter_client.OpenRouterError("upstream", status=500)

        with (
            patch.object(openrouter_client, "post_json", fake_post_json),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-env"}, clear=False),
        ):
            with self.assertRaises(openrouter_client.OpenRouterError) as ctx:
                openrouter_client.chat_completion(
                    messages=[{"role": "user", "content": "hi"}],
                    model="deepseek/deepseek-chat",
                    secrets_client=None,
                    timeout=8,
                    max_retries=0,
                    fallback_models=["openai/gpt-4.1-mini"],
                )
        self.assertEqual(ctx.exception.status, 500)
        self.assertEqual(calls, ["deepseek/deepseek-chat"])

    def test_chat_completion_walk_uses_one_retry_on_fallback(self) -> None:
        seen: list[tuple[str, int]] = []

        def fake_post_json(**kwargs: Any) -> str:
            model = str((kwargs.get("payload") or {}).get("model"))
            retries = int(kwargs.get("max_retries") or 0)
            seen.append((model, retries))
            if model == "deepseek/deepseek-chat":
                raise openrouter_client.OpenRouterError("rate limited", status=429)
            return json.dumps(
                {
                    "model": model,
                    "choices": [{"message": {"role": "assistant", "content": "ok"}}],
                }
            )

        with (
            patch.object(openrouter_client, "post_json", fake_post_json),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-env"}, clear=False),
        ):
            completion = openrouter_client.chat_completion(
                messages=[{"role": "user", "content": "hi"}],
                model="deepseek/deepseek-chat",
                secrets_client=None,
                timeout=8,
                max_retries=2,
                fallback_models=["openai/gpt-4.1-mini"],
            )
        self.assertEqual(completion.model, "openai/gpt-4.1-mini")
        self.assertEqual(seen[0], ("deepseek/deepseek-chat", 2))
        self.assertEqual(seen[1], ("openai/gpt-4.1-mini", 1))

    def test_chat_completion_walk_shares_deadline(self) -> None:
        timeouts: list[int] = []
        clocks = iter([0.0, 0.5, 7.5])

        def fake_post_json(**kwargs: Any) -> str:
            timeouts.append(int(kwargs.get("timeout") or 0))
            raise openrouter_client.OpenRouterError("rate limited", status=429)

        with (
            patch.object(openrouter_client, "post_json", fake_post_json),
            patch.object(openrouter_client, "_clock", side_effect=lambda: next(clocks)),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-env"}, clear=False),
        ):
            with self.assertRaises(openrouter_client.OpenRouterError) as ctx:
                openrouter_client.chat_completion(
                    messages=[{"role": "user", "content": "hi"}],
                    model="deepseek/deepseek-chat",
                    secrets_client=None,
                    timeout=8,
                    max_retries=0,
                    fallback_models=["openai/gpt-4.1-mini"],
                )
        self.assertEqual(ctx.exception.status, 429)
        self.assertEqual(timeouts, [8])

    def test_chat_completion_first_attempt_keeps_caller_timeout(self) -> None:
        timeouts: list[int] = []
        clocks = iter([0.0, 0.2])

        def fake_post_json(**kwargs: Any) -> str:
            timeouts.append(int(kwargs.get("timeout") or 0))
            return json.dumps(
                {
                    "model": "m",
                    "choices": [{"message": {"role": "assistant", "content": "ok"}}],
                }
            )

        with (
            patch.object(openrouter_client, "post_json", fake_post_json),
            patch.object(openrouter_client, "_clock", side_effect=lambda: next(clocks)),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-env"}, clear=False),
        ):
            openrouter_client.chat_completion(
                messages=[{"role": "user", "content": "hi"}],
                model="m",
                secrets_client=None,
                timeout=45,
                max_retries=0,
            )
        self.assertEqual(timeouts, [45])

    def test_provider_name_from_error(self) -> None:
        exc = openrouter_client.OpenRouterError(
            "forbidden",
            status=403,
            body='{"error":{"metadata":{"provider_name":"xAI"}}}',
        )
        self.assertEqual(openrouter_client.provider_name_from_error(exc), "xAI")

    def test_chat_completion_retries_403_with_provider_ignore(self) -> None:
        calls: list[dict[str, Any]] = []

        def fake_post_json(**kwargs: Any) -> str:
            payload = kwargs.get("payload") or {}
            calls.append(payload)
            if len(calls) == 1:
                raise openrouter_client.OpenRouterError(
                    "tos",
                    status=403,
                    body='{"error":{"metadata":{"provider_name":"xAI"}}}',
                )
            return json.dumps(
                {
                    "model": payload.get("model"),
                    "choices": [{"message": {"role": "assistant", "content": "ok"}}],
                }
            )

        with (
            patch.object(openrouter_client, "post_json", fake_post_json),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-env"}, clear=False),
        ):
            completion = openrouter_client.chat_completion(
                messages=[{"role": "user", "content": "hi"}],
                model="x-ai/grok-4",
                secrets_client=None,
                timeout=8,
                max_retries=0,
            )
        self.assertEqual(completion.text, "ok")
        self.assertEqual(calls[1]["provider"]["ignore"], ["xAI"])
        self.assertTrue(calls[1]["provider"]["allow_fallbacks"])

    def test_remaining_credits_reads_account_balance(self) -> None:
        def fake_urlopen(req, timeout=None):  # noqa: ARG001
            return _FakeResp(json.dumps({"data": {"total_credits": 20.0, "total_usage": 7.5}}).encode("utf-8"))

        with (
            patch("openrouter_client.urlrequest.urlopen", fake_urlopen),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-env"}, clear=False),
        ):
            self.assertEqual(openrouter_client.remaining_credits(None), 12.5)

    def test_remaining_credits_none_when_totals_missing(self) -> None:
        def fake_urlopen(req, timeout=None):  # noqa: ARG001
            return _FakeResp(json.dumps({"data": {"limit_remaining": None}}).encode("utf-8"))

        with (
            patch("openrouter_client.urlrequest.urlopen", fake_urlopen),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-env"}, clear=False),
        ):
            self.assertIsNone(openrouter_client.remaining_credits(None))

    def test_chat_completion_reports_provider_error_when_choices_are_missing(self) -> None:
        def fake_post_json(**_kwargs: Any) -> str:
            return json.dumps(
                {
                    "id": "gen-rate",
                    "error": {
                        "code": 429,
                        "message": "Rate limit exceeded",
                        "metadata": {
                            "error_type": "rate_limit_exceeded",
                            "provider_name": "StreamLake",
                        },
                    },
                }
            )

        with (
            patch.object(openrouter_client, "post_json", fake_post_json),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-env"}, clear=False),
        ):
            with self.assertRaises(openrouter_client.OpenRouterError) as ctx:
                openrouter_client.chat_completion(
                    messages=[{"role": "user", "content": "hi"}],
                    model="deepseek/deepseek-chat",
                    secrets_client=None,
                    timeout=8,
                    max_retries=0,
                )
        self.assertEqual(ctx.exception.status, 429)
        self.assertEqual(
            str(ctx.exception),
            "OpenRouter request failed with status 429: rate_limit_exceeded: Rate limit exceeded (gen-rate)",
        )
        self.assertEqual(openrouter_client.provider_name_from_error(ctx.exception), "StreamLake")

    def test_chat_completion_walks_after_choiceless_rate_limit(self) -> None:
        calls: list[str] = []

        def fake_post_json(**kwargs: Any) -> str:
            model = str((kwargs.get("payload") or {}).get("model") or "")
            calls.append(model)
            if len(calls) == 1:
                return json.dumps({"id": "gen-1", "error": {"code": 429, "message": "Rate limit exceeded"}})
            return json.dumps({"model": model, "choices": [{"message": {"role": "assistant", "content": "from-b"}}]})

        with (
            patch.object(openrouter_client, "post_json", fake_post_json),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-env"}, clear=False),
        ):
            completion = openrouter_client.chat_completion(
                messages=[{"role": "user", "content": "hi"}],
                model="a",
                secrets_client=None,
                timeout=8,
                max_retries=0,
                fallback_models=["b"],
            )
        self.assertEqual(calls, ["a", "b"])
        self.assertEqual(completion.text, "from-b")
        self.assertEqual(completion.model, "b")

    def test_chat_completion_null_choices_walks_as_upstream_failure(self) -> None:
        calls: list[str] = []

        def fake_post_json(**kwargs: Any) -> str:
            model = str((kwargs.get("payload") or {}).get("model") or "")
            calls.append(model)
            if len(calls) == 1:
                return json.dumps({"id": "gen-empty", "choices": None})
            return json.dumps({"model": model, "choices": [{"message": {"content": "recovered"}}]})

        with (
            patch.object(openrouter_client, "post_json", fake_post_json),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-env"}, clear=False),
        ):
            completion = openrouter_client.chat_completion(
                messages=[{"role": "user", "content": "hi"}],
                model="a",
                secrets_client=None,
                timeout=8,
                max_retries=0,
                fallback_models=["b"],
            )
        self.assertEqual(calls, ["a", "b"])
        self.assertEqual(completion.text, "recovered")

    def test_chat_completion_empty_choices_without_fallback_names_the_generation(self) -> None:
        def fake_post_json(**_kwargs: Any) -> str:
            return json.dumps({"id": "gen-empty", "choices": []})

        with (
            patch.object(openrouter_client, "post_json", fake_post_json),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-env"}, clear=False),
        ):
            with self.assertRaises(openrouter_client.OpenRouterError) as ctx:
                openrouter_client.chat_completion(
                    messages=[{"role": "user", "content": "hi"}],
                    model="a",
                    secrets_client=None,
                    timeout=8,
                    max_retries=0,
                )
        self.assertEqual(ctx.exception.status, 502)
        self.assertEqual(str(ctx.exception), "OpenRouter response choices are missing (gen-empty)")

    def test_chat_completion_does_not_walk_a_permanent_provider_error(self) -> None:
        calls: list[str] = []

        def fake_post_json(**kwargs: Any) -> str:
            calls.append(str((kwargs.get("payload") or {}).get("model") or ""))
            return json.dumps(
                {
                    "id": "gen-filter",
                    "error": {
                        "code": 400,
                        "message": "flagged by content filter",
                        "metadata": {"error_type": "content_filter"},
                    },
                }
            )

        with (
            patch.object(openrouter_client, "post_json", fake_post_json),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-env"}, clear=False),
        ):
            with self.assertRaises(openrouter_client.OpenRouterError) as ctx:
                openrouter_client.chat_completion(
                    messages=[{"role": "user", "content": "hi"}],
                    model="a",
                    secrets_client=None,
                    timeout=8,
                    max_retries=0,
                    fallback_models=["b"],
                )
        self.assertEqual(calls, ["a"])
        self.assertEqual(ctx.exception.status, 400)
        self.assertIn("content_filter", str(ctx.exception))
        self.assertIn("gen-filter", str(ctx.exception))

    def test_chat_completion_credit_error_in_200_body_keeps_status(self) -> None:
        calls: list[str] = []

        def fake_post_json(**kwargs: Any) -> str:
            calls.append(str((kwargs.get("payload") or {}).get("model") or ""))
            return json.dumps(
                {
                    "id": "gen-credits",
                    "error": {"code": 402, "message": "This request requires more credits"},
                }
            )

        with (
            patch.object(openrouter_client, "post_json", fake_post_json),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-env"}, clear=False),
        ):
            with self.assertRaises(openrouter_client.OpenRouterError) as ctx:
                openrouter_client.chat_completion(
                    messages=[{"role": "user", "content": "hi"}],
                    model="a",
                    secrets_client=None,
                    timeout=8,
                    max_retries=0,
                    fallback_models=["b"],
                )
        self.assertEqual(calls, ["a"])
        self.assertEqual(ctx.exception.status, 402)
        self.assertIn("more credits", str(ctx.exception))

    def test_chat_completion_retries_200_forbidden_with_provider_ignore(self) -> None:
        calls: list[dict[str, Any]] = []

        def fake_post_json(**kwargs: Any) -> str:
            payload = dict(kwargs.get("payload") or {})
            calls.append(payload)
            if len(calls) == 1:
                return json.dumps(
                    {
                        "id": "gen-tos",
                        "error": {
                            "code": 403,
                            "message": "The request is prohibited due to a violation of provider Terms Of Service.",
                            "metadata": {"provider_name": "xAI", "error_type": "content_policy"},
                        },
                    }
                )
            return json.dumps(
                {"model": payload.get("model"), "choices": [{"message": {"role": "assistant", "content": "ok"}}]}
            )

        with (
            patch.object(openrouter_client, "post_json", fake_post_json),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-env"}, clear=False),
        ):
            completion = openrouter_client.chat_completion(
                messages=[{"role": "user", "content": "hi"}],
                model="x-ai/grok-4",
                secrets_client=None,
                timeout=8,
                max_retries=0,
            )
        self.assertEqual(completion.text, "ok")
        self.assertEqual(calls[1]["provider"]["ignore"], ["xAI"])
        self.assertTrue(calls[1]["provider"]["allow_fallbacks"])

    def test_chat_completion_rejects_text_beside_a_provider_error(self) -> None:
        bodies = [
            {
                "id": "gen-partial",
                "error": {"code": 502, "message": "Provider disconnected"},
                "choices": [{"message": {"role": "assistant", "content": "partial answer"}, "finish_reason": "error"}],
            },
            {
                "id": "gen-reason",
                "error": {"code": 502, "message": "Provider disconnected"},
                "choices": [{"message": {"content": "", "reasoning": "the answer"}, "finish_reason": "error"}],
            },
            {
                "id": "gen-tool",
                "error": {"code": 502, "message": "late"},
                "choices": [
                    {
                        "finish_reason": "error",
                        "message": {
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "c1",
                                    "type": "function",
                                    "function": {"name": "task_finish", "arguments": "{}"},
                                }
                            ],
                        },
                    }
                ],
            },
        ]
        calls = {"n": 0}

        def fake_post_json(**_kwargs: Any) -> str:
            body = bodies[calls["n"]]
            calls["n"] += 1
            return json.dumps(body)

        with (
            patch.object(openrouter_client, "post_json", fake_post_json),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-env"}, clear=False),
        ):
            for body in bodies:
                with self.assertRaises(openrouter_client.OpenRouterError) as ctx:
                    openrouter_client.chat_completion(
                        messages=[{"role": "user", "content": "hi"}],
                        model="m",
                        secrets_client=None,
                        timeout=8,
                        max_retries=0,
                    )
                self.assertEqual(ctx.exception.status, 502)
                self.assertIn(str(body["id"]), str(ctx.exception))
                self.assertNotIn("partial answer", str(ctx.exception))
                self.assertNotIn("the answer", str(ctx.exception))

    def test_chat_completion_rejects_finish_reason_error_without_an_envelope(self) -> None:
        def fake_post_json(**_kwargs: Any) -> str:
            return json.dumps(
                {
                    "id": "gen-cut",
                    "choices": [
                        {"message": {"role": "assistant", "content": "truncated answer"}, "finish_reason": "error"}
                    ],
                }
            )

        with (
            patch.object(openrouter_client, "post_json", fake_post_json),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-env"}, clear=False),
        ):
            with self.assertRaises(openrouter_client.OpenRouterError) as ctx:
                openrouter_client.chat_completion(
                    messages=[{"role": "user", "content": "hi"}],
                    model="m",
                    secrets_client=None,
                    timeout=8,
                    max_retries=0,
                )
        self.assertEqual(ctx.exception.status, 502)
        self.assertEqual(str(ctx.exception), "OpenRouter response finished with error (gen-cut)")
        self.assertNotIn("truncated answer", str(ctx.exception))

    def test_chat_completion_credit_error_beside_partial_text_stays_402(self) -> None:
        """A 402 in a 200 still has status 402, so the staff step trips the budget breaker."""

        def fake_post_json(**_kwargs: Any) -> str:
            return json.dumps(
                {
                    "id": "gen-credits",
                    "error": {"code": 402, "message": "This request requires more credits"},
                    "choices": [{"message": {"content": "partial answer"}, "finish_reason": "error"}],
                }
            )

        with (
            patch.object(openrouter_client, "post_json", fake_post_json),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-env"}, clear=False),
        ):
            with self.assertRaises(openrouter_client.OpenRouterError) as ctx:
                openrouter_client.chat_completion(
                    messages=[{"role": "user", "content": "hi"}],
                    model="m",
                    secrets_client=None,
                    timeout=8,
                    max_retries=0,
                    fallback_models=["b"],
                )
        self.assertEqual(ctx.exception.status, 402)
        self.assertIn("more credits", str(ctx.exception))
        self.assertNotIn("partial answer", str(ctx.exception))

    def test_chat_completion_invalid_choice_shape_has_status_and_walks(self) -> None:
        calls: list[str] = []

        def fake_post_json(**kwargs: Any) -> str:
            model = str((kwargs.get("payload") or {}).get("model") or "")
            calls.append(model)
            if len(calls) != 2:
                return json.dumps({"id": "gen-bad", "choices": ["not-an-object"]})
            return json.dumps({"model": model, "choices": [{"message": {"content": "recovered"}}]})

        with (
            patch.object(openrouter_client, "post_json", fake_post_json),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-env"}, clear=False),
        ):
            completion = openrouter_client.chat_completion(
                messages=[{"role": "user", "content": "hi"}],
                model="a",
                secrets_client=None,
                timeout=8,
                max_retries=0,
                fallback_models=["b"],
            )
            with self.assertRaises(openrouter_client.OpenRouterError) as ctx:
                openrouter_client.chat_completion(
                    messages=[{"role": "user", "content": "hi"}],
                    model="a",
                    secrets_client=None,
                    timeout=8,
                    max_retries=0,
                )
        self.assertEqual(completion.text, "recovered")
        self.assertEqual(calls, ["a", "b", "a"])
        self.assertEqual(ctx.exception.status, 502)
        self.assertEqual(str(ctx.exception), "OpenRouter response choice has invalid shape (gen-bad)")

    def test_chat_completion_returns_blank_text_and_a_tool_call_without_an_error(self) -> None:
        bodies = [
            {"choices": [{"message": {"content": ""}}]},
            {
                "choices": [
                    {
                        "finish_reason": "tool_calls",
                        "message": {
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "c1",
                                    "type": "function",
                                    "function": {"name": "task_finish", "arguments": "{}"},
                                }
                            ],
                        },
                    }
                ]
            },
        ]
        calls = {"n": 0}

        def fake_post_json(**_kwargs: Any) -> str:
            body = bodies[calls["n"]]
            calls["n"] += 1
            return json.dumps(body)

        with (
            patch.object(openrouter_client, "post_json", fake_post_json),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-env"}, clear=False),
        ):
            blank = openrouter_client.chat_completion(
                messages=[{"role": "user", "content": "hi"}],
                model="m",
                secrets_client=None,
                timeout=8,
                max_retries=0,
            )
            tool = openrouter_client.chat_completion(
                messages=[{"role": "user", "content": "hi"}],
                model="m",
                secrets_client=None,
                timeout=8,
                max_retries=0,
            )
        self.assertEqual(blank.text, "")
        self.assertEqual(tool.tool_calls[0].name, "task_finish")

    def test_chat_completion_reports_choice_level_error_when_content_is_empty(self) -> None:
        def fake_post_json(**_kwargs: Any) -> str:
            return json.dumps(
                {
                    "id": "gen-choice",
                    "choices": [
                        {
                            "message": {"content": ""},
                            "error": {
                                "code": "400",
                                "message": "flagged",
                                "metadata": {"error_type": "content_filter"},
                            },
                            "finish_reason": "error",
                        }
                    ],
                }
            )

        with (
            patch.object(openrouter_client, "post_json", fake_post_json),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-env"}, clear=False),
        ):
            with self.assertRaises(openrouter_client.OpenRouterError) as ctx:
                openrouter_client.chat_completion(
                    messages=[{"role": "user", "content": "hi"}],
                    model="m",
                    secrets_client=None,
                    timeout=8,
                    max_retries=0,
                )
        self.assertEqual(ctx.exception.status, 400)
        self.assertIn("content_filter: flagged (gen-choice)", str(ctx.exception))

    def test_retry_after_helpers(self) -> None:
        self.assertEqual(
            openrouter_client._retry_sleep_seconds(1, status=429, retry_after=7),
            7.0,
        )
        self.assertEqual(
            openrouter_client._retry_sleep_seconds(1, status=500, retry_after=None),
            1.5,
        )
        self.assertEqual(
            openrouter_client._retry_sleep_seconds(3, status=429, retry_after=99),
            20.0,
        )


if __name__ == "__main__":
    unittest.main()

from typing import TypeVar

_T = TypeVar("_T")


def _nn(value: _T | None) -> _T:
    assert value is not None
    return value
