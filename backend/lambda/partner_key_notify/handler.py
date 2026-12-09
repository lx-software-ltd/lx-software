"""Accept a partner-key use and forward it to the admin mailer.

Any other shape is dropped. The caller cannot name an internal admin route.
"""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Callable
from typing import Any

logger = logging.getLogger(__name__)

_KINDS = frozenset({"allowed", "write", "denied"})
_PRODUCTS = frozenset({"findingalpha", "evolvesprouts", "siutindei"})
Invoke = Callable[[str, dict[str, Any]], None]
_client: Any = None


def _text(value: object, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def _scopes(value: object) -> list[str]:
    if isinstance(value, str):
        parts = value.split(",")
    elif isinstance(value, list):
        parts = [str(item) for item in value]
    else:
        return []
    scopes: list[str] = []
    for part in parts:
        text = part.strip()
        if text:
            scopes.append(text[:80])
        if len(scopes) == 20:
            break
    return scopes


def notify_payload(event: dict[str, Any]) -> dict[str, Any] | None:
    """The admin mail event, or None when the report has no key id."""
    key_id = "".join(str(event.get("keyId") or "").split())
    if not key_id:
        return None
    product = _text(event.get("product"), 40)
    if product not in _PRODUCTS:
        logger.warning("partner_key_notify_unknown_product %s", product[:40])
        return None
    kind = str(event.get("kind") or "allowed")
    if kind not in _KINDS:
        kind = "allowed"
    source_ip = _text(event.get("sourceIp"), 80)
    user_agent = _text(event.get("userAgent"), 200)
    return {
        "internal": "public_api_key_notify",
        "kind": kind,
        "keyId": key_id[:350],
        "label": _text(event.get("label"), 200),
        "scopes": _scopes(event.get("scopes")),
        "reason": _text(event.get("reason"), 200),
        "sourceIp": source_ip,
        "path": _text(event.get("path"), 300),
        "pathClass": _text(event.get("pathClass"), 40) or "partner",
        "method": _text(event.get("method"), 16),
        "product": product,
        "requestContext": {
            "requestId": _text(event.get("requestId"), 80),
            "http": {"sourceIp": source_ip, "userAgent": user_agent},
        },
    }


def forward_partner_key_use(event: dict[str, Any], invoke: Invoke) -> bool:
    """Invoke the admin mailer with a partner-key report. False when dropped."""
    payload = notify_payload(event)
    name = os.environ.get("ADMIN_API_FUNCTION_NAME", "").strip()
    if payload is None or not name:
        return False
    invoke(name, payload)
    return True


def _lambda_client() -> Any:
    global _client
    if _client is None:
        import boto3
        from botocore.config import Config

        # standard mode counts the first call, so max_attempts 1 does not retry.
        _client = boto3.client(
            "lambda",
            config=Config(
                connect_timeout=2,
                read_timeout=2,
                retries={"max_attempts": 1, "mode": "standard"},
            ),
        )
    return _client


def _default_invoke(name: str, payload: dict[str, Any]) -> None:
    _lambda_client().invoke(
        FunctionName=name,
        InvocationType="Event",
        Payload=json.dumps(payload).encode("utf-8"),
    )


def lambda_handler(event: dict[str, Any], _context: object) -> dict[str, Any]:
    body = event if isinstance(event, dict) else {}
    try:
        forward_partner_key_use(body, _default_invoke)
    except Exception as exc:  # noqa: BLE001 — a missed forward must not retry the report
        logger.warning("partner_key_notify_forward_failed %s", str(exc)[:200])
    return {}
