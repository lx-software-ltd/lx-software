# Plan: AI CxO work packages, phases 4 to 7

**Status**: Draft. Part of the [AI CxO programme](2026-12-14-ai-cxo-programme.md).
**Zone**: This document is green. Each package states its own zone. Nothing here is approval to write a red path.

Commerce, the sales channel, connectors and scale. Phases 0 to 3, and the
rules for using a package, are in
[`2026-12-14-ai-cxo-work-packages-1.md`](2026-12-14-ai-cxo-work-packages-1.md).
The standing bar there applies to every package here.

Paths are written with the names after C6: `backend/lambda/board/` and
`apps/console/`. A package started before C6 uses the old names.

---

## Phase 4, commerce

Order: B1, B2, B4, B5, B6, B7, B8, B9, B11, B10, B15, B3, B12, B13, B14,
B16. B1, B4 and B5 can start as soon as T7 and T8 are merged.

### B1. Plan contract

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: F7, L3.
- **Goal**: One file says what each plan costs and allows.
- **Files**: `contracts/plans.json`, `scripts/sync-contracts.py`,
  `scripts/check-contracts.py`, generated `plan_constants.py`, console
  and site generated modules.
- **Steps**:
  1. Write the contract in the shape of section 3 of the billing
     document, with the owner's prices and the limits F7 supports.
  2. Declare every entitlement key with its type, order and merge rule.
  3. The check script fails on an unknown key in a plan, a missing key,
     a duplicate lookup key, or a public plan without both intervals.
  4. Generate the constants for the backend, the console and the site.
- **Tests**: The check script on good and bad fixtures.
- **Done when**: `check-contracts.py` passes and the generated files are
  committed.
- **Rollback**: Revert.

### B2. Entitlement resolver and enforcement

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: B1, T8, T11.
  Several pull requests, one per group of rows in the enforcement table.
- **Goal**: The backend refuses what a plan does not include, everywhere,
  with one function.
- **Files**: `saas_entitlements.py`, `saas_flags.py` (new),
  `saas_router.py`, `saas_jobs.py`, `board_tools_core.py`,
  `board_tools.py`, `board_personas.py`, `board_meeting.py`,
  `board_staff.py`, `board_holds.py`, `board_ramp.py`, `board_budget.py`,
  `board_mail.py`, `board_store.py`, `saas_due.py`.
- **Steps**:
  1. `resolve(org)`: plan, then overrides, written to `ENT`.
  2. `get(key)`: the bound board's value, capped by release flags and
     kill switches by the key's merge rule.
  3. `require(key)` raises `PlanRequired`; `consume(key)` raises
     `QuotaExceeded`. The router turns both into the two error shapes of
     section 5 of the billing document.
  4. Add each enforcement point of that section's table. Settings are
     clamped on read and never rewritten.
  5. `saas_due` writes schedule rows only for entitled features, and
     rewrites them when `ENT` changes.
  6. `saas_flags`: the four states, cached 60 seconds.
  7. Until B7 exists, a staging tool sets a board's plan directly.
- **Tests**: For every key: allowed, refused, clamped. An upgrade restores
  a stored choice. A downgrade deletes nothing. A meta-test fails if a key
  in the contract has no test that names it.
- **Done when**: Two staging boards on different plans behave differently
  in every row of the table.
- **Rollback**: A kill switch, `ENTITLEMENTS_ENFORCED=false`, makes `get`
  return the top plan's values. Then revert.

### B3. Entitlements in the console

- **Repository**: `ai-cxo`. **Zone**: yellow. **Depends on**: B2.
- **Goal**: A customer sees what they have, what they could have, and
  never an unexplained error.
- **Files**: `apps/console/src/lib/entitlements.ts`, a `PlanLock`
  component, the section list, settings forms, the fetch wrapper.
- **Steps**:
  1. The manifest carries effective entitlements and flags.
  2. `useEntitlement(key)` and `PlanLock`: greyed, a lock, the plan that
     unlocks it, an upgrade button for the owner.
  3. Settings inputs take their maximum from entitlements.
  4. The fetch wrapper maps `plan_required` and `quota_exceeded` to the
     same component, so a missed case still explains itself.
