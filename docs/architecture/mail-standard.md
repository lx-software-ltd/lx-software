# Mail standard

How every message we send is named, laid out and addressed, across
lx-software, siutindei, evolvesprouts and findingalpha. The messages
themselves are listed in [`mail-catalogue.md`](mail-catalogue.md). A new
message gets a catalogue row before it gets code.

Status: agreed on 11 December 2026. The kit is
`backend/lambda/admin/mail_kit`. lx-software internal notices and
customer mail send through it. Evolve Sprouts does not yet. From that
directory,
`python3 -m mail_kit.gallery -o mail-gallery.html` writes a page of
every catalogue message. The rollout is the phase list at the end of
this page.

## Decisions

| Question | Decision |
| --- | --- |
| How the repositories share it | This page, the catalogue, and one small mail kit kept in lx-software. Each product repository holds a copy of the kit with a checksum check, and keeps sending its own mail. |
| Brand in customer subjects | The From name carries the brand. Customer subjects have no brand prefix or suffix. |
| Internal subject shape | `[Product] Area: what happened (reference)` |
| Sender addresses | Every address stays. Display names and Reply-To are added. Fewer addresses is revisited after phase 6. |
| Names and sign-offs | Siu Tin Dei and 小天地. The Siu Tin Dei team and 小天地團隊. Evolve Sprouts keeps its current sign-off in each locale. |
| Evolve Sprouts headings in capitals | Kept in the first pass. Copy is not part of the move. |
| Language of sign-in and decisions | Sign-in is localised where the request carries a locale. Siu Tin Dei ticket decisions stay English until the ticket stores a locale. |
| Evolve Sprouts stored SES templates | Kept. Only the shell they wrap changes. |

## Audiences and templates

Every message declares one template. The template fixes the layout, the
subject shape and the headers. The brand fixes the names, colours, logo,
sign-off and footer.

| Template | Audience | Used for | Layout |
| --- | --- | --- | --- |
| Notice | Internal | One event: a failure, a new ticket, a key use, a lead | Severity line, headline, facts, optional section, optional quote, one link, footer |
| Digest | Internal | A scheduled summary | Headline, titled sections, one link, footer |
| Account | Customer | A sign-in code, confirming an address | Brand header, headline, one code or one button, footer |
| Transactional | Customer | A booking, an invoice, a decision, an acknowledgement | Brand header, headline, greeting, short lead, facts, one button, sign-off, footer |
| Letter | Customer | Outreach, a lead hand-off, a reply written from a mailbox | Plain text look, no logo, no button, signature block, footer |
| Newsletter | Customer | An issue to a list | Brand header, free body, why you get this, unsubscribe |

All six share one skeleton. A message is a list of blocks, and each
template allows a subset of them in a fixed order:

| Block | Notice | Digest | Account | Transactional | Letter | Newsletter |
| --- | --- | --- | --- | --- | --- | --- |
| Brand header | | | yes | yes | | yes |
| Severity line | yes | | | | | |
| Headline | yes | yes | yes | yes | | |
| Greeting | | | | yes | yes | |
| Paragraph | yes | yes | yes | yes | yes | yes |
| Facts (label and value rows) | yes | | | yes | | |
| Section (title and lines) | yes | yes | | | | yes |
| Quote (text from outside) | yes | | | yes | yes | |
| Code | | | yes | | | |
| Action (one button or link) | yes | yes | yes | yes | | yes |
| Sign-off | | | | yes | yes | yes |
| Footer | yes | yes | yes | yes | yes | yes |

Severity is one of `info`, `success`, `warning`, `failure`, `recovered`
and `security`. It is written as a word on the severity line, never only
as a colour.

## Rendering

- The text part and the HTML part are rendered from the same blocks, so
  they cannot say different things. The text part always exists.
- Every value is HTML-escaped in one place, the renderer. Templates never
  build HTML from strings.
- Every value that reaches a header has CR and LF removed.
- Links in an action block are `https` only.
- HTML uses a single-column table layout up to 600 pixels wide, inline
  styles, and system fonts. The brand name is written as text next to
  the logo, so the header still reads when images are blocked. Colours
  pass contrast in light and dark mode.
- Text quoted from outside, such as an error message, a visitor's
  message or a moderator's note, sits in a quote block and is never
  treated as markup.
- No tracking pixels and no click-tracking redirects.

## Subjects

