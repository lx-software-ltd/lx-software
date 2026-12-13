"""D7: prompts carry the voice rules, and a memo over the limit fails."""

from __future__ import annotations

import unittest

import board_personas
import board_voice
from test_board import BoardTestCase


class VoiceTests(unittest.TestCase):
    def test_a_member_prompt_opens_with_a_verdict_and_accepts_agree(self) -> None:
        prompt = board_personas.render_system_prompt(
            {
                "id": "cmo",
                "displayName": "Growth",
                "title": "Chief marketing officer",
                "shortName": "Growth",
                "vision": "v",
                "mission": "m",
                "mandate": "n",
            },
            {},
            meeting_role=board_voice.MEETING_ROLE_MEMBER,
        )
        self.assertIn("Open with your verdict in one sentence.", prompt)
        self.assertIn('write "agree" and nothing more', prompt)
        self.assertIn("The scoreboard is the test.", prompt)
        self.assertNotIn("Be concrete, candid and brief", prompt)
        self.assertIn("No hedging, no praise", prompt)

    def test_the_chair_owns_the_scoreboard_and_the_minute_cap(self) -> None:
        prompt = board_personas.render_system_prompt(
            {
                "id": "ceo",
                "displayName": "Chair",
                "title": "Chief executive",
                "shortName": "Chair",
                "vision": "v",
                "mission": "m",
                "mandate": "n",
            },
            {},
            meeting_role=board_voice.MEETING_ROLE_CHAIR,
        )
        self.assertIn("You own the scoreboard and the strategy.", prompt)
        self.assertIn("600 minutes a week", prompt)
        self.assertIn('write "Decided"', prompt)

    def test_a_challenger_is_capped_at_eighty_words(self) -> None:
        self.assertIn("At most 80 words", board_voice.CHALLENGER)
        self.assertFalse(board_voice.over_limit("agree", board_voice.CHALLENGE_MAX_WORDS))
        self.assertTrue(board_voice.over_limit("word " * 81, board_voice.CHALLENGE_MAX_WORDS))

    def test_a_memo_over_two_hundred_and_fifty_words_fails(self) -> None:
        self.assertFalse(board_voice.over_limit("word " * 250, board_voice.MEMO_MAX_WORDS))
        self.assertTrue(board_voice.over_limit("word " * 251, board_voice.MEMO_MAX_WORDS))
        self.assertTrue(board_voice.over_limit("x " * 251, board_voice.MEMO_MAX_WORDS))


class SeatVoiceTests(BoardTestCase):
    def test_a_seat_prompt_carries_the_same_rules(self) -> None:
        prompt = board_personas.render_seat_prompt(
            {"id": "growth-1", "displayName": "Growth operator", "title": "Growth", "brief": "Draft the note."},
            {"displayName": "Chair", "title": "Chief executive"},
            {},
            [],
        )
        self.assertIn("Open with your verdict in one sentence.", prompt)
        self.assertIn("Never invent facts", prompt)


if __name__ == "__main__":
    unittest.main()