- **Tests**: Component tests for each locked state. The mock mode's plan
  switcher changes what is locked.
- **Done when**: In mock mode, each plan shows the right locks in every
  section.
- **Rollback**: Revert.

### B4. Self sign-up, organisations, invitations

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: T8, F4.
- **Goal**: A stranger can make an account and an organisation, and bring
  colleagues.
- **Files**: `backend/infrastructure/lib/auth.ts`, `saas_accounts.py`
  (new), `saas_auth_triggers.py` (new), console sign-up, welcome,
  organisation and member screens.
- **Steps**:
  1. A user pool with self sign-up, email verification, Google, optional
     second factor, the managed pages in the product's look.
  2. A post-confirmation trigger writes the user row.
  3. `POST /v1/app/orgs` creates an organisation with the caller as
     owner, and reserves a slug.
  4. Invitations: create, list, revoke, accept. The token is stored
     hashed. Acceptance needs a signed-in user with the invited address.
  5. Role changes, removal, and transfer of ownership.
  6. Consent to the terms is recorded with version and time.
  7. Rate limits on sign-up and invitations.
- **Tests**: Every role change against the role table. An invitation
  cannot be accepted by another address, twice, or after expiry. Exactly
  one owner at all times. `users.max` is enforced.
- **Done when**: Two new people sign up in staging; one invites the other;
  both see the same board.
- **Rollback**: Turn self sign-up off in the pool.

### B5. Stripe catalogue bootstrap

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: B1, F5.
- **Goal**: Stripe's products and prices are made from the contract, the
  same way every time.
- **Files**: `tools/stripe_bootstrap.py`, `requirements-tools.txt`, a CI
  job.
- **Steps**:
  1. For each plan and add-on: find or create the product by its id in
     metadata; find or create each price by lookup key.
  2. Never edit a price. A changed amount under an existing lookup key is
     an error that tells the author to bump the version.
  3. Configure the customer portal as section 7.4 of the billing
     document.
  4. Create the webhook endpoint with exactly the events of section 7.5.
  5. `--dry-run` prints the changes. CI runs it against the CI sandbox.
  6. **Owner** runs it against live.
- **Tests**: Two runs in a row; the second changes nothing.
- **Done when**: The sandbox holds the catalogue and the dry run is clean.
- **Rollback**: Archive the created prices and products.

### B6. Checkout and portal endpoints

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: B4, B5.
- **Goal**: The owner of an organisation can start paying and manage
  payment.
- **Files**: `saas_billing.py` (new), `saas_stripe.py` (client wrapper),
  `requirements.txt` (the Stripe library, pinned), routes.
- **Steps**:
  1. A client wrapper: pinned API version, restricted key from Secrets
     Manager, timeouts, an idempotency key on every create.
  2. `POST …/checkout` as section 7.3 of the billing document.
  3. `POST …/portal` as section 7.4.
  4. `GET …/subscription` returns the mirror and the effective plan.
  5. Owner only.
- **Tests**: With a fake Stripe client: the session has the right price,
  customer, reference and trial; no payment method types are passed; a
  second checkout for a subscribed organisation is refused; a non-owner
  is refused.
- **Done when**: In staging, the owner reaches Stripe's hosted checkout
  and the portal.
- **Rollback**: Revert. No money moves in a sandbox.

### B7. Webhook receiver and processor

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: B6, T9, T10.
- **Goal**: What Stripe knows, the product knows, within seconds, exactly
  once.
- **Files**: `saas_hooks.py`, `saas_stripe_events.py` (new),
  `saas_billing.py`, CDK (the `billing` queue and function).
- **Steps**:
  1. `POST /v1/hooks/stripe`: verify the signature on the raw body with a
     five-minute tolerance; enqueue the event id and type; return.
  2. The processor: the six steps of section 7.5 of the billing document.
  3. One handler per row of the event table.
  4. Alarms: any message in the billing dead-letter queue; webhook lag
     over one minute.
- **Tests**: Bad signature refused. Duplicate ignored. Events delivered
  in reverse order end in the same state. Unknown customer is audited and
  acknowledged. Each handler against a recorded sandbox event.
