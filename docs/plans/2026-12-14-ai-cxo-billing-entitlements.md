# Plan: AI CxO billing, plans and entitlements

**Status**: Draft. Part of the [AI CxO programme](2026-12-14-ai-cxo-programme.md).
**Zone**: This document is green. Almost everything it describes is red in `ai-cxo` and it approves none of it.

How a customer pays, what a plan gives, how the code knows, and what
happens when payment stops.

Prices and limits here are placeholders. They are set after F7 measures
what each feature costs in model spend on tenant zero. Both repositories
that hold this plan are public; the real price list lives in
`contracts/plans.json` in the private repository.

Facts about Stripe marked **verify** must be checked against Stripe's
current documentation in the package that relies on them. The Stripe
planning skill asks for `stripe tools plan` to be run before integration
code is written. F5 does that, and its output overrides this document where
they differ.

## 1. What is sold

- A **subscription** belongs to an organisation. It has one plan and one
  interval, monthly or yearly.
- A plan includes one board, a set of features, and an allowance of model
  credits each month.
- **Top-ups** are one-off purchases of extra credits.
- **Extra boards** are an add-on on the top plan, after launch.
- An **enterprise** tier is sold by conversation, with a custom price and
  overrides.

One Stripe customer per organisation. One Stripe subscription per
organisation. Billing currency USD (decision D8).

## 2. Plans

Three self-serve plans form a ladder a customer can understand in one
line each:

| Plan | One line | The board may |
| --- | --- | --- |
| Starter | A board that advises | Read and talk. Nothing is done for you |
| Growth | A board with staff that prepares work | Draft and propose. You approve every action |
| Scale | A board that runs things | Act within the limits you set, with holds and a trust ramp |

That ladder is the existing global tool mode: `readOnly`, `propose`, `act`.

Placeholder values:

| Entitlement | Starter | Growth | Scale |
| --- | --- | --- | --- |
| Price per month, USD | 49 | 149 | 399 |
| Price per year, USD | 490 | 1,490 | 3,990 |
| `boards.max` | 1 | 1 | 3 |
| `users.max` | 1 | 5 | 20 |
| `personas.max` | 3 | 8 | 8 |
| `meetings.standup` | Yes | Yes | Yes |
| `meetings.deepDive` | No | Yes | Yes |
| `meetings.strategyReview` | No | Yes | Yes |
| `meetings.perMonth` | 30 | 120 | No limit |
| `review.dailyMemo` | Yes | Yes | Yes |
| `tools.globalModeMax` | `readOnly` | `propose` | `act` |
| `staff.enabled` | No | Yes | Yes |
| `staff.maxActiveSeats` | 0 | 5 | 15 |
| `staff.maxRunningTasks` | 0 | 2 | 6 |
| `staff.seniorTier` | No | No | Yes |
| `autonomy.holds` | No | No | Yes |
| `autonomy.ramp` | No | No | Yes |
| `autonomy.decisionRights` | No | No | Yes |
| `connectors.max` | 1 | 4 | No limit |
| `mail.inbound` | No | Yes | Yes |
| `mail.thirdParty` | No | Yes | Yes |
| `mail.customDomain` | No | No | Yes |
| `ai.monthlyCredits` | 1,500 | 6,000 | 20,000 |
| `ai.dailyCapUsd` | 2 | 6 | 20 |
| `ai.modelTier` | `standard` | `standard` | `premium` |
| `ai.byok` | No | No | Yes |
| `api.partnerKeys` | 0 | 1 | 5 |
| `retention.days` | 90 | 365 | 730 |
| `support.level` | `help-centre` | `email` | `priority` |

Tool ceilings per plan, as the highest level a tool may reach:

| Tool | Starter | Growth | Scale |
| --- | --- | --- | --- |
| `board` | `act` | `act` | `act` |
| `research` | `read` | `read` | `read` |
| `web` | `read` | `read` | `read` |
| `intel` | `off` | `read` | `read` |
| `staff` | `off` | `act` | `act` |
| `mail` | `off` | `propose` | `act` |
| `github` | `off` | `propose` | `act` |
| `content` | `off` | `propose` | `act` |
| `newsletter` | `off` | `propose` | `act` |
| `stores` | `off` | `read` | `act` |
| `meta` | `off` | `off` | `act` |
| `outreach` | `off` | `off` | `act` |
| `aws` | `off` | `off` | `propose` |
| `security` | `off` | `off` | `propose` |

`board` is `act` on every plan because it writes only the board's own
records. Pack tools (`catalog`, `finance`, `product`, `code`) are `off`
unless `ext.<pack>` is on. A tool appears on a plan only once its connector
ships (phase 6). Until then the pricing page does not name it.

