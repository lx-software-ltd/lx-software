# Plan: AI CxO product surfaces

**Status**: Draft. Part of the [AI CxO programme](2026-12-14-ai-cxo-programme.md).
**Zone**: This document is green. It describes green and yellow work in `ai-cxo` and one green change in `lx-software`, and approves none of it.

Everything a person sees: the public site that sells the product, sign-up,
onboarding, the console, the billing screens, the operator's console, the
mail the product sends, and the legal pages.

`<product-domain>` is `runcxo.com` (decision D5, answered 15 December 2026). The public name is Run CxO. Hosts are `www.runcxo.com`, `app.runcxo.com`, `demo.runcxo.com`, `api.runcxo.com`, `ops.runcxo.com`, `boards.runcxo.com`, and `status.runcxo.com`.

## 1. The journey

| Stage | Where | The visitor wants | The product must |
| --- | --- | --- | --- |
| Learn | Public site | To know what it is and whether it is for them | Say it in one screen. Show a real board, not a drawing |
| Try | Live demo | To touch it without signing up | Open a full console on a fictional company, with no account |
| Decide | Pricing page | To know what they get for what price | Three plans, a table, monthly and yearly, a clear trial |
| Sign up | Console | To get in quickly | Email or Google, one field for the company name |
| Pay | Stripe Checkout | To trust the payment | Hosted checkout, tax shown, card saved for the trial |
| Set up | Onboarding wizard | To see their own company in it | Draft the brief from their website. Run a first stand-up within minutes |
| Use | Console | To get advice and work done | The board as it is today |
| Grow | Console | More seats, more autonomy, more tools | Locked features shown with the plan that unlocks them. Upgrade in two clicks |
| Leave | Console, portal | To stop paying and take their data | Cancel in the portal. Export. A clear deletion date |

Hosts:

| Host | Serves |
| --- | --- |
| `www.<product-domain>` | The public site |
| `app.<product-domain>` | The console |
| `demo.<product-domain>` | The console in mock mode |
| `api.<product-domain>` | The API |
| `ops.<product-domain>` | The operator console |
| `boards.<product-domain>` | Board mail, in and out |
| `status.<product-domain>` | The status page |

## 2. The public site

### 2.1 Where it lives

Default (decision D1): a new app, `apps/site`, in `ai-cxo`, on the product
domain. It copies the stack of `apps/public_www`, which already does what a
selling site needs: Vite, React, hand-written CSS, content in one JSON
file, pre-rendered routes with inline CSS, JSON-LD, a sitemap, `robots.txt`
and `llms.txt`.

`lx-software.com` is the owner's consulting site. It already names the
product as a project. It keeps one card and one link (S8). It does not
carry prices or checkout.

Reasons for a separate site: the product needs many pages the consulting
site does not (pricing, a page per executive, legal, help); it needs a
different voice; and its content ships with the product's releases.

### 2.2 Site map

| Path | Purpose | Main content |
| --- | --- | --- |
| `/` | Say what it is. Send to demo or pricing | Headline, a short loop of the real console, three outcomes, the eight executives, how a day with the board goes, plans in brief, questions |
| `/how-it-works` | Explain the loop | Brief, stand-up, decisions, staff, approvals, the daily memo. What "advise, propose, act" means |
| `/executives` | List the roles | Eight cards |
| `/executives/<role>` | One page per role, for search | What this executive watches, what it asks, a sample exchange, which tools it uses, which plan |
| `/staff` | Explain staff and autonomy | Seats, tasks, approvals, holds, the trust ramp. Honest limits |
| `/pricing` | Sell | Section 2.3 |
| `/demo` | Send to the live demo | A short note on what the demo is, then the link |
| `/security` | Answer the buyer's worry | Section 2.5 |
| `/help/...` | Self-service answers | Getting started, each console section, each connector, billing, data |
| `/changelog` | Show it is alive | Dated entries, written with each release |
| `/about` | Who makes it | The company, the link to the consulting site |
| `/contact` | Enterprise and support | A form that posts to the public API. Product mailboxes |
| `/legal/terms`, `/legal/privacy`, `/legal/dpa`, `/legal/acceptable-use`, `/legal/subprocessors`, `/legal/cookies`, `/legal/refunds` | Legal | Section 8 |
| `/signup`, `/login` | Redirects to the console, keeping the plan and interval | |

