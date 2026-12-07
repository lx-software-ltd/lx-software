"""LinkedIn draft reasoning: off when the model allows it, lowest effort when it does not."""

from __future__ import annotations

import os
import threading
import unittest
from email.message import Message
from unittest.mock import patch
from urllib import error as urlerror

from test_support import install_aws_stubs

install_aws_stubs()

import linkedin_draft  # noqa: E402
import linkedin_reasoning  # noqa: E402
from openrouter_client import ChatCompletion  # noqa: E402
from openrouter_message import OpenRouterError  # noqa: E402

DRAFT_JSON = '{"body":"A short hook.\\n\\nOne lesson.","firstComment":"","hashtags":[],"pillar":"architecture"}'
MANDATORY_BODY = '{"error":{"message":"Reasoning is mandatory for this endpoint and cannot be disabled.","code":400}}'


def _rejection() -> OpenRouterError:
    return OpenRouterError(
        f"OpenRouter request failed with status 400: {MANDATORY_BODY}",
        status=400,
        body=MANDATORY_BODY,
    )


class DraftReasoningPolicyTests(unittest.TestCase):
    def setUp(self) -> None:
        linkedin_reasoning.clear_cache()

    def tearDown(self) -> None:
        linkedin_reasoning.clear_cache()

    def test_a_model_that_thinks_by_default_still_has_reasoning_turned_off(self) -> None:
        policy = linkedin_reasoning.policy_from_reasoning(
            {
                "mandatory": False,
                "default_enabled": True,
                "supported_efforts": ["high", "none"],
                "default_effort": "high",
            }
        )
        self.assertEqual(policy.reasoning, {"enabled": False, "exclude": True})
        self.assertEqual(policy.max_tokens, linkedin_reasoning.DRAFT_MAX_TOKENS)
        self.assertEqual(policy.retry_max_tokens, linkedin_reasoning.DRAFT_RETRY_MAX_TOKENS)
        self.assertFalse(policy.mandatory)

    def test_a_missing_reasoning_record_stays_off(self) -> None:
        policy = linkedin_reasoning.policy_from_reasoning(None)
        self.assertEqual(policy.reasoning, {"enabled": False, "exclude": True})
        self.assertFalse(policy.mandatory)

    def test_a_mandatory_model_uses_its_smallest_effort_and_a_larger_budget(self) -> None:
        policy = linkedin_reasoning.policy_from_reasoning(
            {"mandatory": True, "supported_efforts": ["max", "xhigh", "high", "medium", "low", "minimal"]}
        )
        self.assertEqual(policy.reasoning, {"effort": "minimal", "exclude": True})
        self.assertEqual(
            policy.max_tokens,
            linkedin_reasoning.DRAFT_MAX_TOKENS + linkedin_reasoning.REASONING_HEADROOM,
        )
        self.assertLess(policy.max_tokens, linkedin_reasoning.DRAFT_MAX_TOKENS * 2)
        self.assertEqual(policy.retry_max_tokens, linkedin_reasoning.MANDATORY_RETRY_MAX_TOKENS)
        self.assertTrue(policy.mandatory)
        low_only = linkedin_reasoning.policy_from_reasoning(
            {"mandatory": True, "supported_efforts": ["max", "high", "low"]}
        )
        self.assertEqual(low_only.reasoning["effort"], "low")

    def test_a_mandatory_model_does_not_send_the_none_effort(self) -> None:
        policy = linkedin_reasoning.policy_from_reasoning({"mandatory": True, "supported_efforts": ["none", "high"]})
        self.assertEqual(policy.reasoning["effort"], "high")
        # A row with no effort list accepts every effort, so low is allowed.
        no_list = linkedin_reasoning.policy_from_reasoning({"mandatory": True})
        self.assertEqual(no_list.reasoning, {"effort": "low", "exclude": True})

    def test_the_openrouter_400_is_the_mandatory_rejection(self) -> None:
        self.assertTrue(linkedin_reasoning.disabled_was_rejected(_rejection()))
        shorter = OpenRouterError("Reasoning is mandatory", status=400, body="")
        self.assertTrue(linkedin_reasoning.disabled_was_rejected(shorter))
        other = OpenRouterError("model not found", status=400, body="model not found")
        self.assertFalse(linkedin_reasoning.disabled_was_rejected(other))
        upstream = OpenRouterError(MANDATORY_BODY, status=500, body=MANDATORY_BODY)
        self.assertFalse(linkedin_reasoning.disabled_was_rejected(upstream))

    def test_each_model_row_is_read_once_and_a_bad_slug_is_not_fetched(self) -> None:
        rows = {
            "z-ai/glm-5.3": {
                "mandatory": True,
                "default_enabled": True,
                "supported_efforts": ["max", "high", "low"],
                "default_effort": "max",
            },
            "qwen/qwen4-max": {"mandatory": False, "default_enabled": True},
        }

        def fetch(slug: str) -> dict:
            calls.append(slug)
            return {"data": {"id": slug, "reasoning": rows[slug]}}

        calls: list[str] = []
        with patch.object(linkedin_reasoning, "_fetch_model", side_effect=fetch):
            mandatory = linkedin_reasoning.policy_for("z-ai/glm-5.3")
            again = linkedin_reasoning.policy_for("z-ai/glm-5.3")
            optional = linkedin_reasoning.policy_for("qwen/qwen4-max")
            unknown = linkedin_reasoning.policy_for("test-model")
            hostile = linkedin_reasoning.policy_for("https://evil.example/model")
        self.assertEqual(calls, ["z-ai/glm-5.3", "qwen/qwen4-max"])
        self.assertEqual(mandatory.reasoning["effort"], "low")
        self.assertEqual(again.reasoning, mandatory.reasoning)
        self.assertEqual(optional.reasoning, {"enabled": False, "exclude": True})
        self.assertFalse(unknown.mandatory)
        self.assertFalse(hostile.mandatory)
        self.assertEqual(
            linkedin_reasoning.model_url("z-ai/glm-5.3"), "https://openrouter.ai/api/v1/model/z-ai/glm-5.3"
        )
        self.assertIsNone(linkedin_reasoning.model_url("test-model"))
        self.assertIsNone(linkedin_reasoning.model_url("../etc/passwd"))
        self.assertEqual(
            linkedin_reasoning.model_url("recursive/flint-latest:free"),
            "https://openrouter.ai/api/v1/model/recursive/flint-latest%3Afree",
        )

    def test_a_catalogue_failure_is_reread_after_a_minute(self) -> None:
        clock = {"t": 1_000.0}
        with patch.object(linkedin_reasoning, "_now", lambda: clock["t"]):
            with patch.object(linkedin_reasoning, "_fetch_model", side_effect=OSError("down")) as fetch:
                first = linkedin_reasoning.policy_for("z-ai/glm-5.3")
                second = linkedin_reasoning.policy_for("z-ai/glm-5.3")
                clock["t"] += linkedin_reasoning.CATALOGUE_FAILURE_TTL_SECONDS + 1
                third = linkedin_reasoning.policy_for("z-ai/glm-5.3")
        self.assertFalse(first.mandatory)
        self.assertEqual(second.reasoning, {"enabled": False, "exclude": True})
        self.assertFalse(third.mandatory)
        self.assertEqual(fetch.call_count, 2)


