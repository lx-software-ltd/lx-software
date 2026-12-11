"""Internal catalogue samples. Fictional organisations and example.com recipients."""

from __future__ import annotations

from mail_kit.model import Action, Facts, Headline, Paragraph, Quote, Section, Severity
from mail_kit.samples_common import SENT, Sample, notice
from mail_kit.subjects import internal_subject

_ADMIN = "https://admin.example.com"


def internal_samples() -> list[Sample]:
    return [
        notice(
            title="LinkedIn drafts ready",
            catalogue_id="lx.linkedin.drafts-ready",
            brand="lx-software",
            product="LX Software",
            area="LinkedIn",
            happened="3 drafts ready for review",
            severity=Severity.INFO,
            sender="linkedin@inbound.lx-software.com",
            name="LX Software LinkedIn",
            job_id="linkedin-batch-1",
            blocks=(
                Headline("3 drafts are ready for review"),
                Paragraph("The week's posts are waiting in the admin console."),
                Facts(rows=(("Drafts", "3"), ("Week", "15 Dec 2026"))),
                Action("Review the drafts", f"{_ADMIN}/linkedin"),
            ),
        ),
        notice(
            title="LinkedIn post due",
            catalogue_id="lx.linkedin.post-due",
            brand="lx-software",
            product="LX Software",
            area="LinkedIn",
            happened="post due",
            severity=Severity.WARNING,
            sender="linkedin@inbound.lx-software.com",
            name="LX Software LinkedIn",
            job_id="linkedin-slot-1",
            blocks=(
                Headline("The Tuesday slot passed and nobody marked the post as posted."),
                Facts(rows=(("Post", "Saturday markets"), ("Slot", "9 Dec 2026, 08:30 HKT"))),
                Action("Open the post", f"{_ADMIN}/linkedin/post-1"),
            ),
        ),
        notice(
            title="LinkedIn publish failed",
            catalogue_id="lx.linkedin.publish-failed",
            brand="lx-software",
            product="LX Software",
            area="LinkedIn",
            happened="post failed to publish",
            severity=Severity.FAILURE,
            sender="linkedin@inbound.lx-software.com",
            name="LX Software LinkedIn",
            job_id="linkedin-slot-2",
            blocks=(
                Headline("The post did not publish."),
                Quote("LinkedIn returned 401 from the share endpoint."),
                Action("Open the post", f"{_ADMIN}/linkedin/post-2"),
            ),
        ),
        notice(
            title="LinkedIn retries stopped",
            catalogue_id="lx.linkedin.retries-stopped",
            brand="lx-software",
            product="LX Software",
            area="LinkedIn",
            happened="post stopped retrying",
            severity=Severity.FAILURE,
            sender="linkedin@inbound.lx-software.com",
            name="LX Software LinkedIn",
            job_id="linkedin-slot-3",
            blocks=(
                Headline("The post stopped retrying after five attempts."),
                Facts(rows=(("Attempts", "5"),)),
                Action("Open the post", f"{_ADMIN}/linkedin/post-3"),
            ),
        ),
        notice(
            title="Statement parse result",
            catalogue_id="lx.statements.parse-result",
            brand="lx-software",
            product="LX Software",
            area="Statements",
            happened="parse succeeded",
            reference="Northwind",
            severity=Severity.SUCCESS,
            sender="statements@inbound.lx-software.com",
            name="LX Software Statements",
            job_id="parse-job-1",
            blocks=(
                Headline("The Northwind statement parsed."),
                Section("Ingested", ("12 Dec, rent, HK$8000", "13 Dec, fee, HK$200")),
            ),
        ),
        notice(
            title="Partner key used",
            catalogue_id="lx.security.partner-key-used",
            brand="lx-software",
            product="Siu Tin Dei",
            area="Security",
            happened="partner key denied",
            severity=Severity.SECURITY,
            sender="security@lx-software.com",
            name="LX Software Security",
            job_id="key-example",
            blocks=(
                Headline("A partner key was denied."),
                Facts(
                    rows=(
                        ("Key", "key-example"),
                        ("Method", "POST"),
                        ("Path class", "bookings"),
                        ("Result", "denied"),
                    )
                ),
            ),
        ),
        _digest(),
        notice(
            title="Workflow failure",
            catalogue_id="lx.ci.workflow-failed",
            brand="lx-software",
            product="LX Software",
            area="CI",
            happened="lint failed in siutindei",
            severity=Severity.FAILURE,
            sender="ci@lx-software.com",
            name="LX Software CI",
            job_id="run-100",
            blocks=(
                Headline("lint failed on the default branch."),
                Facts(rows=(("Repository", "siutindei"), ("Workflow", "lint"), ("Conclusion", "failure"))),
                Action("Open the run", "https://example.com/runs/100"),
            ),
        ),
        notice(
            title="Workflow recovery",
            catalogue_id="lx.ci.workflow-recovered",
            brand="lx-software",
            product="LX Software",
            area="CI",
            happened="lint recovered in siutindei",
            severity=Severity.RECOVERED,
            sender="ci@lx-software.com",
            name="LX Software CI",
            job_id="run-101",
            blocks=(
                Headline("lint recovered on the default branch."),
                Action("Open the run", "https://example.com/runs/101"),
            ),
        ),
        notice(
            title="Mail self-test",
            catalogue_id="lx.mail.self-test",
            brand="siutindei",
            product="Siu Tin Dei",
            area="Mail",
            happened="self-test",
            severity=Severity.INFO,
            sender="hello@siutindei.com",
            name="Siu Tin Dei",
            job_id="self-test",
            blocks=(
                Headline("This is a test from the mail kit."),
                Paragraph("If you can read this, the sender, DKIM and the policy are working."),
            ),
        ),
        *_product_notices(),
    ]