- **Done when**: A sandbox subscription created, changed and cancelled in
  Stripe's dashboard is mirrored each time.
- **Rollback**: Disable the endpoint in Stripe. Events queue at Stripe
  and can be replayed.

### B8. Provisioning after payment

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: B7, T7.
- **Goal**: Paying produces a board.
- **Files**: `saas_provision.py`, `saas_stripe_events.py`, the console's
  return and progress screens.
- **Steps**:
  1. On a completed subscription checkout: resolve entitlements, then
     `create_board` if the organisation has none.
  2. Mint the board's OpenRouter key with the plan's limit.
  3. The return page polls the subscription, then the board's status,
     then opens the wizard.
  4. A board stuck in a provisioning step for ten minutes raises an
     alarm.
- **Tests**: The saga killed after each step resumes. A replayed event
  does not create a second board. Payment for an organisation that
  already has a board creates none.
- **Done when**: In staging, a new user goes from sign-up through a test
  card to a board in `onboarding` with no operator action.
- **Rollback**: Disable the handler behind a flag; provision by tool.

### B9. Credits, caps and top-ups

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: B2, B7.
- **Goal**: A board cannot spend more on models than its plan and its
  top-ups cover.
- **Files**: `saas_credits.py` (new), `board_budget.py`,
  `openrouter_usage.py`, `saas_stripe_events.py`, the usage screen's
  endpoint.
- **Steps**:
  1. The ledger of section 6 of the billing document, with atomic
     counters.
  2. `check_budget` gains the status check and the credit check.
  3. The code that records a call's cost also burns credits at the
     contract's rate.
  4. The period job opens a new period on the anchor day.
  5. Credit packs: a payment-mode checkout and its handler.
  6. Out-of-credits behaviour for chat, schedules and staff.
  7. Notices at 80 percent and at zero, once each per period.
  8. With `ai.byok` and a connected key, calls use the customer's key and
     burn nothing.
  9. `GET …/usage`: by day and by kind.
- **Tests**: 200 concurrent burns sum exactly. A call at zero is refused
  before it reaches the model. Included credits burn before top-ups. A
  new period resets included and keeps top-ups. A refunded pack removes
  only unspent credits.
- **Done when**: A staging board with ten credits stops after ten
  credits, says why, and resumes after a sandbox top-up.
- **Rollback**: A kill switch makes the credit check always pass. The
  daily cap still holds.

### B10. Past due, read-only, suspension, deletion

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: B7, H10 for the
  deletion job.
- **Goal**: Non-payment narrows access on a published timetable and never
  surprises.
- **Files**: `saas_lifecycle.py` (new), `saas_router.py`, `saas_jobs.py`,
  mail templates.
- **Steps**:
  1. A daily platform job walks organisations whose subscription has
     ended and applies the table of section 8.1 of the billing document.
  2. Board status drives the router and the workers.
  3. Each transition writes an audit row and sends its mail once.
  4. Resubscribing restores `active` and re-enables schedules.
  5. The day-120 step calls the deletion job and stores its receipt.
- **Tests**: With a movable clock, every day in the table. Resubscribe on
  day 10 and on day 40. A mail is not sent twice if the job runs twice.
- **Done when**: A Stripe test clock drives a staging organisation
  through the whole table.
- **Rollback**: Disable the job. Statuses stay where they are.

### B11. Trial

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: B8, B9.
- **Goal**: A new customer can try a plan at a bounded cost to the owner.
- **Steps**:
  1. Checkout sets the trial length only if the organisation has never
     had one.
  2. Trial credits replace the plan's allowance until the first paid
     period.
  3. "Start my plan now" ends the trial through the API.
  4. The trial-ending mail.
- **Tests**: A second trial is refused. Trial credits are the contract's
  figure on every plan. A test clock ends a trial with and without a
  working card.
- **Done when**: Both test-clock runs end in the right state.
- **Rollback**: Set the trial length to zero in the contract.

### B12. Billing screens

- **Repository**: `ai-cxo`. **Zone**: yellow. **Depends on**: B6, B9.
- **Goal**: The owner manages money without leaving the console, except
  to Stripe's own pages.
