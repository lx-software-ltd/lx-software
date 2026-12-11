"""Board completions use the same reasoning policy as a LinkedIn draft."""

from __future__ import annotations

import unittest
from unittest.mock import patch

import board_budget
import board_store
import linkedin_reasoning
import openrouter_client
import openrouter_usage
import test_board
from openrouter_message import OpenRouterError

_REJECTION = OpenRouterError(
    "OpenRouter request failed with status 400: Reasoning is mandatory for this endpoint and cannot be disabled.",
    status=400,
    body="Reasoning is mandatory for this endpoint and cannot be disabled.",
)


def _done(model: str = "z-ai/glm-5.3") -> openrouter_client.ChatCompletion:
    return openrouter_client.ChatCompletion(text="{}", model=model, finish_reason="stop", usage={"cost": 0.01})


class BoardReasoningTests(unittest.TestCase):
    def setUp(self) -> None:
        linkedin_reasoning.clear_cache()

    def tearDown(self) -> None:
        linkedin_reasoning.clear_cache()

    def _call(self, chat, **overrides: object) -> openrouter_client.ChatCompletion:
        kwargs = {
            "table": object(),
            "messages": [{"role": "user", "content": "Draft the agenda"}],
            "model": "z-ai/glm-5.3",
            "timeout": 60,
            "json_mode": True,
            "temperature": 0.3,
            "max_tokens": 900,
            "tools": [{"type": "function", "function": {"name": "board_list_actions"}}],
            "tool_choice": "auto",
            "settings": {},
        }
        kwargs.update(overrides)
        with patch.object(board_budget, "_get_secretsmanager_client", return_value=object()):
            with patch.object(board_store, "add_usage_day"):
                with patch.object(openrouter_usage, "add_usage_day"):
                    with patch.object(openrouter_client, "chat_completion", side_effect=chat) as mocked:
                        self.mocked = mocked
                        return board_budget.board_completion(**kwargs)  # type: ignore[arg-type]

    def test_a_model_that_allows_it_keeps_reasoning_off_and_its_own_budget(self) -> None:
        row = {"data": {"id": "qwen/qwen4-max", "reasoning": {"mandatory": False, "default_enabled": True}}}
        with patch.object(linkedin_reasoning, "_fetch_model", return_value=row):
            self._call(lambda **_kwargs: _done("qwen/qwen4-max"), model="qwen/qwen4-max")
        sent = self.mocked.call_args.kwargs
        self.assertEqual(self.mocked.call_count, 1)
        self.assertEqual(sent["reasoning"], {"enabled": False, "exclude": True})
        self.assertEqual(sent["max_tokens"], 900)
        self.assertEqual(sent["timeout"], 60)
        self.assertIsNone(sent["wall_clock_seconds"])
        self.assertTrue(sent["json_mode"])
        self.assertEqual(sent["tools"][0]["function"]["name"], "board_list_actions")
        self.assertEqual(sent["service"], openrouter_client.SERVICE_EXECUTIVE_BOARD)
        self.assertEqual(sent["owner"], board_store.BOARD_KEY)

    def test_a_mandatory_model_uses_low_effort_and_a_thousand_tokens_of_headroom(self) -> None:
        row = {
            "data": {
                "id": "z-ai/glm-5.3",
                "reasoning": {"mandatory": True, "supported_efforts": ["max", "high", "low"]},
            }
        }
        with patch.object(linkedin_reasoning, "_fetch_model", return_value=row):
            self._call(lambda **_kwargs: _done())
        sent = self.mocked.call_args.kwargs
        self.assertEqual(sent["reasoning"], {"effort": "low", "exclude": True})
        self.assertEqual(sent["max_tokens"], 900 + linkedin_reasoning.REASONING_HEADROOM)

    def test_an_omitted_token_ceiling_stays_omitted(self) -> None:
        row = {"data": {"id": "z-ai/glm-5.3", "reasoning": {"mandatory": True, "supported_efforts": ["low"]}}}
        with patch.object(linkedin_reasoning, "_fetch_model", return_value=row):
            self._call(lambda **_kwargs: _done(), max_tokens=None)
        self.assertIsNone(self.mocked.call_args.kwargs["max_tokens"])
        self.assertEqual(self.mocked.call_args.kwargs["reasoning"]["effort"], "low")

    def test_a_mandatory_rejection_retries_once_inside_the_same_timeout(self) -> None:
        clock = {"t": 100.0}
        seen: list[dict[str, object]] = []

        def complete(**kwargs: object) -> openrouter_client.ChatCompletion:
            seen.append(kwargs)
            clock["t"] += 7
            if len(seen) == 1:
                raise _REJECTION
            return _done()

        row = {"data": {"id": "z-ai/glm-5.3", "reasoning": {"mandatory": False}}}
        with patch.object(board_budget, "_now", lambda: clock["t"]):
            with patch.object(linkedin_reasoning, "_fetch_model", return_value=row):
                self._call(complete, wall_clock_seconds=90)
        self.assertEqual(len(seen), 2)
        self.assertEqual(seen[0]["reasoning"], {"enabled": False, "exclude": True})
        self.assertEqual(seen[0]["max_tokens"], 900)
        self.assertEqual(seen[0]["timeout"], 60)
        self.assertEqual(seen[0]["wall_clock_seconds"], 90)
        self.assertEqual(seen[1]["reasoning"], {"effort": "low", "exclude": True})
        self.assertEqual(seen[1]["max_tokens"], 900 + linkedin_reasoning.REASONING_HEADROOM)
        self.assertEqual(seen[1]["wall_clock_seconds"], 53.0)
        self.assertTrue(linkedin_reasoning.policy_for("z-ai/glm-5.3").mandatory)

    def test_a_rejected_exclude_flag_is_dropped_on_the_third_call(self) -> None:
        refused = OpenRouterError("exclude is not supported", status=400, body="exclude cannot be disabled")
        calls: list[dict[str, object]] = []

        def complete(**kwargs: object) -> openrouter_client.ChatCompletion:
            calls.append(kwargs["reasoning"])  # type: ignore[arg-type]
            if len(calls) < 3:
                raise refused if len(calls) == 2 else _REJECTION
            return _done()

        row = {"data": {"id": "z-ai/glm-5.3", "reasoning": {"mandatory": False}}}
        with patch.object(linkedin_reasoning, "_fetch_model", return_value=row):
            self._call(complete)
        self.assertEqual(calls[1], {"effort": "low", "exclude": True})
        self.assertEqual(calls[2], {"effort": "low"})

    def test_a_different_400_is_not_retried(self) -> None:
        other = OpenRouterError("model not found", status=400, body="model not found")
        row = {"data": {"id": "z-ai/glm-5.3", "reasoning": {"mandatory": False}}}
        with patch.object(linkedin_reasoning, "_fetch_model", return_value=row):
            with self.assertRaises(OpenRouterError):
                self._call(other)
        self.assertEqual(self.mocked.call_count, 1)

    def test_a_deep_dive_thinks_at_low_effort_with_one_headroom(self) -> None:
        budget = board_budget.phase_budget("deepDive", "synthesis", 2200)
        self.assertEqual(budget, {"max_tokens": 2200 + linkedin_reasoning.REASONING_HEADROOM, "think": True})
        self.assertEqual(
            board_budget.phase_budget("standup", "synthesis", 2200),
            {"max_tokens": 2200, "think": False},
        )
        self.assertFalse(board_budget.phase_budget("deepDive", "agenda", 900)["think"])
        self.assertFalse(board_budget.phase_budget("deepDive", "positions", 1400)["think"])
        self.assertTrue(board_budget.phase_budget("deepDive", "challenge", 900)["think"])
        row = {"data": {"id": "qwen/qwen4-max", "reasoning": {"mandatory": False, "default_enabled": True}}}
        with patch.object(linkedin_reasoning, "_fetch_model", return_value=row):
            self._call(lambda **_kwargs: _done("qwen/qwen4-max"), model="qwen/qwen4-max", tag="minutes", **budget)
        sent = self.mocked.call_args.kwargs
        self.assertEqual(sent["reasoning"], {"effort": "low", "exclude": True})
        self.assertEqual(sent["max_tokens"], 3200)

    def test_a_mandatory_model_does_not_get_a_second_headroom(self) -> None:
        row = {
            "data": {
                "id": "z-ai/glm-5.3",
                "reasoning": {"mandatory": True, "supported_efforts": ["max", "high", "low"]},
            }
        }
        with patch.object(linkedin_reasoning, "_fetch_model", return_value=row):
            self._call(
                lambda **_kwargs: _done(),
                think=True,
                max_tokens=900 + linkedin_reasoning.REASONING_HEADROOM,
            )
        sent = self.mocked.call_args.kwargs
        self.assertEqual(sent["reasoning"], {"effort": "low", "exclude": True})
        self.assertEqual(sent["max_tokens"], 900 + linkedin_reasoning.REASONING_HEADROOM)

    def test_a_model_that_rejects_reasoning_is_called_again_with_it_off(self) -> None:
        refused = OpenRouterError("reasoning is not supported", status=400, body="reasoning is not supported")

        def complete(**kwargs: object) -> openrouter_client.ChatCompletion:
            reasoning = kwargs["reasoning"]
            if isinstance(reasoning, dict) and reasoning.get("effort") == "low":
                raise refused
            return _done("qwen/qwen3-235b-a22b-2507")

        row = {"data": {"id": "qwen/qwen3-235b-a22b-2507", "reasoning": {"mandatory": False}}}
        with patch.object(linkedin_reasoning, "_fetch_model", return_value=row):
            done = self._call(complete, model="qwen/qwen3-235b-a22b-2507", think=True, max_tokens=1900)
        self.assertEqual(done.text, "{}")
        self.assertEqual(self.mocked.call_count, 2)
        self.assertEqual(self.mocked.call_args.kwargs["reasoning"], {"enabled": False, "exclude": True})

    def test_a_thinking_call_does_not_retry_an_unrelated_400(self) -> None:
        other = OpenRouterError("model not found", status=400, body="model not found")
        row = {"data": {"id": "qwen/qwen4-max", "reasoning": {"mandatory": False}}}
        with patch.object(linkedin_reasoning, "_fetch_model", return_value=row):
            with self.assertRaises(OpenRouterError):
                self._call(other, model="qwen/qwen4-max", think=True, max_tokens=1900)
        self.assertEqual(self.mocked.call_count, 1)

    def test_a_cut_off_thinking_reply_retries_once_inside_the_same_deadline(self) -> None:
        clock = {"t": 100.0}
        seen: list[dict[str, object]] = []

        def complete(**kwargs: object) -> openrouter_client.ChatCompletion:
            seen.append(kwargs)
            clock["t"] += 7
            if len(seen) == 1:
                return openrouter_client.ChatCompletion(
                    text="",
                    model="qwen/qwen4-max",
                    finish_reason="length",
                    usage={"cost": 0.01, "completionTokens": 1900},
                )
            return _done("qwen/qwen4-max")

        row = {"data": {"id": "qwen/qwen4-max", "reasoning": {"mandatory": False}}}
        recorded: dict[str, object] = {}

        def record(_table: object, usage: dict[str, object]) -> None:
            recorded["usage"] = usage

        with patch.object(board_budget, "_now", lambda: clock["t"]):
            with patch.object(linkedin_reasoning, "_fetch_model", return_value=row):
                with patch.object(board_budget, "_get_secretsmanager_client", return_value=object()):
                    with patch.object(board_store, "add_usage_day", record):
                        with patch.object(openrouter_usage, "add_usage_day"):
                            with patch.object(openrouter_client, "chat_completion", side_effect=complete) as mocked:
                                self.mocked = mocked
                                done = board_budget.board_completion(
                                    table=object(),
                                    messages=[{"role": "user", "content": "Write the minutes"}],
                                    model="qwen/qwen4-max",
                                    timeout=60,
                                    json_mode=True,
                                    max_tokens=3200,
                                    think=True,
                                )
        self.assertEqual(done.text, "{}")
        self.assertEqual(len(seen), 2)
        self.assertEqual(seen[0]["max_tokens"], 3200)
        self.assertEqual(seen[1]["max_tokens"], 6000)
        self.assertEqual(seen[1]["reasoning"], {"effort": "low", "exclude": True})
        self.assertEqual(seen[1]["timeout"], 53)
        self.assertEqual(seen[1]["wall_clock_seconds"], 53.0)
        usage = recorded["usage"]
        self.assertIsInstance(usage, dict)
        assert isinstance(usage, dict)
        self.assertAlmostEqual(float(usage["cost"]), 0.02)

    def test_a_prose_trace_is_dropped_only_on_a_thinking_json_call(self) -> None:
        self.assertEqual(
            openrouter_client.extract_message_text(
                {"choices": [{"message": {"content": "", "reasoning": "weighing the split"}}]}
            ),
            "weighing the split",
        )
        row = {"data": {"id": "qwen/qwen4-max", "reasoning": {"mandatory": False}}}

        def prose(**_kwargs: object) -> openrouter_client.ChatCompletion:
            return openrouter_client.ChatCompletion(
                text="weighing the split", model="qwen/qwen4-max", finish_reason="stop"
            )

        with patch.object(linkedin_reasoning, "_fetch_model", return_value=row):
            dropped = self._call(prose, model="qwen/qwen4-max", think=True, json_mode=True, max_tokens=1900)
            kept = self._call(prose, model="qwen/qwen4-max", think=False, json_mode=True, max_tokens=900)
        self.assertEqual(dropped.text, "")
        self.assertEqual(kept.text, "weighing the split")
        fenced = openrouter_client.ChatCompletion(
            text='```json\n{"items":[]}\n```', model="qwen/qwen4-max", finish_reason="stop"
        )
        with patch.object(linkedin_reasoning, "_fetch_model", return_value=row):
            kept_json = self._call(lambda **_kwargs: fenced, model="qwen/qwen4-max", think=True, json_mode=True)
        self.assertEqual(kept_json.text, '{"items":[]}')


