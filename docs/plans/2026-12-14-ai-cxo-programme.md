# Plan: AI CxO, the Executive Board as a product

**Status**: Draft. Planning only. No product code is written. The owner answered six of the ten decisions on 14 December 2026; section 4 records them. Those answers settle the plan's shape. They are not approval to write any red path.
**Zone**: This document set is green. It changes docs only. The programme it describes is not one zone: each work package states its repository and its zone. Packages that edit red paths in `lx-software` need the owner's explicit yes in chat before any write. Nothing here is that yes.

The Executive Board runs today for one company, inside the `lx-software`
admin Lambda. This programme moves it to its own repository,
`lx-software-ltd/ai-cxo`, and turns it into a product: a visitor reads the
public site, picks a plan, pays monthly or yearly, and gets a board of their
own. What a board can do depends on the plan.

It is written so that another agent can pick it up without the conversation
that produced it.

## How to read it

The plan is seven documents. This one is the entry point.

| Document | What it holds |
| --- | --- |
| This file | Verdict, scope, owner decisions with defaults, phases, risks |
| [`2026-12-14-ai-cxo-architecture.md`](2026-12-14-ai-cxo-architecture.md) | Stack fitness, the target architecture, tenancy, data, queues, schedules, auth, secrets, mail, model spend, capacity and cost |
| [`2026-12-14-ai-cxo-extraction.md`](2026-12-14-ai-cxo-extraction.md) | What moves, what stays, what is rewritten. The tenancy mechanics in the existing code. Tenant zero migration. Removal from `lx-software` |
| [`2026-12-14-ai-cxo-billing-entitlements.md`](2026-12-14-ai-cxo-billing-entitlements.md) | Plans, the entitlement contract, feature flags, enforcement points, Stripe flows, credits, the subscription state machine |
| [`2026-12-14-ai-cxo-product-surfaces.md`](2026-12-14-ai-cxo-product-surfaces.md) | Public site, sign-up, onboarding, console, billing screens, operator console, mail, legal |
| [`2026-12-14-ai-cxo-work-packages-1.md`](2026-12-14-ai-cxo-work-packages-1.md) | Work packages for phases 0 to 3: foundations, lift, tenancy, cutover |
| [`2026-12-14-ai-cxo-work-packages-2.md`](2026-12-14-ai-cxo-work-packages-2.md) | Work packages for phases 4 to 7: commerce, sales channel, connectors, scale |

- The owner can stop after sections 1 to 5 of this file and answer the
  decisions in section 4.
- An implementing agent reads all seven, then takes work packages in the order
  of section 6. Each package names what it depends on.
- The as-built board is described in
  [`docs/architecture/executive-board.md`](../architecture/executive-board.md).
  That file stays the reference for behaviour until the cutover in phase 3.

Words used here:

- **Board**: one company's set of executives, staff, records and settings.
  The unit of data isolation. Today there is one, with the key `siuTinDei`.
- **Organisation**: the paying customer. It holds one subscription and one or
  more boards.
- **Tenant zero**: the existing Siu Tin Dei board once it runs on the product.
- **Entitlement**: what a plan allows. A switch, a number, or a level.
- **Extension pack**: code that only one tenant uses. Tenant zero's catalog,
  receivables and Hong Kong helpers go into one.
- **Control plane**: accounts, organisations, subscriptions, the board
  directory. **Data plane**: everything inside a board.
- **Cell**: one board table, one bucket and one set of queues. The product
  starts with one cell. A second cell is how it grows past the first.
- **Upstream**: the board code in `lx-software` while both copies exist.

## 1. Verdict

The board can become a product, and most of the hard part is already done.

- **It is single-tenant by a constant, not by design.** Every partition key,
  every index key and every background payload already carries the board key.
  The key comes from one function, `board_pk`, and one constant, `BOARD_KEY`.
  Making that a per-request value is a contained change.
- **CI and mail are reused, not rebuilt.** `ai-cxo` calls
  `lx-software-ltd/actions` at the pin `lx-software` uses, and it sends
  through the existing SES account and `mail_kit`. F2, F3, F4 and B13
  name the composites and the kit. Nothing from `actions` is copied into
  `ai-cxo`. Product mail uses `runcxo.com` From addresses, not
  `lx-software.com`.