- **Files**: `apps/console/src/pages/account/` (billing, usage, plan
  picker), banners.
- **Steps**: The Billing and Usage rows of section 5.2 of the
  product-surfaces document, and the states of section 5.3.
- **Tests**: Component tests for each state. The mock mode has fixtures
  for trial, active, past due, read-only, suspended and out of credits.
- **Done when**: Each state is reachable in mock mode and looks right on
  a phone and a desktop.
- **Rollback**: Revert.

### B13. Product mail

- **Repository**: `ai-cxo`. **Zone**: yellow. **Depends on**: B7, T13.
- **Goal**: Every lifecycle moment has a clear message.
- **Files**: `mail_kit/` messages and previews, `saas_mail.py` (new).
- **Steps**: The table of section 7 of the product-surfaces document,
  rendered by the carried kit with a Run CxO brand. Each message:
  subject, text part, HTML part, a preview fixture, and a send-once
  key. CI uses `lx-software-ltd/actions/mail-preview`. Do not introduce
  a second mail renderer.
- **Tests**: The kit's preview tests. A send-once test per message.
- **Done when**: The preview gallery shows every message.
- **Rollback**: Revert.

### B14. Tax and invoices

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: B5.
- **Goal**: Tax is collected where the owner is registered.
- **Steps**:
  1. **Owner**, with a tax adviser: the head-office address, the
     registrations, the product tax code, inclusive or exclusive prices.
  2. The bootstrap script sets the tax code on products and the tax
     behaviour on prices from the contract.
  3. Checkout already has automatic tax and tax id collection on.
  4. Receipts and invoice mail are turned on in Stripe.
- **Tests**: A sandbox checkout from an address in a registered place
  shows tax; from elsewhere shows none.
- **Done when**: Both sandbox checkouts behave as the adviser expects.
- **Rollback**: Turn automatic tax off in the contract.

### B15. Plan changes

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: B7, B2, B9.
- **Goal**: Moving between plans is safe in both directions.
- **Steps**:
  1. **Verify** that the portal applies upgrades at once and downgrades
     at period end. If not, the backend creates a subscription schedule.
  2. On upgrade: entitlements widen at once; grant the pro-rata credit
     difference.
  3. On downgrade taking effect: the over-limit table of section 8.3 of
     the billing document.
  4. A "what will change" preview before a downgrade, listing what goes
     over the limit.
- **Tests**: Each row of the over-limit table. Upgrade then downgrade
  returns to the same stored settings.
- **Done when**: A staging board goes Starter, Scale, Starter with test
  clocks and loses no data.
- **Rollback**: Hide plan switching in the portal configuration.

### B16. Operator overrides

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: B2.
- **Goal**: The operator can make an exception, with a record.
- **Files**: `saas_entitlements.py`, `tools/board_admin.py`.
- **Steps**:
  1. `override set|clear` in the tool: key, value, reason, expiry.
  2. Each change is audited and triggers a resolve.
  3. The `comp` plan for tenant zero and its pack entitlement.
  4. Expired overrides are removed by the daily job.
- **Tests**: An override wins over the plan, loses to a kill switch, and
  stops at its expiry.
- **Done when**: Tenant zero runs on `comp` with `ext.siutindei`.
- **Rollback**: Clear the overrides.

---

## Phase 5, sales channel

### S1. Product site scaffold

- **Repository**: `ai-cxo`. **Zone**: green. **Depends on**: F6.
- **Goal**: The site's structure, with pre-rendering and checks.
- **Files**: `apps/site/src/` (pages, components, `content/site.json`,
  CSS), `scripts/prerender.ts`, `scripts/site-seo.ts`, tests.
- **Steps**:
  1. Routes for the site map of section 2.2 of the product-surfaces
     document, each from content JSON.
  2. The pre-render, sitemap, robots and JSON-LD scripts, copied from
     `apps/public_www` and trimmed.
  3. Shared header, footer and call-to-action components.
  4. A build check: one `<h1>`, a title, a description and a canonical
     URL on every route.