def _digest() -> Sample:
    from mail_kit.model import Delivery, Message, Template

    return Sample(
        title="Daily board review",
        message=Message(
            catalogue_id="lx.board.daily-review",
            template=Template.DIGEST,
            brand="siutindei",
            subject=internal_subject("Siu Tin Dei", "Board", "daily review 11 Dec 2026"),
            job_id="review-2026-12-11",
            sent_at=SENT,
            blocks=(
                Headline("Daily review for 11 Dec 2026"),
                Section("Pipeline", ("4 prospects qualified", "1 reply waiting")),
                Section("Needs you", ("Approve the Saturday post",)),
                Action("Open the review", f"{_ADMIN}/review"),
            ),
        ),
        delivery=Delivery(
            from_address="board@siutindei.com",
            from_name="Siu Tin Dei Board",
            to=("owner@example.com",),
            environment="production",
            message_id="<lx.board.daily-review@example.com>",
        ),
    )


def _product_notices() -> list[Sample]:
    tickets = (
        (
            "std.ticket.access-request.new",
            "New access request",
            "Access request",
            "R-1042",
            "We would like to list our Saturday class.",
        ),
        (
            "std.ticket.suggestion.new",
            "New place suggestion",
            "Place suggestion",
            "S-88",
            "A hall in Sham Shui Po with room for twenty.",
        ),
        ("std.ticket.feedback.new", "New feedback", "Feedback", "F-22", "The Saturday class was easy to find."),
    )
    out = []
    for catalogue_id, title, area, ticket, quote in tickets:
        out.append(
            notice(
                title=title,
                catalogue_id=catalogue_id,
                brand="siutindei",
                product="Siu Tin Dei",
                area=area,
                happened="Northwind Tutors",
                reference=ticket,
                severity=Severity.INFO,
                sender="no-reply@siutindei.com",
                name="Siu Tin Dei Notices",
                recipient="ops@example.com",
                job_id=ticket,
                blocks=(
                    Headline(f"{title} from Northwind Tutors."),
                    Facts(rows=(("Organisation", "Northwind Tutors"), ("Ticket", ticket))),
                    Quote(quote),
                    Action("Open the ticket", f"{_ADMIN}/tickets/{ticket}"),
                ),
            )
        )
    sprouts = (
        (
            "es.contact.inquiry",
            "Contact inquiry",
            "Contact",
            "inquiry from Example Parent",
            "Do you have a Saturday class in Kowloon?",
        ),
        ("es.website.recap", "Sales recap", "Website", "intro call submitted", "The intro-call form was submitted."),
        (
            "es.sales.lead-assigned",
            "Lead assigned",
            "Sales",
            "a lead was assigned to you",
            "Example Parent asked about a Saturday class.",
        ),
    )
    for catalogue_id, title, area, happened, quote in sprouts:
        out.append(
            notice(
                title=title,
                catalogue_id=catalogue_id,
                brand="evolvesprouts",
                product="Evolve Sprouts",
                area=area,
                happened=happened,
                severity=Severity.INFO,
                sender="no-reply@evolvesprouts.com",
                name="Evolve Sprouts Notices",
                recipient="desk@example.com",
                job_id=catalogue_id,
                blocks=(
                    Headline(happened[:1].upper() + happened[1:] + "."),
                    Quote(quote),
                ),
            )
        )
    out.append(
        notice(
            title="Job failed",
            catalogue_id="fa.job.failed",
            brand="findingalpha",
            product="Finding Alpha",
            area="Jobs",
            happened="prices failed",
            severity=Severity.FAILURE,
            sender="briefs@example.com",
            name="Finding Alpha",
            job_id="prices-2026-12-11",
            blocks=(
                Headline("The prices job failed."),
                Quote("The feed returned no rows."),
            ),
        )
    )
    out.append(
        notice(
            title="Breaker tripped",
            catalogue_id="fa.breaker.tripped",
            brand="findingalpha",
            product="Finding Alpha",
            area="Breakers",
            happened="prices tripped",
            severity=Severity.WARNING,
            sender="briefs@example.com",
            name="Finding Alpha",
            job_id="breaker-prices",
            blocks=(
                Headline("The prices breaker tripped."),
                Paragraph("New orders are paused until the breaker is reset."),
            ),
        )
    )
    return out