- **The stack is fit for purpose, with five changes.** Python on Lambda,
  DynamoDB, S3, API Gateway, Cognito, SES and OpenRouter all hold at
  thousands of boards. The five changes are: queues in place of the Lambda
  calling itself; one scheduler table in place of fifteen schedules per
  board; a control-plane table; an encrypted store for each board's
  credentials; and self sign-up with organisations and roles. Section 2 of
  the architecture document gives the reasoning and the triggers for
  revisiting each choice.
- **About a quarter of the code is not product.** 41 of 165 board modules
  are specific to Siu Tin Dei or Hong Kong. They move into an extension pack
  that only tenant zero loads. About 300 references cross that seam, 109 of
  them to one module of time helpers, so the seam is cut in a known order.
- **Nothing sells it yet.** There is no payment processor, no sign-up, no
  pricing page and no onboarding. These are new builds, not migrations.
- **The cost of a board is the model, not the cloud.** Tenant zero spends
  about USD 1 to 5 a day on model calls in full autonomy and a few dollars a
  month on AWS. Plans must cap model spend, and price above it.

What has not been measured, and so is stated as an estimate where it appears:
load beyond one board, model cost per feature, and conversion. Phase 0
measures the second. Phase 7 measures the first.

## 2. What is built

### The product

| Part | Today | After |
| --- | --- | --- |
| Board engine | 165 modules in `lx-software` `backend/lambda/admin` | Same engine in `ai-cxo`, tenant-aware, with the Siu Tin Dei parts in an extension pack |
| Console | A tab in the `lx-software` admin console | Its own app, one board per URL, with account, team and billing screens |
| Selling | None | Public product site with pricing, checkout, a live demo and legal pages |
| Billing | None | Stripe subscriptions, monthly and yearly, with a customer portal |
| Plans | None | A plan contract. Entitlements gate personas, meetings, tools, staff, autonomy, connectors, model credits and seats |
| Accounts | Google sign-in for an allow-list | Self sign-up, organisations, invitations, four roles |
| Operations | The owner | An operator console, per-board cost and health, runbooks |

### The first version that can be sold

Launch is not "everything the board does today". It is the generic core, on
credentials the product itself can supply:

- Personas, the company brief, chat, stand-ups, deep dives, the strategy
  review, decisions, the calendar, Today, and the daily memo.
- Staff, tasks, approvals, holds and the trust ramp.
- Tools that need no customer credentials or only a simple one: board
  records, staff, research, public web fetch, and mail on a mailbox the
  product gives each board.
- Sign-up, checkout, plans, credits, onboarding, billing screens.

Everything that needs a customer's own account comes after launch, one
connector at a time, in phase 6: GitHub, Google analytics, Meta, app stores,
AWS, custom mail domains, and the engineering runner.

### Out of scope for this programme

- New board behaviour. The engine moves as it is. Features wait until after
  the cutover.
- Native mobile apps.
- Languages other than English in the console and on the site.
- A marketplace for third-party extension packs.
- Usage-based pricing through a metering vendor. Plans are flat with
  included credits. Section 6 of the billing document says when to revisit.

## 3. Where the work is

Measured on `main` at the time of writing:

| Area | Size | What happens |
| --- | --- | --- |
| Board modules | 165 files, about 60,700 lines | 67 core and 57 connector modules move and become tenant-aware. 41 move to the extension pack or are made general |
| Board tests | 80 files, about 1,740 tests | Move with the code. They are the parity gate |
| Shared modules the board imports | 25 modules, about 7,000 lines | Move, except the finance store, which is cut at the seam |
| `board_pk` call sites | 104 | No signature change. The function reads the tenant from context |
| `BOARD_KEY` references | 52 | Replaced by a context read |
| Module-level caches | 14 modules | Keyed by board, or replaced by the credential store |
| Thread pools that drop context | 4 places | Wrapped |
| Environment variables | about 60 | Split into platform config, board settings and board credentials |
| Secrets | 11 | Become per-board credentials |
| HTTP routes | 108 board routes of 239 | Replaced by four greedy routes and an in-Lambda router |
| Schedules | about 15 per board | Replaced by rows in one table |
| Console | 161 files, about 25,400 lines | Move into a new app. Navigation, auth and API paths are rewritten |
| Selling site, billing, sign-up, onboarding | None | New |

## 4. Decisions for the owner

Each has a default. The plan is written to the defaults. A different answer
changes the packages named.

