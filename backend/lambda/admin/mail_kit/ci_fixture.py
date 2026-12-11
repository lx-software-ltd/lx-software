"""The CI notice the Worker must match.

The Worker has its own renderer. This module renders the same inputs
with the kit so a shared fixture can pin the two.
"""

from __future__ import annotations

from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from typing import Any

from mail_kit.build import build_mail, mime_bytes
from mail_kit.model import Action, Block, Delivery, Facts, Headline, Message, Severity, Template
from mail_kit.subjects import internal_subject

SENT = datetime(2026, 12, 11, 0, 43, tzinfo=timezone.utc)
_RUN = "https://github.com/lx-software-ltd/example/actions/runs/15"


def cases() -> list[dict[str, Any]]:
    facts = [
        ["Repository", "lx-software-ltd/example"],
        ["Workflow", "Test"],
        ["Conclusion", "failure"],
        ["Branch", "main"],
        ["Event", "push"],
        ["Commit", "0123456789abcdef0123456789abcdef01234567"],
        ["Actor", "octocat"],
        ["Attempt", "2"],
    ]
    failure = _case(
        catalogue_id="lx.ci.workflow-failed",
        severity="failure",
        happened="Test failed in lx-software-ltd/example",
        headline="Test failed on the default branch.",
        facts=facts,
        job_id="15",
        message_id="<ci-15@lx-software.com>",
    )
    recovered_facts = [row[:] for row in facts]
    recovered_facts[2] = ["Conclusion", "success"]
    recovered_facts.append(["Status", "recovered"])
    escaped = _case(
        catalogue_id="lx.ci.workflow-failed",
        severity="failure",
        happened=("a" * 99) + "😀" + "tail",
        headline="A <name> failed on O'Hara's branch.",
        facts=[["Workflow", "Tom's <run>\nsecond"]],
        job_id="16",
        message_id="<ci-16@lx-software.com>",
    )
    recovered = _case(
        catalogue_id="lx.ci.workflow-recovered",
        severity="recovered",
        happened="Test recovered in lx-software-ltd/example",
        headline="Test recovered on the default branch.",
        facts=recovered_facts,
        job_id="15",
        message_id="<ci-15-recovered@lx-software.com>",
    )
    return [failure, recovered, escaped]


def render_case(case: dict[str, Any]) -> dict[str, Any]:
    severity = {"failure": Severity.FAILURE, "recovered": Severity.RECOVERED}[case["severity"]]
    blocks: list[Block] = [
        Headline(case["headline"]),
        Facts(rows=tuple((str(label), str(value)) for label, value in case["facts"])),
    ]
    action = case.get("action") or {}
    if action.get("url"):
        blocks.append(Action(action["label"], action["url"]))
    message = Message(
        catalogue_id=case["catalogueId"],
        template=Template.NOTICE,
        brand="lx-software",
        blocks=tuple(blocks),
        subject=internal_subject("LX Software", "CI", case["happened"]),
        severity=severity,
        area="CI",
        job_id=case["jobId"],
        sent_at=SENT,
    )
    delivery = Delivery(
        from_address=case["fromAddress"],
        from_name=case["fromName"],
        to=(case["to"],),
        environment=case["environment"],
        message_id=case["messageId"],
    )
    built = build_mail(message, delivery)
    parsed = BytesParser(policy=policy.default).parsebytes(mime_bytes(built))
    return {
        "subject": built.subject,
        "text": built.text,
        "html": built.html,
        "headers": {
            "From": str(parsed["From"]),
            "X-LX-Mail": str(parsed["X-LX-Mail"]),
            "Auto-Submitted": str(parsed["Auto-Submitted"]),
        },
    }


def _case(
    *,
    catalogue_id: str,
    severity: str,
    happened: str,
    headline: str,
    facts: list[list[str]],
    job_id: str,
    message_id: str,
) -> dict[str, Any]:
    return {
        "catalogueId": catalogue_id,
        "severity": severity,
        "happened": happened,
        "headline": headline,
        "facts": facts,
        "action": {"label": "Run", "url": _RUN},
        "jobId": job_id,
        "environment": "production",
        "sentAt": SENT.isoformat(),
        "fromAddress": "ci@lx-software.com",
        "fromName": "LX Software CI",
        "messageId": message_id,
        "to": "owner@example.com",
    }