- **Tests**: `npm run lint`, `npm test`, `npm run build`.
- **Done when**: Every route renders with placeholder copy.
- **Rollback**: Revert.

### S2. Pricing page from the plan contract

- **Repository**: `ai-cxo`. **Zone**: green. **Depends on**: S1, B1.
- **Goal**: The page cannot disagree with what the backend enforces.
- **Steps**: Section 2.3 of the product-surfaces document.
- **Tests**: A build test fails when a shown key has no label. A test
  renders both intervals and compares each price with the contract.
- **Done when**: Changing a price in the contract changes the page with
  no other edit.
- **Rollback**: Revert.

### S3. Product, executive and use-case pages

- **Repository**: `ai-cxo`. **Zone**: green. **Depends on**: S1, T13.
- **Goal**: A visitor understands the product without a call.
- **Steps**:
  1. Home, how it works, staff, about.
  2. Eight executive pages from the persona templates and one sample
     exchange each, taken from the demo board.
  3. Real console captures from the demo, not drawings.
  4. Every claim checked against the plan table and the copy rules.
- **Tests**: The build check. A link checker.
- **Done when**: The owner has read every page and signed off the copy.
- **Rollback**: Revert.

### S4. Legal pages

- **Repository**: `ai-cxo`. **Zone**: green. **Depends on**: S1.
- **Goal**: The documents a customer accepts exist and are versioned.
- **Steps**:
  1. **Owner** and counsel supply the text for each row of section 8 of
     the product-surfaces document.
  2. Each page carries a version and a date. The terms version is what
     sign-up records.
  3. The sub-processor list is generated from a small data file.
- **Done when**: Every legal route has final text, not a placeholder. The
  site refuses to build for production with a placeholder legal page.
- **Rollback**: Revert.

### S5. Live demo

- **Repository**: `ai-cxo`. **Zone**: yellow. **Depends on**: L7, B3.
- **Goal**: Anyone can use a full board without an account.
- **Files**: `apps/console/src/mock/demo/` fixtures, the demo banner, a
  build target, hosting.
- **Steps**: Section 2.4 of the product-surfaces document.
- **Tests**: The browser smoke against the demo build. A test that the
  fixtures contain no name, address or domain from tenant zero.
- **Done when**: `demo.<product-domain>` works with the network tab
  showing no API call.
- **Rollback**: Take the host down.

### S6. Analytics and consent

- **Repository**: `ai-cxo`. **Zone**: green. **Depends on**: S1.
- **Goal**: The funnel can be measured, lawfully.
- **Steps**: Section 2.6 of the product-surfaces document.
- **Tests**: No analytics request before consent.
- **Done when**: A test visit shows each event once.
- **Rollback**: Remove the tag.

### S7. Search, pre-render and machine-readable files

- **Repository**: `ai-cxo`. **Zone**: green. **Depends on**: S3.
- **Goal**: The site can be found and read by people and by machines.
- **Steps**: Sitemap, robots, `llms.txt`, JSON-LD per page type, social
  images, redirects from `/signup` and `/login`.
- **Tests**: The SEO script's checks.
- **Done when**: Every route passes them.
- **Rollback**: Revert.

### S8. Link from `lx-software.com`

- **Repository**: `lx-software`. **Zone**: green. **Depends on**: launch.
- **Goal**: The consulting site points to the product.
- **Steps**: Edit the project card in `apps/public_www/src/content/site.json`
  through the page skill. Link to the product site.
- **Tests**: That app's lint, tests and build.
- **Done when**: The card links to the live site.
- **Rollback**: Revert.

### S9. Onboarding wizard

- **Repository**: `ai-cxo`. **Zone**: yellow. **Depends on**: B8, T13.
- **Goal**: A new customer sees their own company in the board within
  minutes.
- **Files**: `apps/console/src/pages/onboarding/`, `saas_onboarding.py`
  (new), routes.
- **Steps**: The eight steps of section 4 of the product-surfaces
  document. The brief draft is a job with a cost ceiling, paid by the
  platform. The last step activates the board.
- **Tests**: Each step saves and resumes. A site that cannot be fetched
  still yields a brief. The first stand-up works on the lowest plan with
  no connector.
