# Mail catalogue

Every message our code sends, one row each, with the template it moves
to under [`mail-standard.md`](mail-standard.md). Seeded from the email
inventory of 11 December 2026 and checked against the code on the
default branches that day.

The id is permanent. The kit writes it into the `X-LX-Mail` header and
the send log line, and a later check rejects a send without one. The
prefix is the repository that sends the message: `lx` lx-software,
`std` siutindei, `es` evolvesprouts, `fa` findingalpha.

"Subject today" and "Subject standard" use braces for values filled at
send time. "Unchanged" means the subject already follows the standard.
Sources outside lx-software are paths in that repository.

## lx-software: internal

| Id | Message | Template | From | To | Subject today | Subject standard | Source | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `lx.linkedin.drafts-ready` | LinkedIn drafts ready | Notice | `linkedin@` inbound domain | LinkedIn settings `notifyEmail` | LinkedIn drafts are ready | `[LX Software] LinkedIn: {n} drafts ready for review` | `backend/lambda/admin/linkedin.py` `_notify_ready` | Text only today, SES simple send |
| `lx.linkedin.post-due` | LinkedIn post due | Notice | `linkedin@` inbound domain | LinkedIn settings `notifyEmail` | A LinkedIn post is due | `[LX Software] LinkedIn: post due` | `linkedin.py` | One subject covers three causes today: due, not connected, slot too old. The cause moves to the headline. |
| `lx.linkedin.publish-failed` | LinkedIn publish failed | Notice | `linkedin@` inbound domain | LinkedIn settings `notifyEmail` | A LinkedIn post did not publish | `[LX Software] LinkedIn: post failed to publish` | `linkedin.py` | Severity failure. The error goes in a quote. |
| `lx.linkedin.retries-stopped` | LinkedIn retries stopped | Notice | `linkedin@` inbound domain | LinkedIn settings `notifyEmail` | A LinkedIn post stopped retrying | `[LX Software] LinkedIn: post stopped retrying` | `linkedin.py` | Severity failure |
| `lx.statements.parse-result` | Statement parse result | Notice | `statements@` inbound domain, or `STATEMENT_PARSE_NOTIFY_FROM` | `STATEMENT_PARSE_NOTIFY_EMAIL` | `[{entity}] Statement parse succeeded`, or `failed`, with `(repeated filename)` | `[LX Software] Statements: parse succeeded ({entity})`, or `parse failed ({entity})` | `backend/lambda/admin/parse_notify.py` | Ingested lines become a section |
| `lx.security.partner-key-used` | Partner key used | Notice | Security sender (`partnerKeyFrom` contract) | Board settings `review.digestTo` | Partner key used | `[{Product}] Security: partner key {allowed, write, denied}` | `board_public_api.py` `notify_key_use`, forwarded by `backend/lambda/partner_key_notify/handler.py` | One mail per product, key and kind per 10 minutes. The key and value lines become facts. Severity security. |
| `lx.board.daily-review` | Daily board review | Digest | `board@siutindei.com` through `send_plan` | Board settings `review.digestTo` | Siu Tin Dei daily review {date} | `[Siu Tin Dei] Board: daily review {date}` | `board_review.py` `send_digest` | Already text and HTML. The admin Daily review page shows the same HTML. |
| `lx.ci.workflow-failed` | Workflow failure | Notice | CI sender, Cloudflare Email | Worker binding `MAIL_TO` | `{conclusion}: {repo} {workflow}` | `[LX Software] CI: {workflow} failed in {repo}` | `scripts/cloudflare/workflow-failure-mail.mjs` | JavaScript. Gets its own notice renderer pinned to the kit by a shared fixture. Red path. |
| `lx.ci.workflow-recovered` | Workflow recovery | Notice | CI sender, Cloudflare Email | Worker binding `MAIL_TO` | `recovered: {repo} {workflow}` | `[LX Software] CI: {workflow} recovered in {repo}` | `workflow-failure-mail.mjs` | Severity recovered. Red path. |
| `lx.mail.self-test` | Mail self-test | Notice | `hello@siutindei.com` | The signed-in owner | Siu Tin Dei board mail self-test | `[Siu Tin Dei] Mail: self-test` | `board_mail.py` `send_selftest` | Becomes the live sample of the notice template |

## lx-software: customer

All under the Siu Tin Dei brand.