| Id | Decision | Default | Why | Changes if different |
| --- | --- | --- | --- | --- |
| D1 | Where the selling site lives | A product site of its own, in `ai-cxo`, on the product domain. `lx-software.com` links to it | The consulting site sells one person's time. A product needs pricing, sign-up and legal pages of its own, and its own release rhythm | S1 to S8 move into `apps/public_www` in `lx-software` |
| D2 | `ai-cxo` visibility and licence | Private and proprietary until decided | The repository is public and Apache-2.0 today and nearly empty. Publishing the billing and tenancy code cannot be undone | F2. Note that the board engine is already public under Apache-2.0 in `lx-software` and stays in that history |
| D3 | Payment processor | Stripe Billing with Checkout, the customer portal and Stripe Tax | Subscriptions, tax and a hosted portal with the least code. The owner stays the seller of record | B5 to B15. A merchant-of-record service takes over tax filing and changes the webhook set |
| D4 | AWS account and region | Same AWS account and CDK bootstrap as `lx-software`. Region from a GitHub variable. Every asset tagged `Organization = LX Software`, `Project = Run CXO` | One bill, one bootstrap, cost split by tag. Customer boards share an account with the owner's own books | F3, C1, H8. Section 9 of the architecture document lists what the region must support |
| D5 | Product name and domain | Owner supplies. The plan writes `<product-domain>` | Needed before SES, Cognito, Stripe branding and the site | F4, S1. Answered: public name Run CxO, domain `runcxo.com`, registrar Cloudflare |
| D6 | Prices, credits and trial | Three plans and a custom tier. Yearly is ten months' price. A 14-day trial with a card | Placeholders until F7 measures model cost per feature on tenant zero | B1, S2 |
| D7 | Freeze on board features in `lx-software` | Fixes only, from the extraction tag until the cutover | Every upstream change must be ported by hand while two copies exist | L8. Without a freeze the sync cost rises with each merged change |
| D8 | Billing currency | USD | One currency keeps one price list | B1, B5 |
| D9 | What happens to a board that stops paying | Read-only after the retry period, suspended 30 days later, deleted 90 days after that, with a warning before each step | A customer can come back. Data is not kept for ever | B10 |
| D10 | Whether tenant zero pays | No. A comp plan through an operator override | It is the owner's own company | B16 |

### Answers so far

Given by the owner on 14 and 15 December 2026. D1, D2, D3, D5, D6
(trial) and D7 matched the defaults. D4 did not: same AWS account, not a
new one.

| Id | Answer | What it fixes |
| --- | --- | --- |
| D1 | A new product site in `ai-cxo` on its own domain, linked from `lx-software.com` | S1 to S7 are built in `apps/site`. S8 is the only site change in `lx-software` |
| D2 | `ai-cxo` is private and proprietary. Confirmed on 15 December 2026: the GitHub repository is private, with secret scanning on. The Apache-2.0 licence file is still there until F2 replaces it | F2 still replaces the licence file and turns on branch protection |
| D3 | Stripe Billing with Checkout, the customer portal and Stripe Tax | B5 to B15 as written. The owner is the seller of record and holds the tax registrations |
| D4 | Same AWS account and CDK bootstrap as `lx-software`. Region from a GitHub variable (`AWS_REGION`), working choice `us-east-1`. Every resource tagged `Organization = LX Software` and `Project = Run CXO`. Tenant zero may live in `us-east-1` in this account | F3 does not create an account or run `cdk bootstrap`. Stacks are named so they cannot collide with `lxsoftware-*`. A synth test fails if a tagged resource is missing either tag. The cutover copies tenant zero from Singapore to `us-east-1` in this account |
| D6, trial only | 14 days, a card required, small fixed credits | B11 and H9 as written. Prices and credit allowances stay placeholders until F7 |
| D5 | Public name Run CxO. Domain `runcxo.com`, bought on Cloudflare on 15 December 2026 | F4, S1, and every host in the product-surfaces document. Leave nameservers at Cloudflare until F4; do not point the zone at AWS yet |
| D7 | Fixes only on the board in `lx-software`, from the extraction tag until the cutover | The freeze starts when L1 tags `board-extract-base` and ends when C4 is done. A feature wanted in that window is built in `ai-cxo` after the cutover |

Still on defaults, not confirmed: D8 (currency), D9 (the non-payment
timetable) and D10 (tenant zero on a comp plan). None of those block
phase 0. F4 now has a domain. D6 prices and credits were answered on
26 December 2026 and recorded in `ai-cxo`.

Decisions that need a professional, not an agent: the tax registrations and
product tax code for Stripe Tax, and the terms of service, privacy policy and
data processing agreement. The plan lists what each must cover and leaves the
text to the owner and counsel.

