"""Partner-key notice. One mail per product, key and kind stays in the caller."""

from __future__ import annotations

from mail_kit.model import Delivery, Facts, Headline, Message, Severity, Template
from mail_kit.subjects import internal_subject
from mail_outbound import environment_name

_PRODUCTS = {
    "lx-software": "LX Software",
    "siutindei": "Siu Tin Dei",
    "evolvesprouts": "Evolve Sprouts",
    "findingalpha": "Finding Alpha",
}
_KINDS = frozenset({"allowed", "write", "denied"})


def send_key_use(
    *,
    digest_to: str,
    from_address: str,
    kind: str,
    product: str,
    key_id: str,
    label: str,
    scopes: list[str],
    method: str,
    path: str,
    path_cls: str,
    source_ip: str,
    user_agent: str,
    request_id: str,
    reason: str,
    sent_at: str,
) -> bool:
    message, delivery = message_for(
        digest_to=digest_to,
        from_address=from_address,
        kind=kind,
        product=product,
        key_id=key_id,
        label=label,
        scopes=scopes,
        method=method,
        path=path,
        path_cls=path_cls,
        source_ip=source_ip,
        user_agent=user_agent,
        request_id=request_id,
        reason=reason,
        sent_at=sent_at,
    )
    from mail_outbound import deliver

    result = deliver(message, delivery)
    return result.ok


def message_for(
    *,
    digest_to: str,
    from_address: str,
    kind: str,
    product: str,
    key_id: str,
    label: str,
    scopes: list[str],
    method: str,
    path: str,
    path_cls: str,
    source_ip: str,
    user_agent: str,
    request_id: str,
    reason: str,
    sent_at: str,
) -> tuple[Message, Delivery]:
    use_kind = kind if kind in _KINDS else "allowed"
    slug = " ".join(str(product or "").split())[:40] or "lx-software"
    product_name = _PRODUCTS.get(slug.split(" ", 1)[0], "LX Software")
    rows = [
        ("time", sent_at),
        ("product", slug),
        ("keyId", key_id),
        ("label", label),
        ("scopes", ",".join(scopes)),
        ("method", method),
        ("path", path),
        ("pathClass", path_cls),
        ("sourceIp", source_ip or "unknown"),
        ("userAgent", user_agent),
        ("requestId", request_id),
    ]
    if reason:
        rows.append(("reason", reason))
    message = Message(
        catalogue_id="lx.security.partner-key-used",
        template=Template.NOTICE,
        brand="lx-software",
        blocks=(
            Headline(f"A partner key was used ({use_kind})."),
            Facts(rows=tuple(rows)),
        ),
        subject=internal_subject(product_name, "Security", f"partner key {use_kind}"),
        severity=Severity.SECURITY,
        area="Security",
        job_id=key_id[:80],
    )
    delivery = Delivery(
        from_address=from_address,
        from_name="LX Software Security",
        to=(digest_to,),
        environment=environment_name(),
    )
    return message, delivery