## 3. The entitlement contract

One file, `contracts/plans.json`, is the source for the backend, the
console, the pricing page and the Stripe catalogue. It is synced the way
the other contracts are.

```json
{
  "version": 1,
  "currency": "usd",
  "trial": { "days": 14, "credits": 500, "requiresCard": true },
  "credits": { "perUsdOfModelCost": 130 },
  "keys": {
    "personas.max": { "type": "int", "merge": "min" },
    "staff.enabled": { "type": "bool", "merge": "and" },
    "tools.globalModeMax": { "type": "level", "order": ["readOnly", "propose", "act"], "merge": "min" },
    "tools.max.mail": { "type": "level", "order": ["off", "read", "propose", "act"], "merge": "min" },
    "ai.modelTier": { "type": "enum", "order": ["standard", "premium"], "merge": "min" }
  },
  "plans": [
    {
      "id": "starter",
      "name": "Starter",
      "rank": 1,
      "public": true,
      "prices": {
        "month": { "lookupKey": "aicxo_starter_month_v1", "unitAmount": 4900 },
        "year": { "lookupKey": "aicxo_starter_year_v1", "unitAmount": 49000 }
      },
      "entitlements": { "personas.max": 3, "staff.enabled": false }
    }
  ],
  "addons": [
    { "id": "credits-2500", "kind": "credits", "credits": 2500, "lookupKey": "aicxo_credits_2500_v1", "unitAmount": 2500 }
  ]
}
```

Rules:

- Every key has a type and a merge rule. The sync script fails on a plan
  that sets an unknown key or leaves a known key unset.
- `-1` means no limit for an integer key.
- A plan is never edited in place once a customer is on it. A change of
  price or limits is a new version: a new lookup key, and `version` goes
  up. Existing subscribers keep the old price until they are moved.
- Non-public plans exist: `comp` for tenant zero and friends, `enterprise`
  as a base for overrides.
- Stripe's own entitlements feature was considered. It models switches,
  not numbers or levels, and would make a second source of truth. It is
  not used.

## 4. Three layers of flags

"Feature flag" means three different things here. They are kept apart.

| Layer | Question it answers | Who sets it | Where it lives | Example |
| --- | --- | --- | --- | --- |
| Entitlement | Has this customer paid for it | The plan, through billing | `plans.json`, resolved to `ORG#…/ENT` | Staff on Growth and up |
| Override | Is this customer an exception | An operator, with a reason and an expiry | `ORG#…/OVERRIDE#<key>` | A beta of a connector for one customer. Tenant zero's pack |
| Release flag | Is this code ready and safe | Engineering | `FLAG#<name>` in the control table, and deploy-time kill switches | A new meeting engine at 10 percent of boards. `BOARD_TOOLS_ENABLED` |

Resolution, for one board:

```
plan value
  -> replaced by an unexpired override, if any
  -> capped by release flags and kill switches (merge rule of the key)
  -> capped by what the owner chose in settings
= effective value
```

This extends what the engine already does for tool levels, which is the
minimum of the seat's level, the manager's level and the global mode.

- `saas_entitlements.resolve(org)` computes the first two steps and writes
  `ENT`. It runs on every billing event and every override change.
- `saas_entitlements.get(key)` reads the bound board's resolved value and
  applies the release cap. It is the only function the engine calls.
- Settings keep what the owner chose. The cap is applied on read. An
  upgrade therefore restores the earlier behaviour with no migration, and a
  downgrade deletes nothing.

Release flags have four states: off, on, a percentage of boards by hash of
the board id, or a list of boards. `saas_flags.is_on(name)` reads them,
cached for 60 seconds.

## 5. Where entitlements are enforced

Enforced in the backend. The console only reflects it.