| Audience | Shape | Example |
| --- | --- | --- |
| Internal | `[Product] Area: what happened (reference)` | `[Finding Alpha] Jobs: prices failed` |
| Customer | `What happened, or what to do (reference)` | `Your access request was approved (T-1042)` |

- The internal bracket is always the full product name, so one mail
  filter per product works: `[LX Software]`, `[Siu Tin Dei]`,
  `[Evolve Sprouts]`, `[Finding Alpha]`.
- The area is a short noun from the catalogue: `LinkedIn`, `CI`,
  `Security`, `Board`, `Jobs`, `Sales`.
- Sentence case. The outcome word is in the sentence: failed,
  recovered, denied, approved.
- A reference, when there is one, is last and in round brackets.
- Customer subjects have no square brackets, no exclamation mark and no
  brand suffix.
- Outside production the subject starts with `[staging]`. The 120
  character limit includes that prefix.

## Senders

No address changes. Each address gets a display name, and customer mail
gets a Reply-To that a person reads.

| Address | Display name | Reply-To |
| --- | --- | --- |
| `hello@` (Siu Tin Dei) | Siu Tin Dei | The same mailbox |
| `billing@` (Siu Tin Dei) | Siu Tin Dei Billing | The same mailbox |
| `news@` (Siu Tin Dei) | Siu Tin Dei | `hello@` |
| `partnerships@` on the partners domain | Siu Tin Dei Partnerships | `partnerships@siutindei.com` |
| `board@` (Siu Tin Dei) | Siu Tin Dei Board | None |
| `no-reply@` (Siu Tin Dei), decisions | Siu Tin Dei | The support mailbox |
| `no-reply@` (Siu Tin Dei), new tickets | Siu Tin Dei Notices | None |
| `hello@` (Evolve Sprouts) | Evolve Sprouts | The same mailbox |
| `no-reply@` (Evolve Sprouts) | Evolve Sprouts Notices | None |
| Finding Alpha brief sender | Finding Alpha | None |
| `linkedin@` on the inbound domain | LX Software LinkedIn | None |
| `statements@` on the inbound domain | LX Software Statements | None |
| The security sender | LX Software Security | None |
| The CI sender | LX Software CI | None |

SES authorises a send against the bare From address, and a display-name
form counts as a different identity. The kit passes the bare address to
SES and puts the display name in the MIME `From` header, as
`board_mail.send_plan` does today. Each new display name is tested with
one live send before its phase ships.

The support mailbox in the decisions row is `support@siutindei.com`,
the `SupportEmail` value in the siutindei production parameters. Ticket
decisions and the sign-in link reply to it, and their Questions line
names it. Other customer mail names the brand's `hello@` address unless
the message sets its own Questions mailbox. Outreach replies to
`partnerships@siutindei.com`, as the live sender does today.

The letter rule in the header table defers to this table for `board@`:
mail from `board@` has no Reply-To, so a reply is not routed back into
the board mailbox. A letter from any other mailbox replies to the
sending mailbox.

## Headers

| Header | Notice, Digest | Account, Transactional | Letter | Newsletter |
| --- | --- | --- | --- | --- |
| `From` with display name | yes | yes | yes | yes |
| `Reply-To` | no | a mailbox a person reads | the sending mailbox, except `board@` has none | a mailbox a person reads |
| `Auto-Submitted: auto-generated` | yes | yes | outreach only | yes |
| `List-Unsubscribe` and `List-Unsubscribe-Post: List-Unsubscribe=One-Click` | no | no | outreach only | yes |
| `X-LX-Mail: <catalogue id>; env=<environment>; id=<message id>` | yes | yes | yes | yes |
| Text and HTML parts | both | both | text, HTML optional | both |

`X-Siutindei-Board` is only on a Siu Tin Dei letter. A reply keeps
`In-Reply-To` and `References`. Provider outreach is the letter that
omits the HTML part and carries English and Traditional Chinese in the
one body. `send` can pass an SES configuration set name and email tags.
The log line does not include them.

Cc is copied onto the message and onto the SES destination. The
recipient count includes it. A customer send outside production drops
Cc, so the test inbox is the only recipient. An attachment is a
filename, a media type and bytes: 10 MB for one file and 25 MB
together. A newsletter always carries an unsubscribe link. The staging
copy removes that link from the header, the footer and the body,
including a button or a sentence that repeats the address.

## Wording