Every route is pre-rendered, has one `<h1>`, a title, a description, a
canonical URL and JSON-LD of the right type.

### 2.3 The pricing page

- Built from `contracts/plans.json` at build time. No price is typed into
  site content. The site holds only labels: a display name and a short
  explanation for each entitlement key it shows.
- A switch between monthly and yearly. Yearly shows the saving.
- Three plan cards with the one-line promise, the price, the five most
  telling limits and a button. A fourth card for enterprise leads to
  `/contact`.
- A comparison table: one row per shown entitlement, grouped as Board,
  Staff, Autonomy, Tools, Model usage, Team, Data. A key the site has no
  label for fails the build, unless the contract marks it hidden.
- A plain explanation of credits: what one is, what uses them, what
  happens when they run out, how to buy more.
- The trial terms in one sentence.
- Questions and answers: cancelling, changing plan, what happens to data,
  which models, whether data trains models, refunds, tax.
- The button goes to `app.<product-domain>/signup?plan=<id>&interval=<m|y>`.
- JSON-LD: a product with one offer per plan and interval.

A tool or connector appears on the page only once it has shipped. The
contract's `public` flag on a key controls that.

### 2.4 The live demo

The console already has a mock mode: no backend, fixtures for about 80
board routes. Built with that mode on and deployed to
`demo.<product-domain>`, it is a working product tour that costs nothing
to run and cannot leak anything.

- The fixtures are rewritten around a fictional company. Nothing from
  tenant zero is used. People in it are invented and mail is at
  `example.com`.
- A banner says it is a demo and links to pricing.
- Writes work in memory and reset on reload.
- A plan switcher in the banner shows the same board on each plan, so the
  visitor sees what an upgrade adds.

### 2.5 The security page

States only what is true and checked. Each line names the control:

- Each board's data is kept apart, and how.
- Encryption at rest and in transit. Connector credentials encrypted per
  board.
- Model providers: which gateway, that requests are sent with the setting
  that denies providers who retain or train on data. **Verify** the exact
  wording against the gateway's current policy before publishing.
- Actions: what the board can do without asking on each plan, and how
  approvals, holds and limits work.
- Sign-in options and the second factor.
- Export and deletion, with the dates from the billing document.
- Where data is stored.
- How to report a vulnerability.

No certification is claimed that is not held.

### 2.6 Forms, analytics and consent

- Two forms: waitlist (F6) and contact. Both post to `/v1/public`, are
  rate-limited, and store a consent time.
- Analytics load only after consent where the law requires it. Events:
  pricing viewed, interval switched, plan chosen, demo opened, sign-up
  started. The console reports sign-up completed, checkout started,
  checkout completed and onboarding completed, so the funnel is whole.
- No third-party script on the console beyond what sign-in and checkout
  need.

### 2.7 Copy rules

- Claim only what a customer on that plan can do today.
- Say what the board is not: it does not replace advice from a lawyer or
  an accountant, and it can be wrong.
- Use the voice rules the board already checks (`board_voice`): short,
  concrete, no hype.
- No real customer names or numbers without written consent.

## 3. Sign-up and accounts

- `/signup` on the console opens the managed sign-in page in sign-up mode:
  email and password, or Google. Email is verified by a code.
- After the first sign-in: one screen, "Name your company". That creates
  the organisation with the user as owner. A user who arrived by
  invitation skips it and joins the inviting organisation.
- Then the plan picker, with the plan from the URL preselected, then
  Checkout.
- Account menu: profile, second factor, sign out, organisations the user
  belongs to.
- Organisation settings: name, members, invitations, roles, billing.
- Invitations: by email, with a role, expiring after seven days. Accepting
  requires signing in with that address.
- The owner can transfer ownership to an admin. An organisation always has
  exactly one owner.

## 4. Onboarding

The wizard runs once per board, after payment. Each step saves. Closing
the browser resumes at the same step. Every step except the first can be
skipped.