- **Done when**: A new staging customer completes the wizard and reads a
  stand-up about their own company.
- **Rollback**: A flag sends new boards straight to settings.

### S10. Help pages

- **Repository**: `ai-cxo`. **Zone**: green. **Depends on**: S1.
- **Goal**: Common questions have an answer a customer can find.
- **Steps**: One page per console section, per connector as it ships,
  plus billing, credits, roles, export and deletion. Help links in the
  console.
- **Done when**: Every console section links to a page that exists.
- **Rollback**: Revert.

### S11. Status page

- **Repository**: `ai-cxo`. **Zone**: green. **Depends on**: T18.
- **Goal**: Customers can tell an outage from their own problem.
- **Steps**: A hosted status page on infrastructure apart from the
  product. Components: console, API, background work, mail, billing.
  The incident runbook says who posts.
- **Done when**: A test incident has been posted and resolved.
- **Rollback**: None needed.

---

## Phase 6, connectors

Each connector follows the same shape: a card, a connect flow, a
verification, a health check on a schedule, a help page, an entitlement,
and tests with a fake provider. Launch does not wait for any of them.

### K1. Connector framework and screen

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: T4, B3.
- **Goal**: One way to add a connector.
- **Files**: `saas_connectors.py` (new), connector routes, the Connectors
  screen, a `add-connector` skill.
- **Steps**:
  1. A registry: id, fields, secret fields, scopes, connect method (form
     or OAuth), verify function, the tools it enables, the entitlement.
  2. Routes: list, connect, verify, disconnect. OAuth state is signed and
     carries the board id.
  3. A weekly health check per connected connector. Two failures mail
     the owner.
  4. The existing config-gap list reads connector status.
- **Tests**: A connector for A is invisible to B. Disconnect removes the
  credential. OAuth state for A is refused on B.
- **Done when**: The `openrouter` own-key connector works through it.
- **Rollback**: Revert.

### K2. GitHub App

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: K1.
- **Goal**: A customer connects repositories without pasting a token.
- **Steps**:
  1. **Owner**: register a GitHub App for the product with the
     permissions the `github` tool uses today.
  2. Install flow from the console; store the installation id.
  3. Mint short-lived installation tokens on demand; cache per board.
  4. `board_github` takes its repository and token from the connector.
- **Tests**: Fake GitHub. Read and propose paths. An uninstalled app
  reports unhealthy.
- **Done when**: A staging board lists issues of a test repository.
- **Rollback**: Hide the card.

### K3. Google sign-in for analytics and Search Console

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: K1.
- **Goal**: The `web` tool reads a customer's own analytics.
- **Steps**:
  1. **Owner**: a Google Cloud project, an OAuth consent screen, and
     Google's verification for the read-only analytics and Search Console
     scopes. This review takes time; start early.
  2. OAuth with offline access; store the refresh token; pick a property
     and a site.
  3. `board_web` and `board_search` use the connector. Tenant zero keeps
     its service account.
- **Tests**: Fake Google. Token refresh. Revoked consent reports
  unhealthy.
- **Done when**: A staging board reads sessions for a test property.
- **Rollback**: Hide the card.

### K4. Custom sending domain

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: K1, T16, H9.
- **Goal**: A board can send as the customer, and third-party mail is
  isolated per board.
- **Steps**:
  1. Create an SES identity for the customer's domain through the API;
     show the DNS records; poll verification.
  2. **Verify** SES tenant isolation and use it if it fits.
  3. A configuration set and a suppression list per board.
  4. Daily caps by plan. Complaint-rate thresholds pause third-party
     sending for that board.
  5. Enables `newsletter` and `outreach`.
- **Tests**: Unverified domain cannot send. A complaint suppresses the
  address for that board only. A paused board cannot send to third
  parties and can still mail its members.
- **Done when**: A staging board sends from a verified test domain.
- **Rollback**: Fall back to the product mailbox.

### K5. Meta

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: K1, T17.
- **Goal**: A customer connects a Page, Instagram and WhatsApp.
- **Steps**:
  1. **Owner**: business verification and app review for the permissions
     the `meta` tool uses. Outside the owner's control; plan for delay.
  2. Facebook Login for Business to obtain a Page token; store per
     board; write the `EXT#` routing rows.
  3. WhatsApp through embedded sign-up, if the app is approved for it.
  4. The publish gate stays: a post needs the owner's approval.