class DraftReasoningCallTests(unittest.TestCase):
    def setUp(self) -> None:
        linkedin_reasoning.clear_cache()

    def tearDown(self) -> None:
        linkedin_reasoning.clear_cache()

    def test_chat_retries_once_when_disabling_reasoning_is_rejected(self) -> None:
        completion = ChatCompletion(text="{}", model="z-ai/glm-5.3", finish_reason="stop")
        with patch.object(linkedin_reasoning, "_fetch_model", return_value={"data": {"id": "z-ai/glm-5.3"}}) as fetch:
            with patch("openrouter_client.chat_completion", side_effect=[_rejection(), completion]) as chat:
                with patch.object(linkedin_reasoning, "_log_event") as log:
                    result = linkedin_reasoning.chat(
                        messages=[{"role": "user", "content": "x"}],
                        model="z-ai/glm-5.3",
                        secrets_client=object(),
                        timeout=60,
                        max_tokens=linkedin_reasoning.DRAFT_MAX_TOKENS,
                        reasoning={"enabled": False, "exclude": True},
                        temperature=0.9,
                        service="linkedin",
                        owner="draft",
                    )
            remembered = linkedin_reasoning.policy_for("z-ai/glm-5.3")
        self.assertIs(result, completion)
        self.assertEqual(chat.call_count, 2)
        first, second = chat.call_args_list
        self.assertFalse(first.kwargs["reasoning"]["enabled"])
        self.assertEqual(second.kwargs["reasoning"], {"effort": "low", "exclude": True})
        self.assertEqual(second.kwargs["max_tokens"], linkedin_reasoning.MANDATORY_MAX_TOKENS)
        self.assertTrue(second.kwargs["json_mode"])
        self.assertEqual(log.call_args.kwargs["tag"], "linkedin_draft_reasoning_required")
        self.assertEqual(log.call_args.kwargs["model"], "z-ai/glm-5.3")
        self.assertTrue(remembered.mandatory)
        self.assertEqual(remembered.reasoning["effort"], "low")
        self.assertEqual(fetch.call_count, 1)

    def test_a_different_400_is_not_retried(self) -> None:
        other = OpenRouterError("OpenRouter request failed with status 400: model not found", status=400, body="")
        with patch("openrouter_client.chat_completion", side_effect=other) as chat:
            with self.assertRaises(OpenRouterError):
                linkedin_reasoning.chat(
                    messages=[{"role": "user", "content": "x"}],
                    model="z-ai/glm-5.3",
                    secrets_client=object(),
                    timeout=60,
                    max_tokens=2000,
                    reasoning={"enabled": False, "exclude": True},
                    temperature=0.9,
                    service="linkedin",
                    owner="draft",
                )
        self.assertEqual(chat.call_count, 1)

    def test_complete_json_uses_low_effort_when_the_catalogue_requires_reasoning(self) -> None:
        payload = {
            "data": {
                "id": "z-ai/glm-5.3",
                "reasoning": {"mandatory": True, "supported_efforts": ["max", "high", "low"]},
            }
        }
        completion = ChatCompletion(
            text=DRAFT_JSON,
            model="z-ai/glm-5.3",
            finish_reason="stop",
            usage={"cost": 0.01},
        )
        with patch.object(linkedin_reasoning, "_fetch_model", return_value=payload):
            with patch.dict(os.environ, {"OPENROUTER_MODEL": "z-ai/glm-5.3"}):
                with patch("openrouter_client.chat_completion", return_value=completion) as chat:
                    parsed, cost = linkedin_draft.complete_json([{"role": "user", "content": "x"}])
        self.assertEqual(parsed["body"], "A short hook.\n\nOne lesson.")
        self.assertAlmostEqual(cost, 0.01)
        self.assertEqual(chat.call_count, 1)
        sent = chat.call_args.kwargs
        self.assertEqual(sent["reasoning"], {"effort": "low", "exclude": True})
        self.assertEqual(sent["max_tokens"], linkedin_reasoning.MANDATORY_MAX_TOKENS)
        self.assertTrue(sent["json_mode"])
        self.assertEqual(sent["temperature"], linkedin_draft.DRAFT_TEMPERATURE)
        self.assertEqual(sent["service"], "linkedin")
        self.assertEqual(sent["owner"], "draft")

    def test_complete_json_recovers_when_the_model_rejects_disabled_reasoning(self) -> None:
        completion = ChatCompletion(
            text=DRAFT_JSON,
            model="z-ai/glm-5.3",
            finish_reason="stop",
            usage={"cost": 0.02},
        )
        with patch.object(linkedin_reasoning, "_fetch_model", return_value={"data": {"id": "z-ai/glm-5.3"}}):
            with patch.dict(os.environ, {"OPENROUTER_MODEL": "z-ai/glm-5.3"}):
                with patch("openrouter_client.chat_completion", side_effect=[_rejection(), completion]) as chat:
                    parsed, _cost = linkedin_draft.complete_json([{"role": "user", "content": "x"}])
        self.assertEqual(parsed["body"], "A short hook.\n\nOne lesson.")
        self.assertEqual(chat.call_count, 2)
        self.assertFalse(chat.call_args_list[0].kwargs["reasoning"]["enabled"])
        self.assertEqual(chat.call_args_list[0].kwargs["max_tokens"], linkedin_reasoning.DRAFT_MAX_TOKENS)
        self.assertEqual(chat.call_args_list[1].kwargs["reasoning"]["effort"], "low")
        self.assertGreaterEqual(chat.call_args_list[1].kwargs["max_tokens"], linkedin_reasoning.MANDATORY_MAX_TOKENS)

    def test_a_cut_off_mandatory_reply_retries_with_the_larger_budget(self) -> None:
        payload = {
            "data": {"id": "z-ai/glm-5.3", "reasoning": {"mandatory": True, "supported_efforts": ["high", "low"]}}
        }
        thinking = ChatCompletion(
            text="The user wants a post",
            model="z-ai/glm-5.3",
            finish_reason="length",
            usage={"cost": 0.01},
        )
        with patch.object(linkedin_reasoning, "_fetch_model", return_value=payload):
            with patch.dict(os.environ, {"OPENROUTER_MODEL": "z-ai/glm-5.3"}):
                with patch("openrouter_client.chat_completion", return_value=thinking) as chat:
                    with self.assertRaises(linkedin_draft.DraftError) as caught:
                        linkedin_draft.complete_json([{"role": "user", "content": "x"}])
        self.assertEqual(chat.call_count, 2)
        first, second = chat.call_args_list
        self.assertEqual(first.kwargs["max_tokens"], linkedin_reasoning.MANDATORY_MAX_TOKENS)
        self.assertEqual(second.kwargs["max_tokens"], linkedin_reasoning.MANDATORY_RETRY_MAX_TOKENS)
        self.assertEqual(first.kwargs["reasoning"]["effort"], "low")
        self.assertEqual(second.kwargs["reasoning"]["effort"], "low")
        self.assertIn("cut off", second.kwargs["messages"][-1]["content"])
        self.assertIn("z-ai/glm-5.3", str(caught.exception))
        self.assertTrue(caught.exception.stop)

    def test_the_retry_shares_the_callers_timeout(self) -> None:
        clock = {"t": 100.0}
        seen: list[float] = []
        completion = ChatCompletion(text="{}", model="z-ai/glm-5.3", finish_reason="stop")

        def complete(**kwargs: object) -> ChatCompletion:
            seen.append(float(kwargs["wall_clock_seconds"]))  # type: ignore[arg-type]
            clock["t"] += 7
            if len(seen) == 1:
                raise _rejection()
            return completion

        with patch.object(linkedin_reasoning, "_now", lambda: clock["t"]):
            with patch.object(linkedin_reasoning, "_fetch_model", return_value={"data": {"id": "z-ai/glm-5.3"}}):
                with patch("openrouter_client.chat_completion", side_effect=complete):
                    linkedin_reasoning.chat(
                        messages=[{"role": "user", "content": "x"}],
                        model="z-ai/glm-5.3",
                        secrets_client=object(),
                        timeout=60,
                        max_tokens=linkedin_reasoning.DRAFT_MAX_TOKENS,
                        reasoning={"enabled": False, "exclude": True},
                        temperature=0.9,
                        service="linkedin",
                        owner="draft",
                    )
        self.assertEqual(seen, [60.0, 53.0])

    def test_a_rejected_exclude_flag_is_dropped(self) -> None:
        completion = ChatCompletion(text="{}", model="z-ai/glm-5.3", finish_reason="stop")
        with patch.object(linkedin_reasoning, "_fetch_model", return_value={"data": {"id": "z-ai/glm-5.3"}}):
            with patch(
                "openrouter_client.chat_completion", side_effect=[_rejection(), _rejection(), completion]
            ) as chat:
                linkedin_reasoning.chat(
                    messages=[{"role": "user", "content": "x"}],
                    model="z-ai/glm-5.3",
                    secrets_client=object(),
                    timeout=60,
                    max_tokens=2000,
                    reasoning={"enabled": False, "exclude": True},
                    temperature=0.9,
                    service="linkedin",
                    owner="draft",
                )
        self.assertEqual(chat.call_count, 3)
        self.assertNotIn("exclude", chat.call_args_list[2].kwargs["reasoning"])
        self.assertEqual(chat.call_args_list[2].kwargs["reasoning"]["effort"], "low")

    def test_a_rejected_effort_steps_up_once(self) -> None:
        refused = OpenRouterError("unsupported effort", status=400, body="effort low is not allowed")
        completion = ChatCompletion(text="{}", model="minimax/minimax-m2.7", finish_reason="stop")
        with patch.object(
            linkedin_reasoning,
            "_fetch_model",
            return_value={"data": {"id": "minimax/minimax-m2.7", "reasoning": {"mandatory": True}}},
        ):
            with patch("openrouter_client.chat_completion", side_effect=[_rejection(), refused, completion]) as chat:
                linkedin_reasoning.chat(
                    messages=[{"role": "user", "content": "x"}],
                    model="minimax/minimax-m2.7",
                    secrets_client=object(),
                    timeout=60,
                    max_tokens=2000,
                    reasoning={"enabled": False, "exclude": True},
                    temperature=0.9,
                    service="linkedin",
                    owner="draft",
                )
        self.assertEqual(chat.call_args_list[1].kwargs["reasoning"]["effort"], "low")
        self.assertEqual(chat.call_args_list[2].kwargs["reasoning"]["effort"], "medium")

    def test_a_mandatory_first_call_drops_exclude_when_the_provider_rejects_it(self) -> None:
        refused = OpenRouterError(
            "exclude is not supported",
            status=400,
            body="reasoning exclude cannot be disabled",
        )
        completion = ChatCompletion(text="{}", model="z-ai/glm-5.3", finish_reason="stop")
        with patch("openrouter_client.chat_completion", side_effect=[refused, completion]) as chat:
            linkedin_reasoning.chat(
                messages=[{"role": "user", "content": "x"}],
                model="z-ai/glm-5.3",
                secrets_client=object(),
                timeout=60,
                max_tokens=linkedin_reasoning.MANDATORY_MAX_TOKENS,
                reasoning={"effort": "low", "exclude": True},
                temperature=0.9,
                service="linkedin",
                owner="draft",
            )
        self.assertEqual(chat.call_count, 2)
        self.assertEqual(chat.call_args_list[1].kwargs["reasoning"], {"effort": "low"})

    def test_a_learned_rejection_expires_with_the_catalogue_row(self) -> None:
        clock = {"t": 5_000.0}
        completion = ChatCompletion(text="{}", model="z-ai/glm-5.3", finish_reason="stop")
        row = {"data": {"id": "z-ai/glm-5.3", "reasoning": {"mandatory": False, "default_enabled": True}}}
        with patch.object(linkedin_reasoning, "_now", lambda: clock["t"]):
            with patch.object(linkedin_reasoning, "_fetch_model", return_value=row):
                with patch("openrouter_client.chat_completion", side_effect=[_rejection(), completion]):
                    linkedin_reasoning.chat(
                        messages=[{"role": "user", "content": "x"}],
                        model="z-ai/glm-5.3",
                        secrets_client=object(),
                        timeout=60,
                        max_tokens=2000,
                        reasoning={"enabled": False, "exclude": True},
                        temperature=0.9,
                        service="linkedin",
                        owner="draft",
                    )
                self.assertTrue(linkedin_reasoning.policy_for("z-ai/glm-5.3").mandatory)
                clock["t"] += linkedin_reasoning.CATALOGUE_TTL_SECONDS + 1
                self.assertFalse(linkedin_reasoning.policy_for("z-ai/glm-5.3").mandatory)

    def test_concurrent_callers_share_one_model_read(self) -> None:
        started = threading.Event()
        release = threading.Event()
        calls: list[str] = []

        def fetch(slug: str) -> dict:
            calls.append(slug)
            started.set()
            self.assertTrue(release.wait(2))
            return {"data": {"id": slug, "reasoning": {"mandatory": True, "supported_efforts": ["low"]}}}

        found: list[linkedin_reasoning.DraftPolicy] = []

        def run() -> None:
            found.append(linkedin_reasoning.policy_for("z-ai/glm-5.3"))

        with patch.object(linkedin_reasoning, "_fetch_model", side_effect=fetch):
            first = threading.Thread(target=run)
            second = threading.Thread(target=run)
            first.start()
            self.assertTrue(started.wait(2))
            second.start()
            release.set()
            first.join(2)
            second.join(2)
        self.assertEqual(calls, ["z-ai/glm-5.3"])
        self.assertEqual([row.mandatory for row in found], [True, True])

    def test_a_missing_model_is_reread_when_the_row_expires(self) -> None:
        clock = {"t": 2_000.0}
        missing = urlerror.HTTPError(
            "https://openrouter.ai/api/v1/model/z-ai/missing",
            404,
            "missing",
            hdrs=Message(),
            fp=None,
        )
        with patch.object(linkedin_reasoning, "_now", lambda: clock["t"]):
            with patch.object(linkedin_reasoning, "_fetch_model", side_effect=missing) as fetch:
                self.assertFalse(linkedin_reasoning.policy_for("z-ai/missing").mandatory)
                self.assertFalse(linkedin_reasoning.policy_for("z-ai/missing").mandatory)
                clock["t"] += linkedin_reasoning.CATALOGUE_TTL_SECONDS + 1
                self.assertFalse(linkedin_reasoning.policy_for("z-ai/missing").mandatory)
        self.assertEqual(fetch.call_count, 2)

    def test_a_public_model_row_uses_low_effort_and_leaves_the_trace_out(self) -> None:
        # Shape of GET /api/v1/model/z-ai/glm-5.3. exclude stays, because the
        # published field means the model still reasons.
        payload = {
            "data": {
                "id": "z-ai/glm-5.3",
                "reasoning": {
                    "mandatory": True,
                    "default_enabled": True,
                    "supported_efforts": ["max", "high", "low"],
                    "default_effort": "max",
                },
            }
        }
        parsed = linkedin_reasoning.reasoning_from_model(payload)
        policy = linkedin_reasoning.policy_from_reasoning(parsed)
        self.assertTrue(parsed["mandatory"])
        self.assertEqual(set(policy.reasoning), {"effort", "exclude"})
        self.assertEqual(policy.reasoning["effort"], "low")
        self.assertTrue(policy.reasoning["exclude"])