| Step | Asks | Does |
| --- | --- | --- |
| 1. Company | Name, website, what it sells in one sentence, who buys it, stage, country | Guesses time zone and currency from the country. Both can be changed |
| 2. Brief | Nothing at first | Fetches the public website through the existing fetch helper, with its address and robots checks. Drafts the company brief and fills the persona templates. Shows the draft for editing |
| 3. Goals | One to three numbers the company wants to move, each with a target and a date | Writes them where the scoreboard and the strategy memory read them |
| 4. Executives | Which roles to seat, up to the plan's limit | Activates those personas. Suggests a set from the stage |
| 5. Rhythm | Stand-up time, quiet hours, where the daily memo goes | Writes schedule rows |
| 6. Tools | Connectors the plan allows | Optional. Each is a link to the connector screen |
| 7. Team | Invitations, if the plan allows | Optional |
| 8. First stand-up | A button | Runs a stand-up now and shows it. Sets the board to active and enables schedules |

- Step 2 is one model call with a fixed cost ceiling. It is paid by the
  platform, not from the board's credits, so that a new customer does not
  start below their allowance.
- If the website cannot be fetched, the brief is drafted from the answers
  in step 1.
- Step 8 is the moment the product proves itself. It must work on every
  plan with no connector.
- An onboarding checklist stays on Today until the optional steps are done
  or dismissed.

## 5. The console

### 5.1 Shape

- URL: `/b/<boardId>/<section>`.
- A board switcher in the header when the user can see more than one.
- Sections come from the manifest. The general set is today's: Today,
  Review, Calendar, Meetings, Members, Brief, Staff, Tasks, Approvals,
  Actions, Mail, Messages, Content, Market, Settings. Pipeline,
  Receivables and Progress belong to tenant zero's pack and appear only
  for it.
- A section whose feature the plan lacks is listed, greyed, with a lock
  and the plan that unlocks it. Opening it shows what it does and an
  upgrade button. It never shows an error.
- A viewer sees no write controls. A member sees no settings.

### 5.2 New screens

| Screen | Who | Shows |
| --- | --- | --- |
| Organisation | Owner, admin | Name, members, invitations, roles |
| Billing | Owner | Plan, interval, next charge, status, buttons to change plan and to open the portal, invoices by link |
| Usage | Owner, admin | Credits used and left this period, by day and by kind of work, the reset date, top-up, the daily cap |
| Connectors | Owner, admin | One card per connector: status, what it grants, last check, connect, disconnect. Locked cards for connectors on higher plans |
| API keys | Owner, admin | Today's key screen, per board |
| Data | Owner | Export, and delete the board |
| Onboarding | Owner, admin | Section 4 |

### 5.3 States the console must handle

| State | What the user sees |
| --- | --- |
| Trial | Days left, in the header. A link to start the plan now |
| Past due | A banner with a link to fix payment. Everything works |
| Read-only | A banner with the reason and the dates. Write controls disabled |
| Suspended | Only billing and export |
| Out of credits | A banner. Chat explains. Top-up button |
| Daily cap reached | Chat explains when it resets |
| A connector broke | A notice on Today and on the connector card |
| Board being provisioned | A progress screen that polls |

### 5.4 Carried behaviour that changes

- Times and money are formatted from the board's zone and currency.
- "Founder" in labels becomes "owner", except where it is a name the
  board's own text uses.
- Links in board mail point to `app.<product-domain>/b/<boardId>/...`.
- The console stays English. Strings are gathered into one module per
  area as they are touched, so that a later translation is possible, but
  no translation layer is added now.

## 6. The operator console

Built in H5. Until then the operator uses scripts and the AWS console,
which is acceptable for the first customers and not beyond.

| Area | Shows | Actions |
| --- | --- | --- |
| Organisations | Search by name, email, Stripe id. Plan, status, created | Open |
| One organisation | Subscription mirror, entitlements, overrides, boards, members, credits, recent billing events | Add an override with a reason and an expiry. Grant credits. Extend a trial. Open in Stripe |
| One board | Status, cell, schedules, last jobs and errors, queue age, connector status, model spend and estimated cost | Pause. Resume. Re-run provisioning. Start an export. Rebuild schedules |
| Platform | Queue depths, dead letters, dispatcher lag, error rates, webhook failures, concurrency | Replay a dead letter. Set a release flag |
| Money | Revenue from Stripe, model cost and estimated AWS cost per plan, margin per board | None |
| Support access | None by default | Break-glass: read one board for one hour with a written reason. Audited. The customer sees the entry |