## 5. Phases

Each phase ends in something that works. A phase does not start until the
one before it meets its exit test, except where the table says it runs in
parallel.

| Phase | Name | Exit test | Packages |
| --- | --- | --- | --- |
| 0 | Foundations | The repository builds an empty stack in the existing account from CI. A sandbox Stripe account exists. Model cost per feature is written down | F1 to F7 |
| 1 | Lift | The board runs in `ai-cxo` staging for one board, with every carried test green and the console working against it | L1 to L8 |
| 2 | Tenancy | Two boards run side by side in staging. The isolation suite passes. No per-board AWS resource exists | T1 to T18 |
| 3 | Cutover | Tenant zero runs in production on `ai-cxo`. The board is removed from `lx-software` | C1 to C6 |
| 4 | Commerce | A new user signs up, pays in the Stripe sandbox, and gets a working board limited by the plan | B1 to B16 |
| 5 | Sales channel | The public site is live with pricing, a demo, legal pages and working checkout. First paying customer | S1 to S11 |
| 6 | Connectors | Each connector a plan promises can be set up by a customer without the operator | K1 to K11 |
| 7 | Scale | A load test at the target board count passes. Restore, offboarding and incident runbooks are rehearsed | H1 to H10 |

What can run in parallel:

- The waitlist page (F6) goes live in phase 0 and collects interest
  throughout.
- Phase 4 packages that do not touch the engine (B1, B4 to B7, B12 to B14)
  can start once phase 2's control plane (T7, T8) exists.
- The site content (S1 to S4, S7) can start once D1 and D5 are answered.
- Phase 3 is the only phase that changes `lx-software` beyond docs. Keep it
  short. Until it ends, every upstream fix is ported.
- Three phase 7 packages are due before the first paying customer, not
  after: the security review (H7), export and deletion (H10), and the
  sign-up parts of abuse controls (H9). They sit in phase 7 because they
  are hardening, not because they are late.

Order inside the engine work matters. Tenancy comes before commerce because
an entitlement is a per-board value: there is nothing to attach a plan to
until a board is a runtime value. The cutover comes before commerce so that
one real board has run on the tenant-aware engine before a stranger's does.

## 6. Work package index

Detail is in the two work-package documents. Zones are the proposed
`ai-cxo` zones from section 12 of the architecture document, unless the
package is in `lx-software`.

### Phase 0, foundations

| Id | Package | Repository | Zone |
| --- | --- | --- | --- |
| F1 | Record the owner's decisions | `ai-cxo` | green |
| F2 | Repository bootstrap: layout, rules, zones, hooks, CI from `lx-software-ltd/actions` | `ai-cxo` | red |
| F3 | Deploy roles in the existing account, tagged stacks | `ai-cxo` | red |
| F4 | Domain, DNS, certificates, SES identities | `ai-cxo` | red |
| F5 | Stripe sandbox and the integration plan | `ai-cxo` | green |
| F6 | Waitlist page | `ai-cxo` | green, red for its stack |
| F7 | Measure model cost per feature on tenant zero | `lx-software` | green |

### Phase 1, lift

| Id | Package | Repository | Zone |
| --- | --- | --- | --- |
| L1 | Extraction script and the base tag | both | green |
| L2 | Carry the shared modules and cut the finance store | `ai-cxo` | yellow |
| L3 | Carry the contracts and the sync scripts | `ai-cxo` | red |
| L4 | Carried tests green | `ai-cxo` | yellow |
| L5 | Single-board staging stack | `ai-cxo` | red |
| L6 | Console lift | `ai-cxo` | yellow |
| L7 | Mock mode and the browser smoke | `ai-cxo` | yellow |
| L8 | Upstream sync tool | `ai-cxo` | green |

### Phase 2, tenancy