| Id | Message | Template | From | To | Locales | Subject today | Subject standard | Source | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `lx.newsletter.confirm` | Newsletter confirmation | Account | `news@` | The subscriber | en, zh-HK | Confirm your Siu Tin Dei list, or 確認訂閱 Siu Tin Dei 清單 | Confirm your Siu Tin Dei list, or 確認訂閱小天地清單 | `board_newsletter.py` `_send_confirm` | Text only, no display name today. The confirm link becomes the button. |
| `lx.newsletter.issue` | Newsletter issue | Newsletter | `news@` | Each confirmed subscriber, one kit send | Per issue | The first heading, otherwise `Siu Tin Dei — {list} update` | The first heading, otherwise `Siu Tin Dei {list} update` | `board_newsletter.py` `send_issue` | One raw MIME message per recipient, with `List-Unsubscribe` and `X-LX-Mail`. Progress is stored after each recipient. |
| `lx.billing.invoice` | Siu Tin Dei invoice | Transactional | `billing@` | The customer | en | `Invoice {number} — HK${amount} (FPS {reference})` | Unchanged | `board_receivables.py` | Text and PDF. Display name Siu Tin Dei Billing. Sign-off corrected in the mail and the PDF. |
| `lx.billing.reminder` | Invoice reminder | Transactional | `billing@` | The customer | en | `Reminder: invoice {number} is due (FPS {reference})` | Unchanged | `board_receivables.py` | Footer reason: because this invoice is due |
| `lx.leads.parent-confirm` | Parent confirmation | Transactional | `hello@` | The parent | en | We have passed your request to the provider | Unchanged | `board_meta.py` | Two lines today. Gains a greeting, the sign-off and the footer. |
| `lx.leads.provider-handoff` | Provider lead | Letter | `hello@` | The provider | en | New parent lead from siutindei | New parent lead from Siu Tin Dei | `board_meta.py` | Brand name corrected |
| `lx.outreach.sequence` | Provider outreach, first mail and two follow-ups | Letter | `partnerships@partners.siutindei.com` | The provider | en and zh-HK in one mail | A free listing for {name} on Siu Tin Dei, then two follow-ups | Unchanged | `board_outreach.py`, `board_sequences.py` | Stays plain so it reads as personal mail. Already has `List-Unsubscribe`, Reply-To and a footer. Stored sequences in the board table need the same sign-off. Breaker, daily cap and suppression stay. |
| `lx.board.reply` | Board reply, new mail, forward, escalation acknowledgement | Letter | `hello@`, `board@` or another board mailbox | Whoever the seat writes to | Reader's language | Whatever the seat writes | Unchanged | `board_mail.py` `send_plan`, `board_templates.py`, `board_triage.py` `_send_ack` | The body stays free text. Display name and signature block come from the kit. The seat prompt sign-off changes from The siutindei team. |

## siutindei

| Id | Message | Audience | Template | From | To | Subject today | Subject standard | Source | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `std.ticket.access-request.new` | New access request | Internal | Notice | `no-reply@` | Support mailbox | `[Siu Tin Dei] [{ticket}] New Access Request: {organisation}` | `[Siu Tin Dei] Access request: {organisation} ({ticket})` | `backend/src/app/templates/access_request.py`, `backend/lambda/manager_request_processor/handler.py` | Form input reaches the HTML unescaped today |
| `std.ticket.suggestion.new` | New place suggestion | Internal | Notice | `no-reply@` | Support mailbox | `[Siu Tin Dei] [{ticket}] New Place Suggestion: {organisation}` | `[Siu Tin Dei] Place suggestion: {organisation} ({ticket})` | `backend/src/app/templates/suggestion.py` | As the access request |
| `std.ticket.feedback.new` | New feedback | Internal | Notice | `no-reply@` | Support mailbox | `[Siu Tin Dei] [{ticket}] New Feedback: {organisation}` | `[Siu Tin Dei] Feedback: {organisation} ({ticket})` | `backend/src/app/templates/feedback.py` | As the access request |
| `std.ticket.access-request.decided` | Access request decided | Customer | Transactional | `no-reply@` | The requester | `[Siu Tin Dei] [{ticket}] Your Access Request Has Been Approved`, or `Declined` | `Your access request was approved ({ticket})`, or `was declined ({ticket})` | `backend/src/app/templates/request_decision.py`, `backend/src/app/api/admin_ticket_notifications.py` | No Reply-To today, so a reply reaches nobody |
| `std.ticket.suggestion.decided` | Place suggestion decided | Customer | Transactional | `no-reply@` | The suggester | `Your place suggestion {ticket} has been approved!`, or `Update on your place suggestion {ticket}` | `Your place suggestion was approved ({ticket})`, or `An update on your place suggestion ({ticket})` | `admin_ticket_notifications.py` | Text only today |
| `std.ticket.feedback.decided` | Feedback decided | Customer | Transactional | `no-reply@` | The sender | `Your feedback has been approved! [{ticket}]`, or `Update on your feedback [{ticket}]` | `Your feedback was approved ({ticket})`, or `An update on your feedback ({ticket})` | `admin_ticket_notifications.py` | Text only today |
| `std.auth.sign-in` | Sign-in code | Customer | Account | `hello@` | The user | `Your Siu Tin Dei sign-in link` | `Your sign-in code` | `backend/src/app/templates/sign_in.py`, `backend/src/app/auth/passwordless.py` | Display name Siu Tin Dei. HTML and text. Reply-To is the sender. Red path, approved 12 Dec 2026. |

