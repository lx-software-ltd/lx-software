"""Customer catalogue samples, plus locale and declined variants for the gallery."""

from __future__ import annotations

from dataclasses import replace

from mail_kit.model import Action, Facts, Greeting, Headline, Paragraph, Reason, SignOff, Template
from mail_kit.samples_common import SENT, Sample, customer
from mail_kit.subjects import customer_subject, internal_subject

_HELLO = "hello@siutindei.com"
_SUPPORT = "support@siutindei.com"
_PARTNERS = "partnerships@siutindei.com"
_ES = "hello@evolvesprouts.com"


def customer_samples() -> list[Sample]:
    primary = [
        _confirm(),
        _issue(),
        _invoice("lx.billing.invoice", "Invoice", "Invoice INV-1042 — HK$480 (FPS 884422)", "INV-1042", "HK$480"),
        _invoice(
            "lx.billing.reminder",
            "Invoice reminder",
            "Reminder: invoice INV-1042 is due (FPS 884422)",
            "INV-1042",
            "HK$480",
        ),
        customer(
            title="Parent confirmation",
            catalogue_id="lx.leads.parent-confirm",
            template=Template.TRANSACTIONAL,
            brand="siutindei",
            subject="We have passed your request to the provider",
            sender=_HELLO,
            name="Siu Tin Dei",
            reply_to=_HELLO,
            why="because you asked us to contact a provider",
            blocks=(
                Headline("We have passed your request to the provider"),
                Greeting("Hi Example,"),
                Paragraph(
                    "Northwind Tutors has your request for a Saturday class. They will write to you if they can help."
                ),
            ),
        ),
        customer(
            title="Provider lead",
            catalogue_id="lx.leads.provider-handoff",
            template=Template.LETTER,
            brand="siutindei",
            subject="New parent lead from Siu Tin Dei",
            sender=_HELLO,
            name="Siu Tin Dei",
            why="because a parent asked to be introduced",
            blocks=(
                Greeting("Hello,"),
                Paragraph(
                    "A parent asked about Saturday classes at Northwind Tutors. "
                    "Reply to this message and we will connect you. No phone number is included."
                ),
            ),
        ),
        _outreach(),
        _reply(),
        *_decisions(),
        customer(
            title="Siu Tin Dei sign-in",
            catalogue_id="std.auth.sign-in",
            template=Template.ACCOUNT,
            brand="siutindei",
            subject="Your Siu Tin Dei sign-in link",
            sender="no-reply@siutindei.com",
            name="Siu Tin Dei",
            reply_to=_SUPPORT,
            questions=_SUPPORT,
            why="because you asked to sign in",
            blocks=(
                Headline("Your sign-in link"),
                Paragraph("This link signs you in. It expires in 15 minutes."),
                Action("Sign in", "https://example.com/sign-in/token"),
            ),
        ),
        customer(
            title="Contact received",
            catalogue_id="es.contact.received",
            template=Template.TRANSACTIONAL,
            brand="evolvesprouts",
            subject="We received your message",
            sender=_ES,
            name="Evolve Sprouts",
            reply_to=_ES,
            why="because you wrote to us",
            blocks=(
                Headline("We received your message"),
                Greeting("Hi Example,"),
                Paragraph("We will reply within 24-48 hours."),
            ),
        ),
        customer(
            title="Booking confirmed",
            catalogue_id="es.booking.confirmed",
            template=Template.TRANSACTIONAL,
            brand="evolvesprouts",
            subject="Booking confirmed: Saturday clay",
            sender=_ES,
            name="Evolve Sprouts",
            reply_to=_ES,
            why="because you booked a class",
            blocks=(
                Headline("BOOKING CONFIRMED"),
                Greeting("Hi Example,"),
                Paragraph("Your place is held. The calendar file and the FPS code travel with this message."),
                Facts(rows=(("Class", "Saturday clay"), ("When", "13 Dec 2026, 10:00 HKT"), ("Amount", "HK$480"))),
                Action("View the booking", "https://example.com/bookings/1042"),
            ),
        ),
        customer(
            title="Intro call confirmed",
            catalogue_id="es.intro-call.confirmed",
            template=Template.TRANSACTIONAL,
            brand="evolvesprouts",
            subject="Your free 15-minute intro call is confirmed",
            sender=_ES,
            name="Evolve Sprouts",
            reply_to=_ES,
            why="because you booked an intro call",
            blocks=(
                Headline("YOUR INTRO CALL IS CONFIRMED"),
                Greeting("Hi Example,"),
                Facts(rows=(("When", "12 Dec 2026, 16:00 HKT"), ("Length", "15 minutes"))),
            ),
        ),
        customer(
            title="Free guide",
            catalogue_id="es.guide.ready",
            template=Template.TRANSACTIONAL,
            brand="evolvesprouts",
            subject="Your free guide is ready",
            sender=_ES,
            name="Evolve Sprouts",
            reply_to=_ES,
            why="because you asked for the guide",
            blocks=(
                Headline("YOUR FREE GUIDE IS READY"),
                Paragraph("The guide is ready to download."),
                Action("Download the guide", "https://example.com/guide"),
            ),
        ),
        _es_invoice("es.billing.public-invoice", "Public booking invoice", "INV-220"),
        _es_invoice("es.billing.issued-invoice", "Issued invoice", "INV-221"),
        customer(
            title="Evolve Sprouts sign-in",
            catalogue_id="es.auth.sign-in",
            template=Template.ACCOUNT,
            brand="evolvesprouts",
            subject="Your Evolve Sprouts sign-in link",
            sender="no-reply@evolvesprouts.com",
            name="Evolve Sprouts",
            reply_to=_ES,
            why="because you asked to sign in",
            blocks=(
                Headline("Your sign-in link"),
                Paragraph("This link signs you in. It expires in 15 minutes."),
                Action("Sign in", "https://example.com/sign-in/token"),
            ),
        ),
        _brief(),
    ]
    return primary + [_confirm_zh(), _declined(), _contact_locale("zh-HK"), _contact_locale("zh-CN")]


