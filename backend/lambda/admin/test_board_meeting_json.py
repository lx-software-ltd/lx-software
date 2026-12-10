"""Chair reply reading: misnamed lists, blank agendas, and one shared timeout."""

from __future__ import annotations

import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import board_budget
import board_meeting
import board_meeting_json
import board_store
from openrouter_client import OpenRouterError


def _done(text: str, finish_reason: str = "stop") -> SimpleNamespace:
    return SimpleNamespace(
        text=text,
        finish_reason=finish_reason,
        usage={"promptTokens": 1, "completionTokens": 1, "totalTokens": 2, "cost": 0.0},
    )


_CUT = '[ {\n  "headline": "Day 8 post-launch: batch-one emails unconfirmed, three founder answers needed this w'


_ITEM = {"title": "Launch date", "question": "When do we go live?", "whyNow": "Runway."}
_OTHER = {"title": "Pricing", "question": "What take rate?", "whyNow": "Revenue."}


class ChairReplyTests(unittest.TestCase):
    def test_a_single_misnamed_list_is_the_agenda(self) -> None:
        data = board_meeting_json.as_object(json.dumps({"agenda": [_ITEM]}), list_key="items")
        self.assertEqual(data, {"items": [_ITEM]})

    def test_two_agenda_lists_are_not_guessed(self) -> None:
        text = json.dumps({"agenda": [_ITEM], "topics": [_OTHER]})
        self.assertIsNone(board_meeting_json.as_object(text, list_key="items"))

    def test_blank_agenda_fields_are_not_an_agenda(self) -> None:
        text = json.dumps({"items": [{"title": "", "question": "", "whyNow": ""}]})
        self.assertIsNone(board_meeting_json.as_object(text, list_key="items"))

    def test_an_empty_agenda_array_is_not_an_agenda(self) -> None:
        self.assertIsNone(board_meeting_json.as_object("[]", list_key="items"))
        self.assertIsNone(board_meeting_json.as_object('{"items": []}', list_key="items"))

    def test_an_empty_conflict_list_is_kept(self) -> None:
        self.assertEqual(board_meeting_json.as_object("[]", list_key="conflicts"), {"conflicts": []})
        self.assertEqual(
            board_meeting_json.as_object('{"conflicts": []}', list_key="conflicts"),
            {"conflicts": []},
        )

    def test_a_preface_before_an_array_is_read(self) -> None:
        text = "Here is the agenda.\n" + json.dumps([_ITEM])
        self.assertEqual(board_meeting_json.as_object(text, list_key="items"), {"items": [_ITEM]})

    def test_a_misnamed_conflict_list_is_read(self) -> None:
        row = {"topic": "Beta scope", "summary": "CTO and CPO disagree.", "askedOf": ["cto"], "question": "Minimum?"}
        data = board_meeting_json.as_object(json.dumps({"disagreements": [row]}), list_key="conflicts")
        self.assertEqual(data, {"conflicts": [row]})

    def test_the_retry_prompt_describes_the_fields(self) -> None:
        prompt = board_meeting_json.retry_prompt('{"agenda": []}', list_key="items")
        self.assertNotIn('""', prompt)
        self.assertIn("exact question", prompt)
        self.assertIn("why this is today", prompt)
        self.assertIn("Do not copy the field descriptions", prompt)

    def test_an_empty_agenda_is_asked_once_with_the_time_left(self) -> None:
        now = {"t": 10.0}
        seen: list[float | None] = []
        prompts: list[str] = []

        def call(*, messages, timeout=None, **kwargs):  # noqa: ARG001
            seen.append(timeout)
            prompts.append(str(messages[-1]["content"]) if messages else "")
            if len(seen) == 1:
                now["t"] = 40.0
                return _done("[]")
            return _done(json.dumps({"items": [_ITEM]}))

        with patch("board_meeting_json.time.monotonic", side_effect=lambda: now["t"]):
            data, _completion = board_meeting_json.read_phase(
                call, [{"role": "user", "content": "Draft"}], list_key="items", phase_seconds=100, tag="agenda"
            )
        self.assertIsNone(seen[0])
        self.assertEqual(seen[1], 70.0)
        self.assertEqual(data["items"][0]["title"], "Launch date")
        self.assertIn("exact question", prompts[1])
        self.assertNotIn('""', prompts[1])

    def test_no_time_left_does_not_ask_again(self) -> None:
        calls = {"n": 0}

        def call(*, messages, **kwargs):  # noqa: ARG001
            calls["n"] += 1
            return _done("[]")

        with patch("board_meeting_json.time.monotonic", side_effect=[0.0, 99.5]):
            with self.assertRaises(OpenRouterError) as caught:
                board_meeting_json.read_phase(call, [], list_key="items", phase_seconds=100, tag="agenda")
        self.assertEqual(calls["n"], 1)
        self.assertIn("No time left", str(caught.exception))
        self.assertIn("[]", str(caught.exception))

    def test_prose_that_stays_prose_keeps_the_reply(self) -> None:
        prose = "I would rather discuss pricing in prose."

        def call(*, messages, **kwargs):  # noqa: ARG001
            return _done(prose)

        with self.assertRaises(OpenRouterError) as caught:
            board_meeting_json.read_phase(call, [], list_key="items", phase_seconds=100, tag="agenda")
        message = str(caught.exception)
        self.assertIn("not valid JSON", message)
        self.assertIn("pricing", message)
        self.assertNotIn("not an object", message)

    def test_a_json_string_is_named_as_a_non_object(self) -> None:
        def call(*, messages, **kwargs):  # noqa: ARG001
            return _done('"just a sentence"')

        with self.assertRaises(OpenRouterError) as caught:
            board_meeting_json.read_phase(call, [], list_key="items", phase_seconds=100, tag="agenda")
        message = str(caught.exception)
        self.assertIn("not an object", message)
        self.assertIn("just a sentence", message)
        self.assertNotIn("not valid JSON", message)

    def test_a_minutes_array_is_named_as_an_array(self) -> None:
        reply = '[{"headline": "not an object"}, {"headline": "a second one"}]'

        def call(*, messages, **kwargs):  # noqa: ARG001
            return _done(reply)

        with self.assertRaises(OpenRouterError) as caught:
            board_meeting_json.read_phase(call, [], list_key=None, phase_seconds=100, tag="minutes")
        message = str(caught.exception)
        self.assertIn("not an object", message)
        self.assertIn("headline", message)

    def test_a_cut_off_reply_is_asked_again_with_a_larger_limit(self) -> None:
        seen: list[dict] = []

        def call(*, messages, **kwargs):
            seen.append({"messages": messages, **kwargs})
            if len(seen) == 1:
                return _done(_CUT, "length")
            return _done('{"headline": "Ship the beta."}')

        data, _completion = board_meeting_json.read_phase(
            call, [{"role": "user", "content": "Write the minutes"}], list_key=None, max_tokens=2200, tag="minutes"
        )
        self.assertEqual(data["headline"], "Ship the beta.")
        self.assertEqual(seen[0]["max_tokens"], 2200)
        self.assertEqual(seen[1]["max_tokens"], board_budget.CUT_OFF_RETRY_TOKENS)
        prompt = seen[1]["messages"][-1]["content"]
        self.assertIn("cut off", prompt)
        self.assertIn("compact", prompt)

    def test_a_cut_off_retry_does_not_lower_a_larger_limit(self) -> None:
        seen: list[int] = []

        def call(*, messages, max_tokens, **kwargs):  # noqa: ARG001
            seen.append(max_tokens)
            return _done(_CUT, "length") if len(seen) == 1 else _done('{"headline": "ok"}')

        board_meeting_json.read_phase(call, [], list_key=None, max_tokens=8000, tag="minutes")
        self.assertEqual(seen, [8000, 8000])

    def test_a_reply_that_stays_cut_off_says_so(self) -> None:
        def call(*, messages, **kwargs):  # noqa: ARG001
            return _done(_CUT, "length")

        with self.assertRaises(OpenRouterError) as caught:
            board_meeting_json.read_phase(call, [], list_key=None, max_tokens=2200, tag="minutes")
        message = str(caught.exception)
        self.assertIn("cut off at the token limit", message)
        self.assertIn("Day 8", message)

    def test_an_invalid_reply_that_fits_keeps_its_limit(self) -> None:
        seen: list[int] = []

        def call(*, messages, max_tokens, **kwargs):  # noqa: ARG001
            seen.append(max_tokens)
            return _done("not json") if len(seen) == 1 else _done('{"headline": "ok"}')

        board_meeting_json.read_phase(call, [], list_key=None, max_tokens=2200, tag="minutes")
        self.assertEqual(seen, [2200, 2200])

    def test_a_minutes_array_of_one_object_is_that_object(self) -> None:
        self.assertEqual(
            board_meeting_json.as_object('[{"headline": "Ship it."}]', list_key=None), {"headline": "Ship it."}
        )
        self.assertIsNone(board_meeting_json.as_object('[{"headline": "a"}, {"headline": "b"}]', list_key=None))

    def test_two_lists_are_asked_once(self) -> None:
        seen: list[str] = []

        def call(*, messages, **kwargs):  # noqa: ARG001
            seen.append(str(messages[-1]["content"]) if messages else "")
            if len(seen) == 1:
                return _done(json.dumps({"agenda": [_ITEM], "topics": [_OTHER]}))
            return _done(json.dumps({"items": [_ITEM]}))

        data, _completion = board_meeting_json.read_phase(
            call, [{"role": "user", "content": "Draft"}], list_key="items"
        )
        self.assertEqual(len(seen), 2)
        self.assertIn("more than one", seen[1])
        self.assertEqual(data["items"], [_ITEM])

    def test_a_retry_timeout_is_the_wall_clock_and_the_first_call_is_not(self) -> None:
        with (
            patch.object(board_store, "load_settings", return_value={}),
            patch.object(board_budget, "board_completion", return_value=_done("{}")) as completion,
        ):
            doc = {"mode": "standup", "models": {"standup": "test/model"}}
            board_meeting._call(None, doc, messages=[], json_mode=True, max_tokens=10, tag="t", timeout=40.5)
            retried = completion.call_args.kwargs
            board_meeting._call(None, doc, messages=[], json_mode=True, max_tokens=10, tag="t")
            first = completion.call_args.kwargs
        self.assertEqual(retried["timeout"], 40)
        self.assertEqual(retried["wall_clock_seconds"], 40.5)
        self.assertEqual(first["timeout"], 100)
        self.assertIsNone(first["wall_clock_seconds"])