The six `SES_TEMPLATE_*` branches in `backend/src/app/services/email.py`
are set by no stack and are removed in phase 4.

## evolvesprouts

Customer mail is rendered from stored SES templates in three locales
(`en`, `zh-CN`, `zh-HK`) inside the shell in
`backend/src/app/templates/ses/email_shell.py`. Outside production it is
redirected or skipped by `backend/src/app/services/email.py`.

| Id | Message | Audience | Template | From | Subject today | Subject standard | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `es.contact.inquiry` | Contact inquiry | Internal | Notice | `no-reply@` | `[Evolve Sprouts] Contact inquiry: {name}` | `[Evolve Sprouts] Contact: inquiry from {name}` | Text only. The visitor's message goes in a quote. |
| `es.website.recap` | Sales recap | Internal | Notice | `no-reply@` | `[Public WWW] {form} — recap` | `[Evolve Sprouts] Website: {form} submitted` | The bracket names the product, not the app |
| `es.sales.lead-assigned` | Lead assigned | Internal | Notice | `no-reply@` | `[Sales] A lead was assigned to you` | `[Evolve Sprouts] Sales: a lead was assigned to you` | Text only |
| `es.contact.received` | Contact received | Customer | Transactional | `hello@` | We received your message — Evolve Sprouts, and two Chinese versions | We received your message, and two Chinese versions | Wording stays |
| `es.booking.confirmed` | Booking confirmed | Customer | Transactional | `hello@` | `Booking confirmed — {title} — Evolve Sprouts` | `Booking confirmed: {title}` | Calendar file and FPS QR stay attached |
| `es.intro-call.confirmed` | Intro call confirmed | Customer | Transactional | `hello@` | Your free 15-minute intro call is confirmed | Unchanged | |
| `es.guide.ready` | Free guide | Customer | Transactional | `hello@` | Your free guide is ready — Evolve Sprouts | Your free guide is ready | |
| `es.billing.public-invoice` | Public booking invoice | Customer | Transactional | `hello@` | `Invoice {number} — Evolve Sprouts` | `Invoice {number}` | Shares one template with the issued invoice. `customer_billing.py` is red. |
| `es.billing.issued-invoice` | Issued invoice | Customer | Transactional | `hello@` | `Invoice {number} — Evolve Sprouts` | `Invoice {number}` | As the public booking invoice |
| `es.auth.sign-in` | Sign-in link | Customer | Account | Bare address | Your Evolve Sprouts sign-in link | Unchanged | A copy of the Siu Tin Dei code. English only. |

The receipt mail and the inline-image sender have no caller. Phase 5
removes them or gives the receipt a catalogue row.

## findingalpha

| Id | Message | Template | Subject today | Subject standard | Source | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| `fa.brief.daily` | Daily or rebalance brief | Digest | `[FA] {date} Daily Brief: {n} orders planned` | `[Finding Alpha] Daily brief {date}: {n} orders planned` | `backend/lambda/engine/brief_email.py`, `brief.py` | Already text and HTML |
| `fa.job.failed` | Job failed | Notice | `findingalpha job {name} failed` | `[Finding Alpha] Jobs: {name} failed` | `job_runs.py` | Text only. Once per day stays. |
| `fa.breaker.tripped` | Breaker tripped | Notice | `findingalpha breaker {name}` | `[Finding Alpha] Breakers: {name} tripped` | `breakers.py` | Red path. The stack grants `ses:SendEmail` only, so raw MIME needs a grant check first. |

## Count

38 messages: 19 internal and 19 customer. By template: Notice 17,
Digest 2, Account 3, Transactional 12, Letter 3, Newsletter 1. All 19
internal subjects change, and 11 of the 19 customer subjects.