def _user_text(body: dict[str, object]) -> str:
    messages = body.get("messages")
    if not isinstance(messages, list):
        return ""
    for message in reversed(messages):
        if isinstance(message, dict) and message.get("role") == "user":
            return str(message.get("content") or "")
    return ""


class MeetingThinkingTests(test_board.BoardTestCase):
    def test_a_deep_dive_thinks_on_the_challenge_and_the_minutes_only(self) -> None:
        status, body = self.call(
            "/v1/admin/siutindei/board/meetings", "POST", {"mode": "deepDive", "topic": "Provider onboarding"}
        )
        self.assertEqual(status, 202)
        headroom = linkedin_reasoning.REASONING_HEADROOM
        saw_challenge = False
        saw_minutes = False
        for request in self.openrouter.requests:
            user = _user_text(request)
            if "most consequential disagreements" in user:
                saw_challenge = True
                self.assertEqual(request["reasoning"], {"effort": "low", "exclude": True})
                self.assertEqual(request["max_tokens"], 900 + headroom)
            elif "Write the minutes" in user:
                saw_minutes = True
                self.assertEqual(request["reasoning"], {"effort": "low", "exclude": True})
                self.assertEqual(request["max_tokens"], 4000 + headroom)
            elif (
                "Draft the agenda" in user
                or "For EACH agenda item" in user
                or "The chair asks you specifically" in user
            ):
                self.assertEqual(request["reasoning"], {"enabled": False, "exclude": True})
        self.assertTrue(saw_challenge)
        self.assertTrue(saw_minutes)
        self.assertTrue(body["meetingId"])

    def test_a_standup_keeps_reasoning_off_including_the_minutes(self) -> None:
        status, _body = self.call("/v1/admin/siutindei/board/meetings", "POST", {"mode": "standup"})
        self.assertEqual(status, 202)
        saw_minutes = False
        for request in self.openrouter.requests:
            user = _user_text(request)
            self.assertEqual(request["reasoning"], {"enabled": False, "exclude": True})
            if "Write the minutes" in user:
                saw_minutes = True
                self.assertEqual(request["max_tokens"], 4000)
        self.assertTrue(saw_minutes)

    def test_a_thinking_json_call_keeps_an_array(self) -> None:
        self.assertEqual(board_budget._json_object_text('[{"a": 1}]'), '[{"a": 1}]')
        self.assertEqual(board_budget._json_object_text('```json\n[{"a": 1}]\n```'), '[{"a": 1}]')
        self.assertEqual(board_budget._json_object_text("Let me think about the agenda."), "")
        self.assertEqual(board_budget._json_object_text('{"a": 1}'), '{"a": 1}')
        self.assertEqual(board_budget._json_object_text("[The chair weighs price against reach]"), "")
        self.assertEqual(board_budget._json_object_text('Here is the agenda.\n[{"a": 1}]'), '[{"a": 1}]')
        self.assertEqual(board_budget._json_object_text('[note] {"a": 1}'), '{"a": 1}')
