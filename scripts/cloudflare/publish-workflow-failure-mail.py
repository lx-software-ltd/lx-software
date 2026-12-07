#!/usr/bin/env python3
"""Publish or check the organisation workflow-failure mail Worker.

One organisation webhook receives every workflow run. This Worker keeps a
completed run whose conclusion is failure, timed_out, or startup_failure,
whose event is not pull_request, and whose head branch is that
repository's default branch. It sends one plain-text email.

The sender is an address on siutindei.com, which already has Email
Routing. Sending to the verified destination uses that routing setup.
This script does not onboard Email Sending and does not change DNS.

The workers.dev URL is public. Preview URLs stay off. The webhook secret
is the authorisation. A GitHub redelivery sends another email.

Requires:
    CLOUDFLARE_API_TOKEN   Workers Scripts Write, Zone Read,
                           Email Routing Read, Email Routing Addresses Read
    CLOUDFLARE_ACCOUNT_ID  account that owns siutindei.com
    MAIL_FROM              one address at siutindei.com (apply)
    MAIL_TO                one verified Email Routing destination (apply)
    WEBHOOK_SECRET         at least 16 characters, no spaces (apply)

None of those values are written to git.

Usage:
  python3 scripts/cloudflare/publish-workflow-failure-mail.py check
  python3 scripts/cloudflare/publish-workflow-failure-mail.py apply

``check`` reads the Worker. ``apply`` publishes it and enables its
workers.dev route. Then, in the organisation's Settings, Webhooks:

  Payload URL     the URL this command prints
  Content type    application/json
  Secret          the WEBHOOK_SECRET from this shell
  SSL             verification stays enabled
  Events          Workflow runs only

On your personal notification settings, enable email for GitHub Actions
and choose to be notified only for failed workflows. That mail has no
branch filter. This webhook is the filter.

Disable the organisation webhook to stop the mail. Removing the Worker
after that is optional.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

SENDER_DOMAIN = "siutindei.com"
SCRIPT_NAME = "workflow-failure-mail"
WORKER_FILE = Path(__file__).resolve().parent / "workflow-failure-mail.mjs"
COMPATIBILITY_DATE = "2026-10-06"
SUBDOMAIN_BODY = {"enabled": True, "previews_enabled": False}
MIN_SECRET_LENGTH = 16
BINDING_TYPES = {
    "WEBHOOK_SECRET": "secret_text",
    "MAIL_FROM": "plain_text",
    "MAIL_TO": "plain_text",
    "EMAIL": "send_email",
}


def single_address(value: str) -> bool:
    if not isinstance(value, str) or value != value.strip():
        return False
    if any(character.isspace() for character in value) or "," in value or ";" in value:
        return False
    local, separator, domain = value.partition("@")
    if not separator or not local or "@" in domain or "." not in domain:
        return False
    return not domain.startswith(".") and not domain.endswith(".")


def on_sender_domain(value: str) -> bool:
    if not single_address(value):
        return False
    return value.partition("@")[2].casefold() == SENDER_DOMAIN


def normalize_sender(value: str) -> str:
    local, _, _domain = value.partition("@")
    return f"{local}@{SENDER_DOMAIN}"


def valid_secret(value: str) -> bool:
    return (
        isinstance(value, str)
        and len(value) >= MIN_SECRET_LENGTH
        and value == value.strip()
        and not any(character.isspace() for character in value)
    )


def validate_config(mail_from: str, mail_to: str, secret: str) -> None:
    if not on_sender_domain(mail_from):
        raise RuntimeError(f"MAIL_FROM must be one address at {SENDER_DOMAIN}")
    if not single_address(mail_to):
        raise RuntimeError("MAIL_TO must be one address")
    if not valid_secret(secret):
        raise RuntimeError(
            f"WEBHOOK_SECRET must be at least {MIN_SECRET_LENGTH} characters and must not contain spaces"
        )


def worker_bindings(secret: str, mail_from: str, mail_to: str) -> list[dict[str, Any]]:
    return [
        {"type": "secret_text", "name": "WEBHOOK_SECRET", "text": secret},
        {"type": "plain_text", "name": "MAIL_FROM", "text": mail_from},
        {"type": "plain_text", "name": "MAIL_TO", "text": mail_to},
        {
            "type": "send_email",
            "name": "EMAIL",
            "destination_address": mail_to,
            "allowed_sender_addresses": [mail_from],
        },
    ]


def summarize_bindings(bindings: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    summary: dict[str, dict[str, Any]] = {}
    for row in bindings:
        if not isinstance(row, dict):
            continue
        name = str(row.get("name") or "")
        senders = row.get("allowed_sender_addresses")
        summary[name] = {
            "type": row.get("type"),
            "restricted": bool(row.get("destination_address")) and isinstance(senders, list) and len(senders) == 1,
        }
    return summary


def bindings_are_restricted(bindings: list[dict[str, Any]]) -> bool:
    by_name = {str(row.get("name")): row for row in bindings if isinstance(row, dict)}
    for name, kind in BINDING_TYPES.items():
        if by_name.get(name, {}).get("type") != kind:
            return False
    email = by_name["EMAIL"]
    destination = email.get("destination_address")
    senders = email.get("allowed_sender_addresses")
    if not isinstance(destination, str) or not single_address(destination):
        return False
    if not isinstance(senders, list) or len(senders) != 1:
        return False
    return isinstance(senders[0], str) and on_sender_domain(senders[0])


def binding_report(bindings: list[dict[str, Any]]) -> list[str]:
    lines: list[str] = []
    for row in bindings:
        if not isinstance(row, dict):
            continue
        name = str(row.get("name") or "")
        kind = str(row.get("type") or "")
        if kind == "send_email":
            state = "restricted" if bindings_are_restricted(bindings) else "unrestricted"
            lines.append(f"{name} send_email {state}")
        elif kind == "secret_text":
            lines.append(f"{name} secret_text set")
        elif kind == "plain_text":
            lines.append(f"{name} plain_text set")
        else:
            lines.append(f"{name} {kind}")
    return lines


def destination_matches(bindings: list[dict[str, Any]], mail_to: str) -> bool:
    for row in bindings:
        if isinstance(row, dict) and row.get("name") == "EMAIL":
            return str(row.get("destination_address") or "").casefold() == mail_to.casefold()
    return False


def sender_matches(bindings: list[dict[str, Any]], mail_from: str) -> bool:
    expected = normalize_sender(mail_from) if on_sender_domain(mail_from) else mail_from
    for row in bindings:
        if isinstance(row, dict) and row.get("name") == "EMAIL":
            senders = row.get("allowed_sender_addresses") or []
            if not senders:
                return False
            return str(senders[0]).casefold() == expected.casefold()
    return False


def settings_bindings(payload: dict[str, Any]) -> list[dict[str, Any]]:
    result = payload.get("result") if isinstance(payload.get("result"), dict) else payload
    if not isinstance(result, dict):
        return []
    bindings = result.get("bindings")
    if isinstance(bindings, list):
        return [row for row in bindings if isinstance(row, dict)]
    settings = result.get("settings")
    if isinstance(settings, dict) and isinstance(settings.get("bindings"), list):
        return [row for row in settings["bindings"] if isinstance(row, dict)]
    return []


def routing_ready(result: dict[str, Any]) -> bool:
    return bool(result.get("enabled") is True and str(result.get("status") or "") == "ready")


def verified_email(rows: list[dict[str, Any]], mail_to: str) -> str | None:
    wanted = mail_to.casefold()
    for row in rows:
        email = str(row.get("email") or "")
        if email.casefold() == wanted and row.get("verified"):
            return email
    return None


def worker_url(subdomain: str) -> str:
    return f"https://{SCRIPT_NAME}.{subdomain}.workers.dev"


def operator_steps(url: str) -> str:
    return "\n".join(
        [
            f"Worker URL: {url}",
            "Organisation webhook: Settings, Webhooks, Add webhook.",
            "Payload URL is the worker URL. Content type is application/json.",
            "Secret is WEBHOOK_SECRET from this shell. It stays out of git.",
            "SSL verification stays enabled. Events: Workflow runs only.",
            "Personal notifications: enable Actions email, and notify only for failed workflows.",
            "That setting has no branch filter. This webhook is the filter.",
            "Disable the organisation webhook to stop the mail.",
        ]
    )


def redact(text: str, values: list[str]) -> str:
    for value in sorted((item for item in values if len(item) >= 8), key=len, reverse=True):
        text = text.replace(value, "[redacted]")
    return text


def secret_values() -> list[str]:
    names = ("CLOUDFLARE_API_TOKEN", "WEBHOOK_SECRET", "MAIL_FROM", "MAIL_TO")
    return [os.environ[name] for name in names if os.environ.get(name)]


def _cf_request(
    method: str,
    path: str,
    token: str,
    payload: dict[str, Any] | None = None,
    *,
    raw: bytes | None = None,
    content_type: str | None = None,
) -> dict[str, Any]:
    data = raw
    headers = {"Authorization": f"Bearer {token}"}
    if raw is None and payload is not None:
        data = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    elif content_type:
        headers["Content-Type"] = content_type
    request = urllib.request.Request(
        f"https://api.cloudflare.com/client/v4{path}",
        data=data,
        method=method,
        headers=headers,
    )
    try:
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        with urllib.request.urlopen(request, timeout=30) as response:  # nosec B310
            return json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        body = exc.read().decode()[:800]
        raise RuntimeError(f"Cloudflare {method} {path} failed: {exc.code} {body}") from exc


def _multipart(fields: list[tuple[str, str, bytes, str]]) -> tuple[bytes, str]:
    boundary = "----workflowfailuremail"
    chunks: list[bytes] = []
    for name, filename, body, ctype in fields:
        chunks.append(f"--{boundary}\r\n".encode())
        disposition = f'Content-Disposition: form-data; name="{name}"'
        if filename:
            disposition += f'; filename="{filename}"'
        chunks.append(f"{disposition}\r\nContent-Type: {ctype}\r\n\r\n".encode())
        chunks.append(body)
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode())
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def cloudflare_auth() -> tuple[str, str]:
    token = os.environ.get("CLOUDFLARE_API_TOKEN") or ""
    account_id = os.environ.get("CLOUDFLARE_ACCOUNT_ID") or ""
    if not token or not account_id:
        raise RuntimeError("CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID are required")
    return token, account_id


def resolve_zone_id(token: str, zone_name: str) -> str:
    query = urllib.parse.urlencode({"name": zone_name})
    data = _cf_request("GET", f"/zones?{query}", token)
    zones = data.get("result") or []
    if not zones:
        raise RuntimeError(f"Cloudflare zone {zone_name} not found")
    return str(zones[0]["id"])


def list_destinations(token: str, account_id: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for page in range(1, 21):
        query = urllib.parse.urlencode({"per_page": "50", "page": str(page)})
        data = _cf_request("GET", f"/accounts/{account_id}/email/routing/addresses?{query}", token)
        batch = [row for row in (data.get("result") or []) if isinstance(row, dict)]
        rows.extend(batch)
        info = data.get("result_info") or {}
        total_pages = int(info.get("total_pages") or 1)
        if page >= total_pages or not batch:
            return rows
    return rows


def read_settings(token: str, account_id: str) -> list[dict[str, Any]]:
    path = f"/accounts/{account_id}/workers/scripts/{SCRIPT_NAME}/settings"
    try:
        data = _cf_request("GET", path, token)
    except RuntimeError as exc:
        if "failed: 404" in str(exc):
            return []
        raise
    return settings_bindings(data)


def workers_subdomain(token: str, account_id: str) -> str:
    data = _cf_request("GET", f"/accounts/{account_id}/workers/subdomain", token)
    result = data.get("result") or {}
    name = str(result.get("subdomain") or "") if isinstance(result, dict) else ""
    if not name:
        raise RuntimeError("This account has no workers.dev subdomain")
    return name


def subdomain_status(payload: dict[str, Any]) -> tuple[str, bool | None]:
    result = payload.get("result") if isinstance(payload.get("result"), dict) else payload
    if not isinstance(result, dict) or "enabled" not in result:
        return "unread", None
    enabled = "enabled" if result.get("enabled") else "disabled"
    previews = result.get("previews_enabled")
    return enabled, previews if isinstance(previews, bool) else None


def script_subdomain_status(token: str, account_id: str) -> tuple[str, bool | None]:
    path = f"/accounts/{account_id}/workers/scripts/{SCRIPT_NAME}/subdomain"
    try:
        data = _cf_request("GET", path, token)
    except RuntimeError as exc:
        if "failed: 404" in str(exc):
            return "unread", None
        raise
    return subdomain_status(data)


def put_worker(token: str, account_id: str, bindings: list[dict[str, Any]]) -> None:
    source = WORKER_FILE.read_bytes()
    metadata = {
        "main_module": WORKER_FILE.name,
        "compatibility_date": COMPATIBILITY_DATE,
        "observability": {"enabled": True},
        "bindings": bindings,
    }
    raw, content_type = _multipart(
        [
            ("metadata", "", json.dumps(metadata).encode(), "application/json"),
            (WORKER_FILE.name, WORKER_FILE.name, source, "application/javascript+module"),
        ]
    )
    _cf_request(
        "PUT",
        f"/accounts/{account_id}/workers/scripts/{SCRIPT_NAME}",
        token,
        raw=raw,
        content_type=content_type,
    )


def enable_subdomain(token: str, account_id: str) -> None:
    _cf_request(
        "POST",
        f"/accounts/{account_id}/workers/scripts/{SCRIPT_NAME}/subdomain",
        token,
        SUBDOMAIN_BODY,
    )


def check() -> int:
    token, account_id = cloudflare_auth()
    bindings = read_settings(token, account_id)
    if not bindings:
        print(f"worker {SCRIPT_NAME} is not published")
        return 1
    for line in binding_report(bindings):
        print(line)
    problems = 0 if bindings_are_restricted(bindings) else 1
    print(f"bindings {'restricted' if problems == 0 else 'missing or unrestricted'}")
    mail_to = os.environ.get("MAIL_TO") or ""
    mail_from = os.environ.get("MAIL_FROM") or ""
    if mail_to:
        matched = destination_matches(bindings, mail_to)
        print(
            "MAIL_TO matches the binding destination" if matched else "MAIL_TO does not match the binding destination"
        )
        problems += 0 if matched else 1
    if mail_from:
        matched = sender_matches(bindings, mail_from)
        print("MAIL_FROM matches the binding sender" if matched else "MAIL_FROM does not match the binding sender")
        problems += 0 if matched else 1
    enabled, previews = script_subdomain_status(token, account_id)
    print(f"workers.dev {enabled}")
    if enabled != "enabled":
        problems += 1
    if previews is True:
        print("workers.dev previews are enabled")
        problems += 1
    print(f"url {worker_url(workers_subdomain(token, account_id))}")
    return 1 if problems else 0


def apply() -> int:
    token, account_id = cloudflare_auth()
    mail_from = os.environ.get("MAIL_FROM") or ""
    mail_to = os.environ.get("MAIL_TO") or ""
    secret = os.environ.get("WEBHOOK_SECRET") or ""
    validate_config(mail_from, mail_to, secret)
    zone = resolve_zone_id(token, SENDER_DOMAIN)
    routing = _cf_request("GET", f"/zones/{zone}/email/routing", token).get("result") or {}
    if not isinstance(routing, dict) or not routing_ready(routing):
        raise RuntimeError(f"{SENDER_DOMAIN} Email Routing is not ready")
    stored = verified_email(list_destinations(token, account_id), mail_to)
    if not stored:
        raise RuntimeError("MAIL_TO is not a verified Email Routing destination")
    put_worker(token, account_id, worker_bindings(secret, normalize_sender(mail_from), stored))
    enable_subdomain(token, account_id)
    print(operator_steps(worker_url(workers_subdomain(token, account_id))))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("check", "apply"))
    args = parser.parse_args(argv)
    try:
        if args.command == "check":
            return check()
        return apply()
    except RuntimeError as exc:
        print(redact(str(exc), secret_values()), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