def _confirm() -> Sample:
    return customer(
        title="Newsletter confirmation",
        catalogue_id="lx.newsletter.confirm",
        template=Template.ACCOUNT,
        brand="siutindei",
        subject="Confirm your Siu Tin Dei list",
        sender="news@siutindei.com",
        name="Siu Tin Dei",
        reply_to=_HELLO,
        why="because you asked to join the list",
        blocks=(
            Headline("Confirm your Siu Tin Dei list"),
            Paragraph(
                "Press the button to start receiving the list. If you did not ask for it, you can ignore this message."
            ),
            Action("Confirm", "https://example.com/confirm/token"),
        ),
    )


def _confirm_zh() -> Sample:
    return customer(
        title="Newsletter confirmation (Traditional Chinese)",
        catalogue_id="lx.newsletter.confirm",
        template=Template.ACCOUNT,
        brand="siutindei",
        locale="zh-HK",
        subject="確認訂閱小天地清單",
        sender="news@siutindei.com",
        name="Siu Tin Dei",
        reply_to=_HELLO,
        why="因為你要求訂閱清單",
        snapshot=False,
        blocks=(
            Headline("確認訂閱"),
            Paragraph("請按下面的按鈕。如果你沒有要求訂閱，可以不理這封信。"),
            Action("確認訂閱", "https://example.com/confirm/token"),
        ),
    )


def _issue() -> Sample:
    return customer(
        title="Newsletter issue",
        catalogue_id="lx.newsletter.issue",
        template=Template.NEWSLETTER,
        brand="siutindei",
        subject="Siu Tin Dei parents update",
        sender="news@siutindei.com",
        name="Siu Tin Dei",
        reply_to=_HELLO,
        why="because you confirmed this list",
        unsubscribe_url="https://example.com/unsub/token",
        blocks=(
            Paragraph("Three Saturday classes have space this month."),
            Action("Read the list", "https://example.com/lists/parents"),
        ),
    )


def _invoice(catalogue_id: str, title: str, subject: str, number: str, amount: str) -> Sample:
    return customer(
        title=title,
        catalogue_id=catalogue_id,
        template=Template.TRANSACTIONAL,
        brand="siutindei",
        subject=subject,
        sender="billing@siutindei.com",
        name="Siu Tin Dei Billing",
        reply_to="billing@siutindei.com",
        why="because Northwind Tutors issued an invoice",
        blocks=(
            Headline(subject),
            Greeting("Hi Example,"),
            Facts(rows=(("Invoice", number), ("Amount", amount), ("FPS reference", "884422"))),
            Paragraph("The PDF invoice is attached when this message is sent for real."),
        ),
    )


def _outreach() -> Sample:
    return customer(
        title="Provider outreach",
        catalogue_id="lx.outreach.sequence",
        template=Template.LETTER,
        brand="siutindei",
        subject="A free listing for Northwind Tutors on Siu Tin Dei",
        sender="partnerships@partners.siutindei.com",
        name="Siu Tin Dei Partnerships",
        reply_to=_PARTNERS,
        questions=_PARTNERS,
        why=Reason(
            en="because Northwind Tutors looks after children in Hong Kong and is not listed yet",
            zh_hk="因為 Northwind Tutors 照顧香港的兒童，而且尚未在小天地上架",
        ),
        automatic=True,
        html=False,
        unsubscribe_url="https://example.com/unsub/prospect",
        blocks=(
            Greeting("Hello,"),
            Paragraph(
                "Siu Tin Dei is a free directory of children's classes in Hong Kong. "
                "I can add Northwind Tutors with the details already on your site.\n\n"
                "小天地是香港兒童活動的免費目錄。我可以用貴機構網站上已有的資料，免費加上 Northwind Tutors。"
            ),
            SignOff("The Siu Tin Dei team\n小天地團隊"),
        ),
    )