| Entitlement | Enforcement point | Behaviour when exceeded |
| --- | --- | --- |
| Board status | `saas_router`, `saas_jobs` | Suspended: 402 on everything but billing and export; jobs dropped. Read-only: 402 on writes; scheduled jobs not enqueued |
| `tools.globalModeMax` | `board_tools_core.global_cap` | The cap is the lower of the setting and the plan |
| `tools.max.<tool>` | `board_tools_core.effective_level`, `board_tools.available_ops` | The tool is clamped, or absent from the model's tool list |
| `personas.max` | The members routes, and `board_personas` when it lists active personas | The first N by contract order stay active unless the owner picks |
| `meetings.deepDive`, `meetings.strategyReview` | `board_meeting.handle_meeting_post`, the schedule rows | 402 for a manual start. No schedule row |
| `meetings.perMonth` | `board_meeting.handle_meeting_post` and the scheduled start | 429 with the reset date |
| `staff.enabled` | `board_staff.create_task` and the existing "Staff is disabled" checks | Existing 409 path, with the plan as the reason |
| `staff.maxActiveSeats` | The staff settings route | 402 on activating one more |
| `staff.maxRunningTasks` | `board_staff.drain_queue` | Tasks wait in the queue |
| `staff.seniorTier` | Model choice for a seat | Senior seats run on the desk tier |
| `autonomy.*` | `board_holds`, `board_ramp`, the decision-rights routes | The feature is off; every act asks |
| `connectors.max`, per-connector switches | The connector routes | 402 on connecting one more |
| `mail.inbound`, `mail.thirdParty`, `mail.customDomain` | Provisioning of the inbound address, `board_mail` send checks, the domain routes | No address. Sends to non-members refused. No domain |
| `ai.monthlyCredits`, `ai.dailyCapUsd` | `board_budget.check_budget` | The call is refused with a reason the caller shows |
| `ai.modelTier` | `board_budget.model_for` and the settings validator | A model outside the tier falls back to the tier's default |
| `ai.byok` | The `openrouter` connector route | 402 |
| `users.max` | The invitation route | 402 on one more invitation |
| `boards.max` | The board creation route | 402 |
| `api.partnerKeys` | The key routes | 402 on one more key |
| `retention.days` | TTL at write time | Applies to new rows only |
| `ext.<pack>` | `saas_ext` when it answers a hook | The pack does not exist for that board |

Two error shapes, so the console can react without parsing text:

```json
{ "code": "plan_required", "feature": "staff.enabled", "minPlan": "growth" }
{ "code": "quota_exceeded", "feature": "meetings.perMonth", "resetsAt": "2027-01-01T00:00:00Z" }
```

The console reads the effective entitlements from the manifest. A locked
feature is shown, greyed, with the plan that unlocks it. A feature behind a
release flag that is off is not shown at all.

A test walks the key list in `plans.json` and fails if a key has no
enforcement test.

## 6. Credits

Model spend is the cost of goods. Credits are how a plan bounds it.

- **Unit.** One credit is sold at USD 0.01. A call burns
  `ceil(cost in USD x perUsdOfModelCost)` credits. At 130, one dollar of
  model cost bills USD 1.30. That is a 30 percent markup. The margin is
  1.30 minus 1.00, divided by 1.30, about 23 percent. The rate lives in
  the contract.
- **Ledger.** `ORG#<orgId>` / `CREDITS#<periodStart>` holds three counters
  in thousandths of a credit: included, spent from included, and a pointer
  to the top-up balance. `ORG#<orgId>` / `TOPUP` holds bought credits that
  do not reset. Counters change only by atomic add.
- **Period.** A calendar month anchored on the day the subscription
  started, for both intervals. A yearly subscriber still gets credits each
  month. A daily lifecycle job opens the new period.
- **Burn order.** Included credits first, then top-ups.
- **Check.** `board_budget.check_budget` already runs before each model
  call. It gains two checks after the daily cap: the board is not
  suspended, and credits remain. The remaining balance is cached for 30
  seconds per organisation. An overdraw is bounded by the calls in flight.
- **Record.** After each call the cost is already written to the board's
  usage rows. The same code adds to the credit counter.
- **When credits run out.** Chat answers with a plain message and a link to
  top up. Scheduled work is skipped. The owner gets one mail per period.
  Staff tasks stay queued. Nothing is lost.
- **Top-up.** A Checkout session in payment mode for a credit pack. The
  balance rises when the payment event arrives.
- **Own key.** With `ai.byok` and a connected key, calls use the customer's
  key. Usage is recorded. Credits are not burned.
- **Backstop.** The board's OpenRouter key carries a provider-side limit a
  little above the plan's worst month. Section 8 of the architecture
  document.

When to move to metered billing through a metering vendor: when customers
ask to pay for what they use beyond the allowance each month without
buying packs by hand, or when plans differ mainly by usage. The Stripe
skill points to Metronome with Stripe subscriptions for that. It is a
later change to B9 and does not alter the ledger.

## 7. Stripe design

### 7.1 Objects

| Stripe object | One per | Notes |
| --- | --- | --- |
| Product | Plan, and each add-on | Carries a tax code (B14) |
| Price | Plan and interval | Found by lookup key. Never hard-coded ids |
| Customer | Organisation | Created by the backend at first checkout, with the organisation id in metadata. `STRIPE#CUS#<id>` maps back |
| Subscription | Organisation | One plan item. Later, an extra-board item with a quantity |
| Checkout Session | Purchase | Subscription mode for plans, payment mode for credit packs |
| Portal session | Visit | Payment method, invoices, plan change, cancel |