| Rule | Standard |
| --- | --- |
| Product names | Siu Tin Dei, 小天地, Evolve Sprouts, Finding Alpha, LX Software. Lowercase forms such as `siutindei` appear only in addresses and links. |
| Sign-off | One per brand and locale, held in the brand table. The Siu Tin Dei team and 小天地團隊. The simplified Chinese sign-off is still 小天地團隊 until that copy is reviewed, in its own pull request. Evolve Sprouts keeps its current sign-off in English and both Chinese forms. Internal mail has no sign-off. Outreach writes both the English and the Traditional Chinese sign-off in the one letter. |
| Language | Customer mail is in the reader's language when the request carries one, otherwise English. The kit accepts `en`, `zh-HK` and `zh-CN`. A sender with another code, such as `zh-Hant`, converts it before building the message. A Traditional clause uses traditional characters and a simplified clause uses simplified characters. Outreach stays bilingual. Internal mail is English. |
| Time | Hong Kong time with its label, for example `11 Dec 2026, 08:43 HKT`. |
| Customer footer | Who sent it and why, how to reach a person, and an unsubscribe link on list mail. The Questions line names the message's Questions mailbox when one is set, otherwise the brand's support mailbox. The reason is one clause per locale the message fills. English starts with "because" and the kit adds the full stop. Chinese is the clause between the comma and the full stop. A bilingual letter prints each filled locale. The HTML unsubscribe address is a link. |
| Internal footer | Sent automatically, the catalogue id, the environment and the request or job id. |
| Moving a message | Wording is frozen while a message moves to its template. Copy changes are a separate pull request. |

## Operating rules

- Outside production every subject starts with `[staging]` and stays
  within 120 characters, prefix included. Customer mail goes to one
  checked test address, or is logged and skipped when none is set.
  Internal mail keeps its recipients, including Cc. The staging copy
  drops `List-Unsubscribe`, Cc, and every unsubscribe address in the
  header, the footer and the body, so a test inbox cannot unsubscribe
  a real recipient or copy a real person. The environment on the
  message matches the send: `production` only when the send is
  production. Evolve Sprouts redirects customer mail today. The other
  products adopt the whole rule with the kit.
- Building the MIME message and calling SES both sit inside `send`. A
  failure returns a result and does not raise, so a notice cannot fail
  the job that raised it. A failed customer send is logged with the
  catalogue id and shown where a person started it. A log call that
  fails does not change that result and does not raise.
- One log line per send: catalogue id, SES message id and recipient
  count, including Cc. Never an address.
- Quiet windows and once-per-day rules stay where they are today and are
  recorded in the catalogue.
- Siu Tin Dei mail is copied to the board inbox. A new header or sender
  on a message that can reach a `siutindei.com` mailbox needs a board
  ingest test, so the board still files it as automatic mail.

## Mail the kit cannot format

| Source | Product | Note |
| --- | --- | --- |
| CloudWatch alarms through SNS | Siu Tin Dei | AWS writes the text. |
| Mailchimp | Evolve Sprouts | Edited in Mailchimp. Apply the names and sign-off there by hand. |
| Cognito verification | Siu Tin Dei, Finding Alpha | Auto-verify is on in both user pools. If Cognito ever mails a code, it uses the AWS default text. |

## Rollout

Each phase is one or more pull requests in one repository and can be
reverted on its own. Zones are each repository's `zones.md`.

| Phase | Scope | Zone |
| --- | --- | --- |
| 0 | This page and the catalogue | Green |
| 1 | The mail kit in `backend/lambda/admin`, with a rendered gallery of every catalogue message. No live message changes. | Yellow |
| 2 | lx-software internal notices. Before the first message that can reach a `siutindei.com` mailbox moves, add a board ingest test for `X-LX-Mail` and the new display name, so the board still files its copy as automatic mail. | Yellow. The CI Worker in `scripts/cloudflare` is red. |
| 3 | lx-software customer mail | Yellow |
| 4 | siutindei | Yellow. Sign-in under `backend/src/app/auth` is red. |
| 5 | evolvesprouts | Yellow. `customer_billing.py` is red. |
| 6 | findingalpha | Yellow. `breakers.py` is red. |
| 7 | A check in each repository that every send goes through the kit and names a catalogue id | Mixed |

The customer phases start only after the owner approves the phase 1
gallery. Each phase sends the old and new subject list to the owner
before it ships, so mail filters can be updated.

The siutindei ticket mail escaping and the missing Reply-To on its
decisions are fixed ahead of phase 4, outside this rollout.