def _reply() -> Sample:
    return customer(
        title="Board reply",
        catalogue_id="lx.board.reply",
        template=Template.LETTER,
        brand="siutindei",
        subject="Re: Saturday session",
        sender="board@siutindei.com",
        name="Siu Tin Dei Board",
        why="because you wrote to the board",
        in_reply_to="<earlier-thread@example.com>",
        references=("<earlier-thread@example.com>",),
        board_seat="coo",
        blocks=(
            Greeting("Hi Example,"),
            Paragraph("Thanks for the note. The Saturday session is confirmed and the provider has your request."),
        ),
    )


def _decisions() -> list[Sample]:
    rows = (
        ("std.ticket.access-request.decided", "Access request decided", "Your access request was approved", "R-1042"),
        ("std.ticket.suggestion.decided", "Place suggestion decided", "Your place suggestion was approved", "S-88"),
        ("std.ticket.feedback.decided", "Feedback decided", "Your feedback was approved", "F-22"),
    )
    out = []
    for catalogue_id, title, subject, ticket in rows:
        out.append(
            customer(
                title=title,
                catalogue_id=catalogue_id,
                template=Template.TRANSACTIONAL,
                brand="siutindei",
                subject=subject,
                reference=ticket,
                sender="no-reply@siutindei.com",
                name="Siu Tin Dei",
                reply_to=_SUPPORT,
                questions=_SUPPORT,
                why="because you sent us a ticket",
                blocks=(
                    Headline(f"{subject} ({ticket})"),
                    Greeting("Hi Example,"),
                    Paragraph("Northwind Tutors is the organisation on the ticket."),
                    Facts(rows=(("Ticket", ticket), ("Organisation", "Northwind Tutors"))),
                ),
            )
        )
    return out


def _declined() -> Sample:
    approved = next(
        sample for sample in _decisions() if sample.message.catalogue_id == "std.ticket.access-request.decided"
    )
    subject = customer_subject("Your access request was declined", "R-1042")
    return Sample(
        title="Access request declined",
        snapshot=False,
        message=replace(
            approved.message,
            subject=subject,
            blocks=(
                Headline("Your access request was declined (R-1042)"),
                Greeting("Hi Example,"),
                Paragraph("We could not approve the request. Reply to this message if you want to add more detail."),
            ),
        ),
        delivery=approved.delivery,
    )


def _contact_locale(locale: str) -> Sample:
    traditional = locale == "zh-HK"
    subject = "我們已收到您的留言" if traditional else "我们已收到您的留言"
    body = (
        "我們已收到您的留言，並會在 24-48 小時內回覆。"
        if traditional
        else "我们已收到您的留言，并会在 24-48 小时内回复。"
    )
    greeting = "您好 Example，"
    return customer(
        title=f"Contact received ({locale})",
        catalogue_id="es.contact.received",
        template=Template.TRANSACTIONAL,
        brand="evolvesprouts",
        locale=locale,
        subject=subject,
        sender=_ES,
        name="Evolve Sprouts",
        reply_to=_ES,
        why="因為你寫信給我們" if traditional else "因为你写信给我们",
        snapshot=False,
        blocks=(Headline(subject), Greeting(greeting), Paragraph(body)),
    )


def _es_invoice(catalogue_id: str, title: str, number: str) -> Sample:
    return customer(
        title=title,
        catalogue_id=catalogue_id,
        template=Template.TRANSACTIONAL,
        brand="evolvesprouts",
        subject=f"Invoice {number}",
        sender=_ES,
        name="Evolve Sprouts",
        reply_to=_ES,
        why="because you booked a class",
        blocks=(
            Headline(f"INVOICE {number}"),
            Greeting("Hi Example,"),
            Facts(rows=(("Invoice", number), ("Amount", "HK$480"))),
        ),
    )


def _brief() -> Sample:
    from mail_kit.model import Delivery, Message, Section

    return Sample(
        title="Daily brief",
        message=Message(
            catalogue_id="fa.brief.daily",
            template=Template.DIGEST,
            brand="findingalpha",
            subject=internal_subject("Finding Alpha", "Daily brief 11 Dec 2026", "4 orders planned"),
            job_id="brief-2026-12-11",
            sent_at=SENT,
            blocks=(
                Headline("4 orders planned"),
                Section("Orders", ("Buy 10 of EXAMPLE", "Sell 4 of SAMPLE")),
                Action("Open the brief", "https://example.com/brief"),
            ),
        ),
        delivery=Delivery(
            from_address="briefs@example.com",
            from_name="Finding Alpha",
            to=("owner@example.com",),
            environment="production",
            message_id="<fa.brief.daily@example.com>",
        ),
    )
