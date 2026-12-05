"""Earlier tool results stay in the next step's frame."""

from __future__ import annotations

import unittest

import board_personas


class ToolDigestTests(unittest.TestCase):
    def test_frame_keeps_recent_tool_results_and_skips_notes(self) -> None:
        frame = board_personas.render_task_frame(
            {"brief": "Describe the hall", "budgetUsd": 1, "usage": {}, "step": 1, "deliverableType": "markdown"},
            "",
            tool_calls=[
                {"op": "research_fetch_page", "callId": "abcd1234extra", "summary": "got the page"},
                {"op": "task_note", "callId": "note1", "summary": "scratch"},
                {"op": "task_finish", "callId": "done1", "summary": "finished"},
            ],
        )
        self.assertIn("Tool results kept from earlier steps:", frame)
        self.assertIn("- research_fetch_page abcd1234: got the page", frame)
        self.assertNotIn("- task_note", frame)
        self.assertNotIn("- task_finish", frame)
        self.assertLess(frame.index("Tool results"), frame.index("Scratchpad:"))
