#!/usr/bin/env python3
"""Grant the partner-key SES reads on the cloud-agent inline policy.

Adds exactly two actions on one identity, and leaves every other statement
alone:

  ses:GetEmailIdentity
  ses:PutEmailIdentityMailFromAttributes

The identity is ``security@lx-software.com``. The statement is not added to
``RetryBoardSesDkim``: that statement also allows
``ses:PutEmailIdentityDkimAttributes``, which an address identity does not use.

``check`` reads ``lxsoftware-cloud-agent-read`` on IAM user
``cursor-cloud-agent`` and exits 1 when the grant is missing. ``apply``
merges the statement in. A second ``apply`` writes nothing.

The caller needs ``iam:GetUserPolicy`` and, for ``apply``, ``iam:PutUserPolicy``
on that user. ``cursor-cloud-agent`` cannot grant itself.

Usage:
  python3 scripts/grant-partner-key-ses-read.py check
  python3 scripts/grant-partner-key-ses-read.py apply
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from fnmatch import fnmatchcase
from typing import Any

from botocore.exceptions import ClientError

USER_NAME = "cursor-cloud-agent"
POLICY_NAME = "lxsoftware-cloud-agent-read"
IDENTITY = "security@lx-software.com"
REGION = "ap-southeast-1"
SID = "ReadPartnerKeySecurityMail"
ACTIONS = (
    "ses:GetEmailIdentity",
    "ses:PutEmailIdentityMailFromAttributes",
)


def identity_arn(region: str, account: str, identity: str) -> str:
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,62}", region):
        raise ValueError(f"region {region!r} is not a region name")
    if not re.fullmatch(r"\d{12}", account):
        raise ValueError(f"account {account!r} is not a 12-digit account id")
    if "/" in identity or "*" in identity or not re.fullmatch(r"[A-Za-z0-9._+=@-]{1,128}", identity):
        raise ValueError(f"identity {identity!r} is not one SES identity name")
    return f"arn:aws:ses:{region}:{account}:identity/{identity}"


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return list(value)
    return [value]


def _error_code(exc: BaseException) -> str:
    response = getattr(exc, "response", None)
    error = response.get("Error") if isinstance(response, dict) else None
    if isinstance(error, dict):
        return str(error.get("Code") or "")
    return ""


def parse_document(raw: Any) -> dict[str, Any]:
    if isinstance(raw, str):
        parsed = json.loads(raw)
    else:
        parsed = raw
    if not isinstance(parsed, dict):
        raise ValueError("policy document is not a JSON object")
    statements = parsed.get("Statement", [])
    if isinstance(statements, dict):
        parsed = {**parsed, "Statement": [statements]}
    elif not isinstance(statements, list):
        raise ValueError("policy Statement is not a list")
    return parsed


def _action_covers(have: set[str], needed: str) -> bool:
    needed = needed.lower()
    for action in have:
        if action in {"*", needed}:
            return True
        if action.endswith("*") and needed.startswith(action[:-1]):
            return True
    return False


def _resource_covers(resources: set[str], arn: str) -> bool:
    for resource in resources:
        if resource in {"*", arn}:
            return True
        if "*" in resource and fnmatchcase(arn, resource):
            return True
    return False


def _covers(statement: dict[str, Any], arn: str) -> bool:
    if statement.get("Effect") != "Allow":
        return False
    actions = {str(item).lower() for item in _as_list(statement.get("Action"))}
    resources = {str(item) for item in _as_list(statement.get("Resource"))}
    return all(_action_covers(actions, action) for action in ACTIONS) and _resource_covers(resources, arn)


def covering_sid(document: dict[str, Any], arn: str) -> str:
    for statement in document.get("Statement") or []:
        if isinstance(statement, dict) and _covers(statement, arn):
            return str(statement.get("Sid") or "")
    return ""


def merge_grant(document: dict[str, Any], arn: str) -> tuple[dict[str, Any], bool]:
    """Return the document with the grant present, and whether it changed.

    Other statements are copied unchanged. An existing
    ``ReadPartnerKeySecurityMail`` statement gains the missing action or
    resource and keeps anything already on it.
    """
    updated = parse_document(json.loads(json.dumps(document)))
    if covering_sid(updated, arn):
        return updated, False
    statements = list(updated.get("Statement") or [])
    for statement in statements:
        if not isinstance(statement, dict) or statement.get("Sid") != SID:
            continue
        if statement.get("Effect") not in {None, "Allow"}:
            raise ValueError(f"{SID} exists with Effect {statement.get('Effect')}")
        statement["Effect"] = "Allow"
        actions = [str(item) for item in _as_list(statement.get("Action"))]
        have = {item.lower() for item in actions}
        for action in ACTIONS:
            if action.lower() not in have:
                actions.append(action)
        resources = [str(item) for item in _as_list(statement.get("Resource"))]
        if arn not in resources:
            resources.append(arn)
        statement["Action"] = actions
        statement["Resource"] = resources
        updated["Statement"] = statements
        return updated, True
    statements.append(
        {
            "Sid": SID,
            "Effect": "Allow",
            "Action": list(ACTIONS),
            "Resource": [arn],
        }
    )
    if "Version" not in updated:
        updated["Version"] = "2012-10-17"
    updated["Statement"] = statements
    return updated, True


def _load(iam: Any, user: str, policy_name: str) -> dict[str, Any]:
    try:
        found = iam.get_user_policy(UserName=user, PolicyName=policy_name)
    except ClientError as exc:
        if _error_code(exc) == "NoSuchEntity":
            raise ValueError(
                f"inline policy {policy_name} is not attached to {user}. "
                "Create it from docs/deployment/admin-website.md first."
            ) from exc
        raise
    return parse_document(found.get("PolicyDocument"))


def _report(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, indent=2))


def run(command: str, *, iam: Any, user: str, policy_name: str, arn: str) -> int:
    document = _load(iam, user, policy_name)
    merged, changed = merge_grant(document, arn)
    payload: dict[str, Any] = {
        "user": user,
        "policy": policy_name,
        "resource": arn,
        "actions": list(ACTIONS),
        "sid": SID,
        "granted": not changed,
        "changed": changed,
    }
    if changed:
        payload["statement"] = next(
            row for row in merged["Statement"] if isinstance(row, dict) and row.get("Sid") == SID
        )
    if command == "check":
        _report(payload)
        return 1 if changed else 0
    if not changed:
        payload["wrote"] = False
        _report(payload)
        return 0
    iam.put_user_policy(
        UserName=user,
        PolicyName=policy_name,
        PolicyDocument=json.dumps(merged),
    )
    payload["granted"] = True
    payload["wrote"] = True
    _report(payload)
    return 0


def main(argv: list[str] | None = None, *, iam: Any = None, account: str | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "apply"))
    parser.add_argument("--user", default=USER_NAME)
    parser.add_argument("--policy-name", default=POLICY_NAME)
    parser.add_argument("--identity", default=IDENTITY)
    parser.add_argument("--region", default=REGION)
    parser.add_argument("--account", default=account or "")
    args = parser.parse_args(argv)
    try:
        account_id = args.account.strip()
        if not account_id:
            import boto3

            account_id = str(boto3.client("sts").get_caller_identity()["Account"])
        arn = identity_arn(args.region, account_id, args.identity)
        if iam is None:
            import boto3

            iam = boto3.client("iam")
        return run(
            args.command,
            iam=iam,
            user=args.user,
            policy_name=args.policy_name,
            arn=arn,
        )
    except (ValueError, ClientError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