| Id | Package | Repository | Zone |
| --- | --- | --- | --- |
| T1 | Tenant context and fail-closed keys | `ai-cxo` | red |
| T2 | Context across threads | `ai-cxo` | red |
| T3 | Board-keyed caches | `ai-cxo` | yellow |
| T4 | Credential store | `ai-cxo` | red |
| T5 | Time zone, currency and locale per board | `ai-cxo` | yellow |
| T6 | Board-scoped storage keys | `ai-cxo` | yellow |
| T7 | Control-plane table, board directory, provisioning | `ai-cxo` | red |
| T8 | Front door, membership and roles | `ai-cxo` | red |
| T9 | Job queues in place of self-invocation | `ai-cxo` | red |
| T10 | Split the Lambda | `ai-cxo` | red |
| T11 | Due index and dispatcher | `ai-cxo` | red |
| T12 | Extension seam and the Siu Tin Dei pack | `ai-cxo` | yellow |
| T13 | Generic personas, seats and defaults | `ai-cxo` | red |
| T14 | Isolation test suite | `ai-cxo` | yellow |
| T15 | Partner keys per board | `ai-cxo` | red |
| T16 | Inbound mail routing | `ai-cxo` | red |
| T17 | Webhook routing by board | `ai-cxo` | yellow |
| T18 | Logs, metrics and alarms per board | `ai-cxo` | red |

### Phase 3, cutover

| Id | Package | Repository | Zone |
| --- | --- | --- | --- |
| C1 | Inventory and copy tool | `ai-cxo` | yellow |
| C2 | Rehearsal in staging | `ai-cxo` | yellow |
| C3 | Move tenant zero's credentials | `ai-cxo` | red |
| C4 | Cutover | both | red |
| C5 | Remove the board from `lx-software` | `lx-software` | red |
| C6 | Close the sync window and rename paths | `ai-cxo` | yellow |

### Phase 4, commerce

| Id | Package | Repository | Zone |
| --- | --- | --- | --- |
| B1 | Plan contract | `ai-cxo` | red |
| B2 | Entitlement resolver and enforcement | `ai-cxo` | red |
| B3 | Entitlements in the console | `ai-cxo` | yellow |
| B4 | Self sign-up, organisations, invitations | `ai-cxo` | red |
| B5 | Stripe catalogue bootstrap | `ai-cxo` | red |
| B6 | Checkout and portal endpoints | `ai-cxo` | red |
| B7 | Webhook receiver and processor | `ai-cxo` | red |
| B8 | Provisioning after payment | `ai-cxo` | red |
| B9 | Credits, caps and top-ups | `ai-cxo` | red |
| B10 | Past due, read-only, suspension, deletion | `ai-cxo` | red |
| B11 | Trial | `ai-cxo` | red |
| B12 | Billing screens | `ai-cxo` | yellow |
| B13 | Product mail | `ai-cxo` | yellow |
| B14 | Tax and invoices | `ai-cxo` | red |
| B15 | Plan changes | `ai-cxo` | red |
| B16 | Operator overrides | `ai-cxo` | red |

### Phase 5, sales channel

| Id | Package | Repository | Zone |
| --- | --- | --- | --- |
| S1 | Product site scaffold | `ai-cxo` | green |
| S2 | Pricing page from the plan contract | `ai-cxo` | green |
| S3 | Product, executive and use-case pages | `ai-cxo` | green |
| S4 | Legal pages | `ai-cxo` | green |
| S5 | Live demo | `ai-cxo` | yellow |
| S6 | Analytics and consent | `ai-cxo` | green |
| S7 | Search, pre-render and machine-readable files | `ai-cxo` | green |
| S8 | Link from `lx-software.com` | `lx-software` | green |
| S9 | Onboarding wizard | `ai-cxo` | yellow |
| S10 | Help pages | `ai-cxo` | green |
| S11 | Status page | `ai-cxo` | green |

### Phase 6, connectors

| Id | Package | Repository | Zone |
| --- | --- | --- | --- |
| K1 | Connector framework and screen | `ai-cxo` | red |
| K2 | GitHub App | `ai-cxo` | red |
| K3 | Google sign-in for analytics and Search Console | `ai-cxo` | red |
| K4 | Custom sending domain | `ai-cxo` | red |
| K5 | Meta | `ai-cxo` | red |
| K6 | Research on the product's key | `ai-cxo` | yellow |
| K7 | Finance from Stripe, read-only | `ai-cxo` | yellow |
| K8 | Metrics push API | `ai-cxo` | yellow |
| K9 | AWS read role | `ai-cxo` | red |
| K10 | Engineering runner for a customer repository | `ai-cxo` | red |
| K11 | App stores | `ai-cxo` | yellow |

### Phase 7, scale

