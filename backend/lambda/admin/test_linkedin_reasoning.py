"""LinkedIn draft reasoning: off when the model allows it, lowest effort when it does not."""

from __future__ import annotations

import os
import unittest
from unittest.mock import patch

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
        self.assertEqual(policy.max_tokens, linkedin_reasoning.MANDATORY_MAX_TOKENS)
        self.assertEqual(policy.retry_max_tokens, linkedin_reasoning.MANDATORY_RETRY_MAX_TOKENS)
        self.assertTrue(policy.mandatory)
        low_only = linkedin_reasoning.policy_from_reasoning(
            {"mandatory": True, "supported_efforts": ["max", "high", "low"]}
        )
        self.assertEqual(low_only.reasoning["effort"], "low")

    def test_a_mandatory_model_does_not_send_the_none_effort(self) -> None:
        policy = linkedin_reasoning.policy_from_reasoning({"mandatory": True, "supported_efforts": ["none", "high"]})
        self.assertEqual(policy.reasoning["effort"], "high")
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

    def test_the_catalogue_is_read_once(self) -> None:
        payload = {
            "data": [
                {"id": "z-ai/glm-5.3", "reasoning": {"mandatory": True, "supported_efforts": ["max", "high", "low"]}},
                "skip",
                {"reasoning": {"mandatory": True}},
                {"id": "qwen/qwen4-max", "reasoning": {"mandatory": False, "default_enabled": True}},
            ]
        }
        with patch.object(linkedin_reasoning, "_fetch_models", return_value=payload) as fetch:
            mandatory = linkedin_reasoning.policy_for("z-ai/glm-5.3")
            optional = linkedin_reasoning.policy_for("qwen/qwen4-max")
            unknown = linkedin_reasoning.policy_for("test-model")
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(mandatory.reasoning["effort"], "low")
        self.assertEqual(optional.reasoning, {"enabled": False, "exclude": True})
        self.assertFalse(unknown.mandatory)
        self.assertEqual(unknown.max_tokens, linkedin_reasoning.DRAFT_MAX_TOKENS)

    def test_a_catalogue_failure_leaves_reasoning_off_and_is_not_retried(self) -> None:
        with patch.object(linkedin_reasoning, "_fetch_models", side_effect=OSError("down")) as fetch:
            first = linkedin_reasoning.policy_for("z-ai/glm-5.3")
            second = linkedin_reasoning.policy_for("qwen/qwen4-max")
        self.assertFalse(first.mandatory)
        self.assertEqual(first.reasoning, {"enabled": False, "exclude": True})
        self.assertEqual(second.max_tokens, linkedin_reasoning.DRAFT_MAX_TOKENS)
        self.assertEqual(fetch.call_count, 1)


class DraftReasoningCallTests(unittest.TestCase):
    def setUp(self) -> None:
        linkedin_reasoning.clear_cache()

    def tearDown(self) -> None:
        linkedin_reasoning.clear_cache()

    def test_chat_retries_once_when_disabling_reasoning_is_rejected(self) -> None:
        completion = ChatCompletion(text="{}", model="z-ai/glm-5.3", finish_reason="stop")
        with patch.object(linkedin_reasoning, "_fetch_models", return_value={"data": []}) as fetch:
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
            "data": [
                {"id": "z-ai/glm-5.3", "reasoning": {"mandatory": True, "supported_efforts": ["max", "high", "low"]}}
            ]
        }
        completion = ChatCompletion(
            text=DRAFT_JSON,
            model="z-ai/glm-5.3",
            finish_reason="stop",
            usage={"cost": 0.01},
        )
        with patch.object(linkedin_reasoning, "_fetch_models", return_value=payload):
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
        with patch.object(linkedin_reasoning, "_fetch_models", return_value={"data": []}):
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
            "data": [{"id": "z-ai/glm-5.3", "reasoning": {"mandatory": True, "supported_efforts": ["high", "low"]}}]
        }
        thinking = ChatCompletion(
            text="The user wants a post",
            model="z-ai/glm-5.3",
            finish_reason="length",
            usage={"cost": 0.01},
        )
        with patch.object(linkedin_reasoning, "_fetch_models", return_value=payload):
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