`tools/stripe_bootstrap.py` reads `plans.json` and creates what is missing:
products by a stable id in metadata, prices by lookup key. It is
idempotent. A changed amount creates a new price under a new lookup key and
never edits an existing price. It runs against the sandbox in CI and
against live by hand.

### 7.2 Rules from the Stripe skill

- Pin the API version in code. The skill names `2026-11-18.endive` at the
  time of writing. Use the version current when B5 starts.
- Use a client object, not a global key.
- Use a restricted key with only the permissions the code uses. Keep it in
  Secrets Manager.
- Do not pass `payment_method_types`. Let Stripe choose payment methods.
- Verify webhook signatures on the raw body.
- Find the organisation from the Stripe customer, not from metadata an
  event carries.
- Use separate sandboxes for staging and for CI.

### 7.3 Checkout

`POST /v1/app/orgs/{orgId}/checkout` with `{ plan, interval }`. Owner only.

1. Refuse if the organisation already has a live subscription. Plan changes
   go through the portal.
2. Create the Stripe customer if the organisation has none. Write the
   lookup row.
3. Create a Checkout session: subscription mode; one line item, the price
   found by lookup key; the customer; `client_reference_id` set to the
   organisation id; automatic tax on; tax id collection on; promotion codes
   allowed; the trial length if the organisation has never had a trial;
   consent to the terms required; success and cancel URLs on the console.
4. Return the session URL. The console redirects.

On return, the console shows "confirming payment" and polls
`GET /v1/app/orgs/{orgId}/subscription` until the status is trialing or
active. The webhook, not the return URL, is what grants access.

### 7.4 Portal

`POST /v1/app/orgs/{orgId}/portal`. Owner only. Returns a portal session
URL. The portal is configured once, by the bootstrap script, to allow:
update the payment method, see invoices, switch among the three plans and
two intervals, and cancel at the end of the period. Upgrades take effect
at once with proration. Downgrades take effect at the end of the period.
**Verify** that the portal configuration supports that split; if it does
not, downgrades are a subscription schedule created by the backend.

### 7.5 Webhooks

`POST /v1/hooks/stripe` verifies the signature, writes the event id and
type to the `billing` queue, and returns. `BillingFn` then:

1. Claims the event id with a conditional put. A duplicate stops here.
2. Fetches the event from Stripe by id.
3. Finds the organisation through the customer lookup row.
4. Fetches the current subscription from Stripe and writes what Stripe says
   now to `SUB`. Because it writes the current state and not the event's
   state, events arriving out of order do no harm.
5. Resolves entitlements, rewrites schedule rows, sets the status of the
   organisation's boards.
6. Writes an audit row.

| Event | Action beyond the steps above |
| --- | --- |
| `checkout.session.completed`, subscription mode | Provision the first board if there is none (section 9). Send the welcome mail |
| `checkout.session.completed`, payment mode | Add the credit pack to the top-up balance |
| `checkout.session.async_payment_succeeded` | As above, for delayed payment methods |
| `checkout.session.async_payment_failed` | Mail the owner |
| `customer.subscription.created`, `.updated` | None |
| `customer.subscription.deleted` | Start the read-only clock |
| `customer.subscription.trial_will_end` | Mail the owner three days before |
| `customer.subscription.paused`, `.resumed` | None |
| `invoice.paid` | Clear any past-due banner |
| `invoice.payment_failed` | Mail the owner with a portal link. Show a banner |
| `invoice.payment_action_required` | Mail the owner with the hosted invoice link |
| `charge.refunded` | Audit. If a credit pack was refunded, remove unspent credits from it |
| `charge.dispute.created` | Audit. Alert the operator. Set the boards read-only |
| `radar.early_fraud_warning.created` | Alert the operator |
| `customer.updated` | Refresh the billing email and country on `ORG#…/META` |

Events not in the table are acknowledged and ignored. The endpoint is
subscribed only to the events in the table.

## 8. Lifecycle

### 8.1 States

`SUB.status` mirrors Stripe. Access is derived from it.

| Stripe status | Access | Console |
| --- | --- | --- |
| None, `incomplete` | No board yet | Plan picker |
| `trialing` | Full, with trial credits | Days left |
| `active` | Full | |
| `past_due` | Full | Banner with a portal link |
| `paused` | Read-only | Banner |
| `unpaid`, `canceled`, `incomplete_expired` | Read-only, then suspended, then deleted | Banner with the dates |

Stripe's retry schedule is configured to cancel the subscription when the
last retry fails. From that moment (decision D9):

