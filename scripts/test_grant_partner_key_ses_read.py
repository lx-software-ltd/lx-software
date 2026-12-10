#!/usr/bin/env python3
"""The partner-key grant adds two actions and leaves the rest of the policy."""

from __future__ import annotations

import importlib.util
import json
import unittest
from pathlib import Path
from typing import Any

from botocore.exceptions import ClientError

SCRIPT = Path(__file__).resolve().parent / "grant-partner-key-ses-read.py"
ACCOUNT = "123456789012"
ARN = f"arn:aws:ses:ap-southeast-1:{ACCOUNT}:identity/security@lx-software.com"


def _load():
    spec = importlib.util.spec_from_file_location("grant_partner_key_ses_read", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _policy() -> dict[str, Any]:
    return {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Sid": "ReadBoardSesIdentities",
                "Effect": "Allow",
                "Action": ["ses:GetEmailIdentity"],
                "Resource": [
                    "arn:aws:ses:ap-southeast-1:123456789012:identity/siutindei.com",
                    "arn:aws:ses:ap-southeast-1:123456789012:identity/partners.siutindei.com",
                ],
            },
            {
                "Sid": "RetryBoardSesDkim",
                "Effect": "Allow",
                "Action": [
                    "ses:PutEmailIdentityDkimAttributes",
                    "ses:PutEmailIdentityMailFromAttributes",
                ],
                "Resource": [
                    "arn:aws:ses:ap-southeast-1:123456789012:identity/siutindei.com",
                    "arn:aws:ses:ap-southeast-1:123456789012:identity/partners.siutindei.com",
                ],
            },
        ],
    }


class FakeIAM:
    def __init__(self, document: dict[str, Any] | None, *, missing: bool = False) -> None:
        self.document = document
        self.missing = missing
        self.puts: list[dict[str, Any]] = []

    def get_user_policy(self, **kwargs: Any) -> dict[str, Any]:
        self.read = kwargs
        if self.missing:
            raise ClientError({"Error": {"Code": "NoSuchEntity", "Message": "missing"}}, "GetUserPolicy")
        return {"PolicyDocument": json.loads(json.dumps(self.document))}

    def put_user_policy(self, **kwargs: Any) -> None:
        self.puts.append(kwargs)
        self.document = json.loads(kwargs["PolicyDocument"])


class GrantPartnerKeySesReadTests(unittest.TestCase):
    def setUp(self) -> None:
        self.mod = _load()

    def test_merge_appends_one_statement(self) -> None:
        merged, changed = self.mod.merge_grant(_policy(), ARN)
        self.assertTrue(changed)
        statements = merged["Statement"]
        self.assertEqual(
            [row["Sid"] for row in statements],
            [
                "ReadBoardSesIdentities",
                "RetryBoardSesDkim",
                "ReadPartnerKeySecurityMail",
            ],
        )
        added = statements[-1]
        self.assertEqual(
            added["Action"],
            ["ses:GetEmailIdentity", "ses:PutEmailIdentityMailFromAttributes"],
        )
        self.assertEqual(added["Resource"], [ARN])
        self.assertEqual(statements[1]["Resource"], _policy()["Statement"][1]["Resource"])
        self.assertNotIn("security@lx-software.com", json.dumps(statements[1]))

    def test_second_merge_changes_nothing(self) -> None:
        once, _changed = self.mod.merge_grant(_policy(), ARN)
        twice, changed = self.mod.merge_grant(once, ARN)
        self.assertFalse(changed)
        self.assertEqual(twice, once)

    def test_existing_sid_gains_the_missing_action_only(self) -> None:
        document = _policy()
        document["Statement"].append(
            {
                "Sid": "ReadPartnerKeySecurityMail",
                "Effect": "Allow",
                "Action": ["ses:GetEmailIdentity"],
                "Resource": [ARN],
            }
        )
        merged, changed = self.mod.merge_grant(document, ARN)
        self.assertTrue(changed)
        added = merged["Statement"][-1]
        self.assertEqual(
            added["Action"],
            ["ses:GetEmailIdentity", "ses:PutEmailIdentityMailFromAttributes"],
        )
        self.assertEqual(len(merged["Statement"]), 3)

    def test_wildcard_statement_already_covers_the_grant(self) -> None:
        document = _policy()
        document["Statement"].append(
            {
                "Sid": "SesAdmin",
                "Effect": "Allow",
                "Action": "ses:*",
                "Resource": f"arn:aws:ses:ap-southeast-1:{ACCOUNT}:identity/*",
            }
        )
        _merged, changed = self.mod.merge_grant(document, ARN)
        self.assertFalse(changed)

    def test_check_missing_does_not_write(self) -> None:
        iam = FakeIAM(_policy())
        code = self.mod.main(["check", "--account", ACCOUNT], iam=iam)
        self.assertEqual(code, 1)
        self.assertEqual(iam.puts, [])

    def test_apply_writes_once(self) -> None:
        iam = FakeIAM(_policy())
        code = self.mod.main(["apply", "--account", ACCOUNT], iam=iam)
        self.assertEqual(code, 0)
        self.assertEqual(len(iam.puts), 1)
        written = json.loads(iam.puts[0]["PolicyDocument"])
        self.assertEqual(written["Statement"][-1]["Sid"], "ReadPartnerKeySecurityMail")
        self.assertEqual(iam.puts[0]["UserName"], "cursor-cloud-agent")
        self.assertEqual(iam.puts[0]["PolicyName"], "lxsoftware-cloud-agent-read")
        again = self.mod.main(["apply", "--account", ACCOUNT], iam=iam)
        self.assertEqual(again, 0)
        self.assertEqual(len(iam.puts), 1)

    def test_missing_policy_does_not_create_one(self) -> None:
        iam = FakeIAM(None, missing=True)
        code = self.mod.main(["apply", "--account", ACCOUNT], iam=iam)
        self.assertEqual(code, 1)
        self.assertEqual(iam.puts, [])

    def test_identity_arn_rejects_a_wildcard(self) -> None:
        with self.assertRaises(ValueError):
            self.mod.identity_arn("ap-southeast-1", ACCOUNT, "*")


if __name__ == "__main__":
    unittest.main()