- **Tests**: Fake Graph API. Webhook routing. Token expiry.
- **Done when**: A staging board reads a test Page's inbox.
- **Rollback**: Hide the card.

### K6. Research on the product's key

- **Repository**: `ai-cxo`. **Zone**: yellow. **Depends on**: T4, B9.
- **Goal**: Research works for every board with nothing to connect.
- **Steps**: Platform keys for search and places; cost per call recorded
  and burned as credits; a per-board daily cap.
- **Tests**: The cap. The credit burn.
- **Done when**: A new board can research on day one.
- **Rollback**: Set the tool's ceiling to `off` in the contract.

### K7. Finance from Stripe, read-only

- **Repository**: `ai-cxo`. **Zone**: yellow. **Depends on**: K1.
- **Goal**: The CFO can read revenue for a customer who uses Stripe.
- **Steps**: A restricted read-only key entered by the customer;
  a general `finance` tool with read ops for revenue, subscriptions and
  churn; context blocks for the CFO.
- **Tests**: Fake Stripe. The key cannot write.
- **Done when**: A staging board reports a sandbox account's revenue.
- **Rollback**: Hide the card.

### K8. Metrics push API

- **Repository**: `ai-cxo`. **Zone**: yellow. **Depends on**: T15.
- **Goal**: Any customer can give the board its numbers.
- **Steps**: `POST /v1/partner/boards/{id}/metrics` with named series and
  dated values; a general `product` tool that reads them; scoreboard rows
  from them.
- **Tests**: Series limits. A pushed number appears on the scoreboard.
- **Done when**: A script pushes a week of numbers and the stand-up
  quotes them.
- **Rollback**: Revert.

### K9. AWS read role

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: K1.
- **Goal**: The `aws` and `security` tools read a customer's account.
- **Steps**: A template the customer deploys that creates a read-only
  role trusting the product's account with an external id unique to the
  board; assume it per call; cache per board.
- **Tests**: The wrong external id is refused. The role cannot write.
- **Done when**: A staging board reads cost for a test account.
- **Rollback**: Hide the card.

### K10. Engineering runner for a customer repository

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: K2.
- **Goal**: The `code` tool leaves the pack and works on any repository.
- **Steps**:
  1. A design document first. The runner today dispatches named workflows
     in one repository. A general runner needs: where the agent runs,
     whose model credits it uses, how the customer installs the
     workflows, and what it may merge.
  2. Build only after the owner accepts the design.
- **Done when**: The design is accepted. The build is its own package
  set.
- **Rollback**: None.

### K11. App stores

- **Repository**: `ai-cxo`. **Zone**: yellow. **Depends on**: K1.
- **Goal**: The `stores` tool reads a customer's apps.
- **Steps**: App Store Connect key and Google Play service account
  entered by the customer; verify; cache refresh per board.
- **Tests**: Fake stores.
- **Done when**: A staging board reads a test app's ratings.
- **Rollback**: Hide the card.

---

## Phase 7, scale

### H1. Load harness

- **Repository**: `ai-cxo`. **Zone**: yellow. **Depends on**: T11, B2.
- **Goal**: Measured capacity, not estimated.
- **Files**: `tools/loadtest/`, a fake model endpoint.
- **Steps**:
  1. A fake model server that answers after a set delay with a set size.
  2. A script that creates N synthetic boards in a load environment and
     drives a day of activity in an hour: stand-ups, chats, staff tasks,
     ticks.
  3. Record: queue age, job duration, concurrency, throttles, table
     throttles, dispatcher lag, cost.
  4. Runs at 100, 1,000 and the target count.
- **Done when**: A report replaces the estimates in section 11 of the
  architecture document, and every alarm threshold is set from it.
- **Rollback**: Delete the load environment.

### H2. Adaptive tick

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: T11, H1.
- **Goal**: An idle board costs almost nothing.
- **Steps**: Section 5.5 of the architecture document. `request_tick` at
  every place that creates work.