| Day | What happens | Mail |
| --- | --- | --- |
| 0 | Boards become read-only. Schedules stop. Credentials are kept | "Your board is paused" |
| 23 | | "Seven days until suspension" |
| 30 | Boards are suspended. Only billing and export work | "Suspended. Export your data" |
| 113 | | "Seven days until deletion" |
| 120 | The deletion job runs. A receipt is written | "Deleted" |

A new subscription at any point before day 120 restores full access, with
every setting as it was.

A cancellation by the customer takes effect at the end of the paid period
and then follows the same table.

### 8.2 Trial

- 14 days, once per organisation, on any plan, with a card (decision D6).
- Trial credits are small and fixed, whatever the plan.
- The trial ends early if the owner chooses "start my plan now".
- Without a card on file at the end, the subscription cancels and the
  table above applies.

### 8.3 Plan changes

| Change | When it applies | Credits |
| --- | --- | --- |
| Upgrade | At once | The difference in included credits for the rest of the period, pro rata |
| Downgrade | End of the paid period | The new allowance from the next period |
| Month to year | At once | Unchanged |
| Year to month | End of the paid year | Unchanged |

What happens to things over the new limit. Nothing is deleted.

| Over the limit | Result |
| --- | --- |
| Personas | The first N by contract order stay active. The owner can choose others. History stays |
| Active seats | Seats beyond the limit go inactive. Running tasks finish. Queued tasks wait |
| Tool levels | Clamped on read. The stored choice returns on upgrade |
| Autonomy features | Off. Every act asks |
| Members | Nobody is removed. No new invitations until under the limit |
| Boards | The newest boards beyond the limit become read-only until the owner picks |
| Connectors | Not disconnected. Calls through a connector the plan no longer has are refused. Credentials are kept for 30 days |
| Custom domain | Sending falls back to the product mailbox |
| Retention | The shorter window applies to new rows. Existing rows keep theirs |
| Partner keys | The newest keys beyond the limit are refused until the owner revokes some |

## 9. From payment to a board

```
site /pricing -> console /signup -> verify email -> create organisation
  -> pick plan -> Stripe Checkout -> return to console
       (webhook) -> SUB written -> entitlements resolved -> board provisioned
  -> onboarding wizard -> Today
```

`saas_provision.create_board(org, answers=None)`:

1. Allocate a board id. Write `BOARD#…/META` with status `onboarding`, the
   default cell, and the organisation's country to guess a time zone.
2. Write default settings, clamped by entitlements.
3. Mint the board's OpenRouter key with its limit. Store it.
4. Reserve the inbound address if the plan has one.
5. Write schedule rows, disabled until onboarding ends.
6. Write `ORG#…/BOARD#…`.

Each step is a conditional write keyed by the board id, so a retry
continues where it stopped. The saga records its step on the board row. A
board stuck in a step for ten minutes raises an alarm.

Onboarding ends when the wizard's last step sets the status to `active`
and enables the schedules. The wizard is in the product-surfaces document.

## 10. Tax and invoices

- Stripe Tax needs a head-office address, at least one active
  registration, a tax code on each product and a tax behaviour on each
  price. Which registrations the owner needs, and the right product tax
  code for this service, are questions for a tax adviser. An agent must not
  guess a tax code.
- Prices are exclusive of tax by default.
- Business customers can enter a tax id at checkout.
- Stripe sends receipts and hosts invoices. The console links to them. The
  product does not render invoices of its own.
- If the owner prefers not to file tax in each place, a merchant-of-record
  service is the alternative (decision D3). It replaces sections 7 and 10
  and keeps sections 2 to 6 and 8.

## 11. Tests

- Unit: the resolver for every merge rule; every enforcement point for
  allowed, refused and clamped; the credit ledger under concurrent adds.
- Contract: every key in `plans.json` has an enforcement test and a row on
  the pricing page or an explicit "not shown".
- Webhook: signature failure; duplicate; out of order; unknown customer;
  event for a deleted organisation.
- Stripe sandbox with test clocks: trial to paid; trial without payment;
  renewal; failed payment through every retry to cancel; recovery during
  retries; upgrade mid-period; downgrade at period end; cancel and
  resubscribe on day 10 and on day 40; credit pack; refund of a credit
  pack; dispute.
- End to end in staging: the path in section 9 in a browser, with a test
  card.

## 12. Not in this plan

- Coupons beyond Stripe promotion codes.
- Referral or affiliate schemes.
- Per-seat pricing. Members are a limit, not a line item.
- Multiple currencies.
- Invoicing by bank transfer for self-serve plans.
- Reseller or white-label arrangements.
