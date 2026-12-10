#!/usr/bin/env python3
"""Sync SES Easy DKIM + MAIL FROM records into Cloudflare and retry verification.

Amazon SES leaves Easy DKIM in FAILED after ~72 hours if the three CNAME
targets are missing *or* if the identity was retried with new tokens while
Cloudflare still has the old ones. FAILED does not self-heal: you must
republish the current tokens and ask SES to check again.

An address identity has no DKIM tokens. Pass that identity as --domain
(security@lx-software.com) and the script publishes only the MAIL FROM
MX and SPF records from MailFromAttributes. --retry then skips
PutEmailIdentityDkimAttributes. The script replaces an existing Cloudflare
record of the same name and type, so confirm the MAIL FROM host is unused
before the first run.

Requires:
  AWS credentials with ses:GetEmailIdentity (and, for --retry,
  ses:PutEmailIdentityDkimAttributes + ses:PutEmailIdentityMailFromAttributes)
  CLOUDFLARE_API_TOKEN with Zone.DNS edit on the parent zone

Usage:
  python3 scripts/sync-ses-sending-dns.py --domain partners.siutindei.com
  python3 scripts/sync-ses-sending-dns.py --domain partners.siutindei.com --retry
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

DEFAULT_REGION = "ap-southeast-1"
DEFAULT_ZONE = "siutindei.com"


def dkim_parent_domain(domain: str) -> str:
    """Easy DKIM CNAMEs belong on the domain, even when the identity is an address."""
    text = domain.strip()
    if "@" in text:
        return text.split("@", 1)[1]
    return text


def has_dkim_tokens(identity: dict[str, Any]) -> bool:
    dkim = identity.get("DkimAttributes")
    tokens = dkim.get("Tokens") if isinstance(dkim, dict) else None
    if not isinstance(tokens, list):
        return False
    return any(str(tok or "").strip() for tok in tokens)


def mail_from_host(identity: dict[str, Any], domain: str) -> str:
    mail_from = identity.get("MailFromAttributes")
    attrs = mail_from if isinstance(mail_from, dict) else {}
    host = str(attrs.get("MailFromDomain") or "").strip()
    if host:
        return host
    # An address identity has no default MAIL FROM host. mail.<address> is not a name.
    if "@" in domain:
        return ""
    return f"mail.{domain}"


def dkim_records(identity: dict[str, Any], domain: str) -> list[dict[str, str]]:
    dkim = _g if isinstance(_g := identity.get("DkimAttributes"), dict) else {}
    tokens = _g if isinstance(_g := dkim.get("Tokens"), list) else []
    parent = dkim_parent_domain(domain)
    out: list[dict[str, str]] = []
    for tok in tokens:
        token = str(tok or "").strip()
        if not token:
            continue
        out.append(
            {
                "type": "CNAME",
                "name": f"{token}._domainkey.{parent}",
                "content": f"{token}.dkim.amazonses.com",
                "comment": f"SES Easy DKIM for {parent}",
            }
        )
    return out


def mail_from_records(identity: dict[str, Any], domain: str, region: str) -> list[dict[str, Any]]:
    host = mail_from_host(identity, domain)
    if not host:
        return []
    return [
        {
            "type": "MX",
            "name": host,
            "content": f"feedback-smtp.{region}.amazonses.com",
            "priority": 10,
            "comment": f"SES custom MAIL FROM for {domain}",
        },
        {
            "type": "TXT",
            "name": host,
            "content": "v=spf1 include:amazonses.com ~all",
            "comment": f"SES custom MAIL FROM SPF for {domain}",
        },
    ]


def desired_records(identity: dict[str, Any], domain: str, region: str) -> list[dict[str, Any]]:
    return [*dkim_records(identity, domain), *mail_from_records(identity, domain, region)]


def _cf_request(method: str, path: str, token: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(
        f"https://api.cloudflare.com/client/v4{path}",
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    try:
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        with urllib.request.urlopen(req) as resp:  # nosec B310
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        body = exc.read().decode()[:800]
        raise RuntimeError(f"Cloudflare {method} {path} failed: {exc.code} {body}") from exc


def resolve_zone_id(token: str, zone_name: str) -> str:
    qs = urllib.parse.urlencode({"name": zone_name})
    data = _cf_request("GET", f"/zones?{qs}", token)
    zones = data.get("result") or []
    if not zones:
        raise RuntimeError(f"Cloudflare zone {zone_name} not found")
    return str(zones[0]["id"])


def list_dns_records(token: str, zone_id: str) -> list[dict[str, Any]]:
    page = 1
    out: list[dict[str, Any]] = []
    while True:
        qs = urllib.parse.urlencode({"per_page": 100, "page": page})
        data = _cf_request("GET", f"/zones/{zone_id}/dns_records?{qs}", token)
        out.extend(data.get("result") or [])
        info = data.get("result_info") or {}
        if page >= int(info.get("total_pages") or 1):
            return out
        page += 1


def upsert_records(
    token: str,
    zone_id: str,
    records: list[dict[str, Any]],
    existing: list[dict[str, Any]],
) -> dict[str, int]:
    by_name_type = {(str(r.get("name")), str(r.get("type"))): r for r in existing}
    counts = {"created": 0, "updated": 0, "unchanged": 0}
    for rec in records:
        name = str(rec["name"])
        rtype = str(rec["type"])
        content = str(rec["content"])
        comment = str(rec.get("comment") or "")
        payload: dict[str, Any] = {
            "type": rtype,
            "name": name,
            "content": content,
            "ttl": 1,
            "proxied": False,
            "comment": comment,
        }
        if rtype == "MX":
            payload["priority"] = int(rec.get("priority") or 10)
        found = by_name_type.get((name, rtype))
        if found and str(found.get("content")) == content and not found.get("proxied"):
            if rtype != "MX" or int(found.get("priority") or 0) == payload["priority"]:
                counts["unchanged"] += 1
                continue
        if found:
            _cf_request("PUT", f"/zones/{zone_id}/dns_records/{found['id']}", token, payload)
            counts["updated"] += 1
        else:
            _cf_request("POST", f"/zones/{zone_id}/dns_records", token, payload)
            counts["created"] += 1
    return counts


def retry_ses(sesv2: Any, domain: str, identity: dict[str, Any]) -> None:
    """Re-apply what this identity can verify.

    An address identity has no Easy DKIM tokens. PutEmailIdentityDkimAttributes
    does not apply to it, so --retry must not call that API and then stop
    before the MAIL FROM records are the reason the command ran.
    """
    retried = False
    if has_dkim_tokens(identity):
        sesv2.put_email_identity_dkim_attributes(EmailIdentity=domain, SigningEnabled=True)
        retried = True
    host = mail_from_host(identity, domain)
    if host:
        sesv2.put_email_identity_mail_from_attributes(
            EmailIdentity=domain,
            MailFromDomain=host,
            BehaviorOnMxFailure="USE_DEFAULT_VALUE",
        )
        retried = True
    if not retried:
        raise RuntimeError(f"{domain} has no DKIM tokens and no MAIL FROM domain")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--domain", default="partners.siutindei.com")
    parser.add_argument("--zone", default=DEFAULT_ZONE)
    parser.add_argument("--region", default=os.environ.get("AWS_REGION") or DEFAULT_REGION)
    parser.add_argument(
        "--retry",
        action="store_true",
        help="Re-enable Easy DKIM when the identity has tokens, and re-apply MAIL FROM.",
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    token = (os.environ.get("CLOUDFLARE_API_TOKEN") or "").strip()
    if not token:
        print("CLOUDFLARE_API_TOKEN is required", file=sys.stderr)
        return 2

    try:
        import boto3
    except ImportError:
        print("boto3 is required", file=sys.stderr)
        return 2

    sesv2 = boto3.client("sesv2", region_name=args.region)
    try:
        ident = sesv2.get_email_identity(EmailIdentity=args.domain)
    except Exception as exc:
        print(
            f"ses:GetEmailIdentity denied or failed for {args.domain}: {exc}\n"
            "Grant cursor-cloud-agent (or this principal) ses:GetEmailIdentity on "
            f"arn:aws:ses:{args.region}:*:identity/{args.domain}. "
            "See docs/deployment/admin-website.md (Read-only debugging identity).",
            file=sys.stderr,
        )
        return 1

    dkim = ident.get("DkimAttributes") if isinstance(ident.get("DkimAttributes"), dict) else {}
    records = desired_records(ident, args.domain, args.region)
    print(
        json.dumps(
            {
                "domain": args.domain,
                "verified": bool(ident.get("VerifiedForSendingStatus")),
                "dkimStatus": dkim.get("Status"),
                "records": records,
            },
            indent=2,
        )
    )
    if not records:
        if "@" in args.domain:
            print(
                "Address identity has no MAIL FROM domain to publish. "
                "SES still verifies the address by emailing a link to it.",
                file=sys.stderr,
            )
        else:
            print("No DKIM tokens on the SES identity; retry Easy DKIM in the SES console first.", file=sys.stderr)
        return 1
    if args.dry_run:
        return 0

    zone_id = resolve_zone_id(token, args.zone)
    existing = list_dns_records(token, zone_id)
    counts = upsert_records(token, zone_id, records, existing)
    print(json.dumps({"cloudflare": counts}, indent=2))

    if args.retry:
        try:
            retry_ses(sesv2, args.domain, ident)
        except Exception as exc:
            print(
                f"SES retry failed: {exc}\n"
                "Grant ses:PutEmailIdentityDkimAttributes and "
                "ses:PutEmailIdentityMailFromAttributes, or click Retry in the SES console.",
                file=sys.stderr,
            )
            return 1
        if has_dkim_tokens(ident):
            print("SES Easy DKIM + MAIL FROM retry requested.")
        else:
            print("SES MAIL FROM retry requested.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
