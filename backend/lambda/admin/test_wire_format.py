"""The shared wire-format cases, and the rule that HTTP tests go through the helper."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from typing import Any

import wire_format

_CASES = Path(__file__).resolve().parents[3] / "contracts" / "wire-format-cases.json"
_ADMIN = Path(__file__).resolve().parent
_ALLOWED = (
    "inbound_email_handler.lambda_handler(",
    "handler_mod.lambda_handler(",
)


class WireFormatCasesTest(unittest.TestCase):
    def test_shared_cases_round_trip(self) -> None:
        document = json.loads(_CASES.read_text(encoding="utf-8"))
        contract = document["contract"]
        self.assertEqual(len(set(contract["renames"].values())), len(contract["renames"]))
        for case in document["cases"]:
            route = case.get("route", "")
            wire = wire_format.to_wire(case["value"], contract, route)
            self.assertEqual(wire, case["wire"], case["name"])
            self.assertEqual(wire_format.from_wire(wire, contract, route), case["value"], case["name"])

    def test_subscription_status_keys_round_trip(self) -> None:
        contract = json.loads((_ADMIN / "contracts" / "wire-format.json").read_text(encoding="utf-8"))
        value = {
            "bySubscription": {"past_due": 2, "active": 1},
            "byOnboardingStep": {"photos": 1, "needs_review": 3},
            "byStage": {"listed": 4, "past_due": 1},
            "byStatus": {"drafted": 3, "past_due": 2},
        }
        wire = wire_format.to_wire(value, contract)
        self.assertEqual(wire["by_subscription"], {"past_due": 2, "active": 1})
        self.assertEqual(wire["by_onboarding_step"], {"photos": 1, "needs_review": 3})
        self.assertEqual(wire["by_stage"], {"listed": 4, "past_due": 1})
        self.assertEqual(wire["by_status"], {"drafted": 3, "past_due": 2})
        self.assertEqual(wire_format.from_wire(wire, contract), value)

    def test_per_week_channel_ids_round_trip(self) -> None:
        contract = json.loads((_ADMIN / "contracts" / "wire-format.json").read_text(encoding="utf-8"))
        value = {"perWeek": {"facebook": 4, "instagram": 4, "instagram_story": 5, "seo": 2}}
        wire = wire_format.to_wire(value, contract)
        self.assertEqual(wire, {"per_week": {"facebook": 4, "instagram": 4, "instagram_story": 5, "seo": 2}})
        self.assertEqual(wire_format.from_wire(wire, contract), value)

    def test_map_field_data_keys_are_not_camelized(self) -> None:
        contract = json.loads((_ADMIN / "contracts" / "wire-format.json").read_text(encoding="utf-8"))
        got = wire_format.from_wire(
            {"hold_overrides": {"2026-11-26": {"note_text": "a"}, "place_id_1": 1}},
            contract,
        )
        self.assertEqual(set(got["holdOverrides"]), {"2026-11-26", "place_id_1"})

    def test_camel_and_snake_are_inverses(self) -> None:
        contract: dict[str, Any] = {
            "renames": {},
            "verbatimKeys": [],
            "mapFields": {},
            "opaqueFields": [],
            "rootMaps": {},
        }
        for key in ("s3Key", "top10Items", "portfolioSize", "shareFlows"):
            wire = next(iter(wire_format.to_wire({key: 1}, contract)))
            back = next(iter(wire_format.from_wire({wire: 1}, contract)))
            self.assertEqual(back, key)

    def test_only_the_helper_calls_the_http_handler(self) -> None:
        for path in _ADMIN.glob("test_*.py"):
            if path.name == "test_wire_format.py":
                continue
            needle = "lambda" + "_handler("
            for line in path.read_text(encoding="utf-8").splitlines():
                if needle not in line:
                    continue
                if any(token in line for token in _ALLOWED):
                    continue
                self.fail(f"{path.name} calls the HTTP handler directly: {line.strip()}")