| Id | Package | Repository | Zone |
| --- | --- | --- | --- |
| H1 | Load harness | `ai-cxo` | yellow |
| H2 | Adaptive tick | `ai-cxo` | red |
| H3 | Quotas and concurrency plan | `ai-cxo` | red |
| H4 | Second cell | `ai-cxo` | red |
| H5 | Operator console | `ai-cxo` | yellow |
| H6 | Backup, restore and per-board restore | `ai-cxo` | red |
| H7 | Security review and threat model | `ai-cxo` | green |
| H8 | Cost per board | `ai-cxo` | yellow |
| H9 | Abuse controls | `ai-cxo` | red |
| H10 | Data export and deletion on request | `ai-cxo` | red |

## 7. Risks

| Risk | Why it matters | What the plan does |
| --- | --- | --- |
| One board reads another's data | It ends the product | Keys fail closed without a tenant (T1). Caches are keyed by board (T3). A two-board interleaving suite runs in CI (T14). A security review precedes launch (H7) |
| Two copies of the engine drift | Fixes land in one and not the other | Paths stay identical during the window. A sync tool ports each upstream commit (L8). A freeze on features (D7). The window ends at C6 |
| Model spend exceeds plan price | Each board costs real money every day | Credits with a hard stop (B9). A provider-side limit per board key. Prices set after F7 |
| A customer's mail harms the sending reputation | Every board's mail stops, and in this account so does LX Software's | Outbound to third parties only on higher plans, with caps, per-board suppression and a custom domain (K4, H9) |
| Customer boards share the owner's AWS account | A quota, an IAM mistake or an SES complaint hits LX Software too | Stack names `runcxo-*` cannot collide with `lxsoftware-*`. Deploy roles may only mutate `runcxo-*`. Tags split the bill. A dedicated account remains a later cell move (H4) |
| Third-party approvals take long | Meta and Google reviews are outside the owner's control | Those connectors are after launch (K3, K5). Launch does not depend on them |
| The cutover loses tenant zero data | It is the owner's running business | Rehearsal on a copy (C2). Freeze, copy, verify, switch, with the old stack kept read-only for a set period (C4) |
| Tenant zero's data changes country | The cutover moves it from Singapore to `us-east-1` in this account, including mail from its own customers | Confirmed 15 December 2026: that is allowed. C2 still rehearses the copy. The Singapore-cell fallback is unused |
| Red-zone work stalls on approvals | Most of phases 0 to 2 touches infrastructure | The owner approves a phase and the red paths it names, once. See section 8 |
| The plan is public | `lx-software` is public. `ai-cxo` is private | Prices here are placeholders. The D6 answer and the plan contract live in `ai-cxo` |
| Sign-up abuse | A free trial with model credits is worth stealing | A card at trial start, small trial credits, rate limits (B11, H9) |
| A single model gateway | An OpenRouter outage stops every board | Fallback models already exist. The client is one module. Section 8 of the architecture document names the trigger for a second path |

## 8. Approvals

- `lx-software`: the zone map in
  [`docs/architecture/zones.md`](../architecture/zones.md) applies unchanged.
  C4 and C5 change red paths there. Each needs the owner's explicit yes in
  chat, with the paths listed, before any write.
- `ai-cxo`: the repository has no zone map yet. F2 proposes one. Until the
  owner accepts it, treat every path as red.
- Recommended practice for `ai-cxo`: at the start of each phase the agent
  lists the red paths that phase touches and waits for one yes. A package
  that grows beyond that list stops and asks.
- Actions only the owner can take are marked **Owner** in the packages:
  creating accounts, buying a domain, answering provider reviews, entering
  live keys, signing legal text.

## 9. Done

The programme is done when all of these are true:

1. A visitor can go from the public site to a working board without the
   operator, paying by card, on a monthly or a yearly plan.
2. A plan change takes effect within a minute, in both directions, and a
   downgrade never deletes data.
3. Tenant zero has run on the product in production for 30 days with no
   regression against the behaviour in `executive-board.md`.
4. `lx-software` contains no board code, routes, schedules or secrets.
5. The isolation suite, the load test at the target count, and a restore
   drill have each passed and are recorded.
6. The operator can see, for any board, its plan, its spend, its health and
   its last errors, and can pause it.

## Open questions

Beyond the decisions in section 4:

- The target board count for the first year. The load test (H1) and the
  quota requests (H3) need a number. The plan uses 1,000 as the working
  figure and 10,000 as the design ceiling for one cell.
- Whether an organisation may hold more than one board at launch. The data
  model allows it. The default sells one board per subscription, with extra
  boards as an add-on on the top plan.
- Whether enterprise customers will ask for single sign-on. Section 6 of the
  architecture document says what that would change.