- **Tests**: Work created at any point is picked up within five minutes.
  An idle board ticks at the idle rate.
- **Done when**: H1 re-run shows the tick share of invocations fall.
- **Rollback**: A flag restores the fixed five minutes.

### H3. Quotas and concurrency plan

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: H1.
- **Goal**: No limit in section 15 of the architecture document is
  reached by surprise.
- **Steps**: **Owner** files the quota requests H1 shows are needed. Set
  each queue's concurrency limit from H1. Alarm at 70 percent of each
  quota.
- **Done when**: Every row of that table has a measured headroom.
- **Rollback**: None needed.

### H4. Second cell

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: H1.
- **Goal**: Growth past one cell, or a customer on its own, is a
  configuration change.
- **Steps**: CDK takes a list of cells. Provisioning picks a cell by a
  rule. A tool moves a board between cells with the tenant-zero copy
  logic.
- **Tests**: A board in `c2` is isolated from `c1` and works.
- **Done when**: Staging runs two cells.
- **Rollback**: Stop assigning boards to the new cell.

### H5. Operator console

- **Repository**: `ai-cxo`. **Zone**: yellow, with its API routes red.
  **Depends on**: B16, T18.
- **Goal**: The operator runs the product without scripts.
- **Steps**: Section 6 of the product-surfaces document. Its own user
  pool, its own route class, every action audited.
- **Tests**: A customer token is refused on every operator route.
  Break-glass writes an audit row the customer can see.
- **Done when**: Every action `tools/board_admin.py` offers is in the
  console.
- **Rollback**: Keep using the tool.

### H6. Backup, restore and per-board restore

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: T7.
- **Goal**: Data loss is recoverable, for the platform and for one board.
- **Steps**:
  1. Point-in-time recovery and bucket versioning are on from the start.
  2. A runbook and a tool: restore the table to a side table at a time,
     then copy one board's rows back.
  3. A drill in staging, timed.
- **Done when**: The drill restores one board to an hour earlier without
  touching another.
- **Rollback**: None needed.

### H7. Security review and threat model

- **Repository**: `ai-cxo`. **Zone**: green. **Depends on**: T14, B7.
  Before the first paying customer.
- **Goal**: An outside view of the controls in section 13 of the
  architecture document.
- **Steps**: A written threat model: cross-board access, prompt
  injection through mail and web, webhook forgery, credential theft,
  billing abuse, sign-up abuse. A review by someone who did not build it.
  Fix or accept each finding in writing.
- **Done when**: No open finding rated high.
- **Rollback**: None.

### H8. Cost per board

- **Repository**: `ai-cxo`. **Zone**: yellow. **Depends on**: B9, T18.
- **Goal**: The owner knows the margin on every board and every plan.
- **Steps**: A daily job: model cost from the ledger; an AWS estimate
  from job seconds, requests and stored bytes; revenue from the
  subscription mirror. Stored per board per day.
- **Done when**: The numbers for tenant zero match its real bill within
  an agreed tolerance.
- **Rollback**: Disable the job.

### H9. Abuse controls

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: B4. The
  sign-up parts before launch; the mail parts before K4.
- **Goal**: The product is not a cheap way to send spam or burn model
  credits.
- **Steps**: Sign-up rate limits and a block list for disposable mail
  domains. A card required for a trial. Third-party mail caps by plan
  and by board age. Complaint thresholds. An operator pause.
- **Tests**: Each limit.
- **Done when**: Each control has been triggered once in staging.
- **Rollback**: Loosen the limits.

### H10. Data export and deletion on request

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: T6, T7.
  Before the first paying customer.
- **Goal**: A customer can take their data and have it removed.
- **Steps**: The export and deletion jobs of section 4.5 of the
  architecture document. The suffix-coverage test. A receipt.
- **Tests**: After deletion, a scan finds no item, object, credential,
  schedule or routing row for the board. Another board is untouched.
- **Done when**: Both jobs have run on a staging board with real-sized
  data.
- **Rollback**: Deletion has none. It asks for the board's name to be
  typed, and waits 24 hours before it runs.