The operator console has its own user pool and its own API route class.
It never uses a customer's token.

## 7. Mail the product sends

All through the mail kit, in the product's brand. Each has a plain-text
part and a tested preview.

| Message | Trigger | To |
| --- | --- | --- |
| Verify your email | Sign-up | The user. Sent by Cognito with the product's template |
| Welcome | First subscription | Owner |
| Invitation | An invite | The invitee |
| Your board is ready | Provisioning done | Owner |
| Trial ends in three days | Stripe event | Owner |
| Payment failed | Stripe event | Owner |
| Payment needs your action | Stripe event | Owner |
| Subscription cancelled | Stripe event | Owner |
| Board paused, read-only | Day 0 | Owner, admins |
| Suspension in seven days | Day 23 | Owner |
| Suspended | Day 30 | Owner |
| Deletion in seven days | Day 113 | Owner |
| Deleted | Day 120 | Owner |
| Credits at 80 percent | Ledger | Owner |
| Credits used up | Ledger | Owner, once per period |
| Export ready | Export job | The requester |
| A connector needs attention | Verification failed twice | Owner, admins |
| A partner key was created or used from a new place | Existing notice | Owner |
| Plan changed | Stripe event | Owner |

Receipts and invoices are sent by Stripe.

Board mail (the memo, asks, digests, replies) is the engine's own and is
unchanged apart from brand and links.

## 8. Legal and compliance

The owner and counsel write these. The plan lists what each must settle,
because the product's behaviour depends on the answers.

| Document | Must settle |
| --- | --- |
| Terms of service | Who the contract is with. The trial. Renewal and cancellation. What happens to data on non-payment (the dates in the billing document). That output is not professional advice. Liability. Acceptable use by reference |
| Privacy policy | What is collected about account holders. Cookies. Analytics. Rights and how to use them |
| Data processing agreement | That the customer is the controller of what they put into a board and the product is the processor. Sub-processors. Location. Deletion. Breach notice. Transfers |
| Sub-processors | The cloud provider, the model gateway and the model providers behind it, the payment processor, the sign-in provider, and each connector's provider when a customer turns it on |
| Acceptable use | No unsolicited bulk mail. Outreach rules. No unlawful content. No attempt to reach other customers' data. Limits on automated actions |
| Refunds | Whether a first charge is refundable. Credit packs |
| Cookies | What is set, and consent |

Product behaviour that follows from law, to be confirmed by counsel:

- Marketing mail and outreach a board sends on a customer's behalf needs
  an unsubscribe link, the sender's identity, and a suppression list. The
  engine already has all three for tenant zero. They become per board.
- A board may hold personal data about the customer's own customers
  (mail, messages). Export and deletion must cover it. The pseudonym
  helper (`board_pii`) stays on.
- Content the board drafts for publication should be reviewable before it
  goes out. The publish gate already enforces that for social posts.
- Sign-up must record consent to the terms, with the version and the
  time.

## 9. Help and support

- Help pages on the site, written with each feature. One page per console
  section and per connector, plus billing and data.
- In the console, a help link on every section opens the matching page.
- Support by plan: help pages only, email, or priority email. One product
  mailbox. No chat widget at launch.
- A status page, hosted apart from the product, fed by the platform
  alarms.

## 10. Quality bars

- **Accessibility.** Keyboard reachable, labelled controls, contrast that
  passes AA on the site and on the new console screens.
- **Speed.** The site's pages are static. The console's first load is
  split by section, as today.
- **Phones.** The site and the sign-up, checkout and onboarding screens
  work on a phone. The full console is usable on a tablet and up, as
  today.
- **Tests.** Every new screen has a component test. The browser smoke
  covers sign-up to first stand-up in mock mode, and the same path against
  staging with a Stripe test card.
- **No Tailwind.** The console stays on Bootstrap 5. The site uses its own
  CSS.

## 11. What changes in `lx-software`

One green change (S8): the project card for the product on
`apps/public_www` links to the product site, and its text matches what the
product now is. It goes through `src/content/site.json` and the page skill
there. Nothing else on that site changes.
