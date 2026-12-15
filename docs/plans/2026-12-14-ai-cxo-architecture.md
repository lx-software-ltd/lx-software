# Plan: AI CxO architecture and stack assessment

**Status**: Draft. Part of the [AI CxO programme](2026-12-14-ai-cxo-programme.md).
**Zone**: This document is green. It describes red and yellow work and approves none of it.

This document answers two questions. Is the current stack fit to run many
boards? What does the target look like, in enough detail to build?

Numbers marked **estimate** come from stated assumptions, not from a load
test. Facts about a provider marked **verify** must be checked against the
provider's current documentation before the package that relies on them.

## 1. Target at a glance

```
            visitor                     member                  partner / agent
               |                          |                          |
        product site (S3 + CDN)     console (S3 + CDN)          API key
               |                          |                          |
               +-----------+--------------+--------------------------+
                           |
                   CDN + web firewall
                           |
                 API Gateway HTTP API (4 greedy routes)
                 /v1/app   /v1/partner   /v1/hooks   /v1/public
                           |
                        ApiFn  ---- control table (accounts, orgs, plans,
                           |         board directory, credentials, due index)
                           |
         +-----------------+------------------+
         |                 |                  |
     SQS chat         SQS meetings        SQS staff      SQS ingest   SQS billing
         |                 |                  |              |             |
     WorkerFn          WorkerFn           WorkerFn       WorkerFn     BillingFn
         |                 |                  |              |             |
         +--------+--------+------------------+--------------+             |
                  |                                                        |
        board table + bucket (one cell)                               Stripe API
                  |
        OpenRouter, SES, customer connectors

     EventBridge rule (1 minute) -> DispatcherFn -> due index -> SQS
     SES inbound -> S3 -> MailInFn -> SQS ingest
     Stripe -> /v1/hooks/stripe -> SQS billing
```

One code bundle. Several Lambda functions built from it, each with its own
event source, timeout, memory and concurrency limit.

## 2. Is the current stack fit for purpose

Yes, with changes. The workload decides it: a board is idle most of the day,
then makes a burst of model calls that each wait many seconds on a network
reply. That is bursty, I/O-bound and per-tenant sparse. Pay-per-use compute
and a key-value store with per-request billing suit it. A fleet of servers
sized for the peak would sit idle.

| Part | Today | Verdict | Change | Revisit when |
| --- | --- | --- | --- | --- |
| Python 3.12 on Lambda, arm64 | One function, 1536 MB, 300 s | Keep | Split into API, workers, dispatcher, billing, mail-in. Size each | Worker Lambda cost passes about 15 percent of revenue, or steady concurrency passes 60 percent of the account quota. Then run the same worker entry point in containers that hold many model calls each |
| Lambda calling itself for background work | `board_async.invoke_async`, recursion allowed | Replace | SQS queues with dead-letter queues and a concurrency limit per queue | Not expected |
| DynamoDB, single table, on demand | `lxsoftware-admin-records`, one index | Keep | A control table and a board table per cell. Same key layout | An index with all attributes doubles write cost. Narrow the projection if writes dominate the bill |
| S3 | One private bucket, `board/<key>/` | Keep | A bucket per cell. Every key under the board's prefix | Not expected |
| EventBridge Scheduler, about 15 schedules per board | Fixed in CDK, Hong Kong time | Replace | A due index in the control table and one dispatcher on a one-minute rule. No AWS resource per board | Not expected |
| API Gateway HTTP API | 239 routes of a 300 quota | Keep | Four greedy routes. Routing in the Lambda | A need for streamed replies. Then add a function URL with response streaming for chat only |
| Cognito | Google only, allow-list | Keep | A new pool with self sign-up. Organisations and roles in DynamoDB | Enterprise demand for single sign-on at volume |
| Secrets Manager | 11 secrets for one board | Keep for platform secrets only | Board credentials go to DynamoDB, encrypted with KMS | Not expected |
| SES | One identity set, one rule set | Keep | Product domain, per-board inbound address, configuration sets. The account already has production access | A board's mail hurts shared reputation. Then isolate that board on its own identity |
| OpenRouter | One key, one budget | Keep | A key per board with a provider-side limit. Credits metered per board | An outage or a rate limit that affects all boards at once. Then add a direct provider path behind the same client |
| CDK in TypeScript | One stack family | Keep | New app in the same account, same bootstrap, region from `AWS_REGION` | Not expected |
| React, Vite, Bootstrap | Admin console tab | Keep | New console app from the same components | Not expected |
| CloudWatch logs and alarms | Tuned to one board | Keep | Board id on every log line. Metrics per queue and per plan | A need for per-board dashboards at scale. Then export to a store built for it |
| No relational database | None | Keep none | Stripe is the source of truth for billing. The control table mirrors it | Reporting needs joins. Then export DynamoDB to S3 and query there |

What makes this safe to say:

- **Tenant keys exist already.** Every item is `BOARD#<key>#<suffix>`. Every
  index partition is built through the same function. No table redesign.
- **Background steps are already idempotent.** Meeting phases and staff steps
  claim their work with a conditional write. A queue that delivers twice
  does no harm.
- **Requests are already short.** Chat is a job with polling, so the
  30-second gateway limit is not in the way.
- **Limits are already per board.** Budgets, running tasks, steps per task
  and loop rounds are settings, not constants of the deployment.

What it does not prove: nobody has run two boards, or a thousand. Phase 2
proves two. Phase 7 proves the target count.

## 3. Tenancy model

```
User --(membership, role)--> Organisation --(owns)--> Board
                                  |
                             Subscription (Stripe) -> plan -> entitlements
```

- **User**: a Cognito identity. Key `USER#<sub>`.
- **Organisation**: the customer. Holds the Stripe customer, the
  subscription and the members. Id `o_` plus 20 lower-case base-32
  characters.
- **Board**: the isolation unit. Id `b_` plus 20 lower-case base-32
  characters. Tenant zero keeps `siuTinDei` so that no existing key is
  rewritten. A board id matches `^[A-Za-z0-9_]{3,40}$` and never contains
  `#`.
- **Membership**: user, organisation, role. Roles are owner, admin, member
  and viewer. At launch a member of an organisation can open every board the
  organisation owns.
- **Cell**: recorded on the board. Names the board table, the bucket and the
  queue set. Launch has one cell, `c1`.

Isolation is pooled: boards share tables and functions, and the application
keeps them apart. Section 13 lists the controls. A customer that needs a
table of their own gets a cell of their own, which the directory already
allows.

## 4. Data

### 4.1 Tables

| Table | Holds | Keys | Notes |
| --- | --- | --- | --- |
| `aicxo-<env>-control` | Users, organisations, memberships, invitations, subscriptions, entitlements, overrides, board directory, credentials, API keys, schedules, due index, webhook receipts, lookups | `pk`, `sk`, `gsi1pk`, `gsi1sk`, TTL `expiresAt` | Point-in-time recovery. Customer-managed key. Deletion protection |
| `aicxo-<env>-board-<cell>` | Everything inside a board, in today's layout | `pk`, `sk`, `gsi1pk`, `gsi1sk`, TTL `expiresAt` | Same settings |
| `aicxo-<env>-audit` | Operator actions, billing transitions, entitlement changes, support access | `pk`, `sk` | Append only. The API role has no update or delete on it |

### 4.2 Control table items

| `pk` | `sk` | Holds |
| --- | --- | --- |
| `USER#<sub>` | `PROFILE` | Email, name, created, last seen, marketing consent |
| `USER#<sub>` | `ORG#<orgId>` | Role. Mirror of the membership, for "my organisations" |
| `ORG#<orgId>` | `META` | Name, slug, owner, created, Stripe customer id, billing email, country |
| `ORG#<orgId>` | `MEMBER#<sub>` | Role, invited by, joined |
| `ORG#<orgId>` | `INVITE#<tokenHash>` | Email, role, expiry. TTL |
| `ORG#<orgId>` | `SUB` | Stripe subscription id, plan id, interval, status, period end, cancel-at-period-end, trial end, last event time |
| `ORG#<orgId>` | `ENT` | Resolved entitlements, plan contract version, computed at |
| `ORG#<orgId>` | `OVERRIDE#<key>` | Value, reason, set by, expiry |
| `ORG#<orgId>` | `CREDITS#<periodStart>` | Included, topped up, spent, in micro-dollars. Atomic counters |
| `ORG#<orgId>` | `BOARD#<boardId>` | Pointer, for "boards of this organisation" |
| `BOARD#<boardId>` | `META` | Organisation, cell, status, time zone, currency, locale, extension packs, created |
| `BOARD#<boardId>` | `CONN#<connector>` | Ciphertext, field names, status, scopes, last verified, set by |
| `BOARD#<boardId>` | `SCHED#<eventId>` | Cron, enabled, next due, shard |
| `DUE#<shard>` | `<dueAt>#<boardId>#<eventId>` | The due index. One row per pending event |
| `APIKEY#<prefix>` | `KEY` | Hash, board, scopes, status, last used |
| `STRIPE#CUS#<customerId>` | `ORG` | Organisation id. Lookup for webhooks |
| `STRIPE#EVT#<eventId>` | `EVT` | Received at, outcome. TTL 30 days. Dedupe |
| `SLUG#<slug>` | `ORG` | Uniqueness of organisation slugs |
| `INBOUND#<localPart>` | `BOARD` | Board id. Routes inbound mail |
| `EXT#<kind>#<externalId>` | `BOARD` | Board id. Routes third-party webhooks, for example a Meta page id |
| `WAITLIST#<emailHash>` | `ENTRY` | Email, source, consent time |

`gsi1` on the control table serves two lookups: users by lower-cased email
(`gsi1pk = EMAIL#<email>`), and boards by status for the operator console
(`gsi1pk = BOARDS#<status>`, `gsi1sk = <createdAt>#<boardId>`).

### 4.3 Board table items

Unchanged from today: `pk = BOARD#<boardId>#<suffix>`. The data model table
in `executive-board.md` stays the reference. Three things change:

- **The asset index.** Today every asset shares `gsi1pk = "ASSET"`. That is
  one partition for all boards. It becomes `BOARD#<boardId>#assets`.
- **Model usage rows.** Today the per-app ledger is `OPENROUTER#usage…`,
  keyed by app and owner. It moves under the board: `BOARD#<boardId>#usage`.
- **Partner key rows.** They move to the control table (`APIKEY#…`).

### 4.4 Objects

One bucket per cell. Every object key starts `boards/<boardId>/`. The shared
`board/meta-media` prefix becomes `boards/<boardId>/meta-media/`. Presigned
URLs are issued only for keys under the bound board's prefix; the helper
that signs them takes no prefix argument.

### 4.5 Retention, export and deletion

- Retention inside a board keeps today's TTL rules. A plan may shorten or
  lengthen the windows (entitlement `retention.days`).
- Export: a job writes every item and object of one board to a zip under
  `exports/<boardId>/` and mails a link that expires.
- Deletion: a job queries each known suffix for the board, deletes in
  batches, then deletes the object prefix, the credentials and the directory
  rows. It writes a deletion receipt to the audit table.
- The list of suffixes is generated from the code, not written by hand: a
  test collects every `board_pk(...)` suffix pattern and fails if the
  deletion job does not cover it.

## 5. Compute, jobs and schedules

### 5.1 Functions

All from one bundle. Sizes are starting points; H1 tunes them.

| Function | Trigger | Timeout | Memory | Concurrency | Does |
| --- | --- | --- | --- | --- | --- |
| `ApiFn` | HTTP `/v1/app`, `/v1/partner`, `/v1/public` | 29 s | 1024 MB | Unreserved | Auth, routing, reads, writes, enqueue. No long model call |
| `HooksFn` | HTTP `/v1/hooks` | 10 s | 512 MB | Reserved, small | Verifies a signature, writes the event to a queue, returns |
| `WorkerFn-chat` | SQS `chat` | 300 s | 1536 MB | Queue limit | Chat jobs, approved tool calls |
| `WorkerFn-meetings` | SQS `meetings` | 300 s | 1536 MB | Queue limit | Meeting phases, review and memo compile |
| `WorkerFn-staff` | SQS `staff` | 300 s | 1536 MB | Queue limit | Staff steps, reviews, ticks, duties |
| `WorkerFn-ingest` | SQS `ingest` | 300 s | 1536 MB | Queue limit | Inbound mail, webhook follow-ups, crawls, cache refresh |
| `BillingFn` | SQS `billing` | 60 s | 512 MB | 2 | Stripe events, provisioning, state changes |
| `DispatcherFn` | EventBridge rule, 1 minute | 60 s | 512 MB | 1 | Reads the due index, enqueues, reschedules |
| `MailInFn` | S3 event from SES inbound | 60 s | 1024 MB | Reserved | Parses, finds the board, stores, enqueues |
| `AuthFn` | Cognito triggers | 5 s | 256 MB | Unreserved | Creates the user row. Blocks disposable domains if configured |

### 5.2 Queues

| Queue | Carries | Group key | Why separate |
| --- | --- | --- | --- |
| `chat` | A person is waiting | Board | Must not wait behind batch work |
| `meetings` | Phases and compiles | Board | Bursts at local morning |
| `staff` | Steps, reviews, ticks | Board | The bulk of the volume |
| `ingest` | Mail, webhooks, crawls | Board | Input volume is set by the outside world |
| `billing` | Stripe events | Organisation | Must never be starved. Low volume |

- Standard queues. Each message carries `MessageGroupId = <boardId>` so that
  SQS fair queues keep one busy board from delaying the rest. **Verify**
  that fair queues are available in the chosen region. If not, use FIFO
  queues with the same group id; the cost is serial processing per group,
  which the engine's own claims already tolerate.
- Each queue has a dead-letter queue, `maxReceiveCount` 3, and an alarm on
  any message in the dead-letter queue.
- Event source mappings use batch size 1, `ReportBatchItemFailures`, and
  `MaximumConcurrency`. The limits are how one queue is kept from taking the
  whole account quota.
- Visibility timeout is six times the function timeout, as AWS advises.
  Recovery of a crashed step does not depend on redelivery: the engine's
  stuck-task sweep and the chat poll timeout already handle it.
- Handlers must be idempotent. The existing claims cover meeting phases and
  staff steps. T9 lists the handlers that need a claim added.

### 5.3 The job envelope

```json
{
  "v": 1,
  "job": "board_staff_step",
  "boardId": "b_k3n5m2q7r8s9t0u1v2w3",
  "cell": "c1",
  "payload": {},
  "slot": "",
  "enqueuedAt": "2026-12-14T08:30:00Z",
  "traceId": "..."
}
```

`payload` is today's event dictionary, unchanged. `job` is the key the
dispatch map uses today. The worker loads the board from the directory,
refuses a suspended board, binds the tenant context, and calls the same
handler. A message without `boardId` is rejected and goes to the dead-letter
queue. This replaces `event_targets_this_board`.

`saas_jobs.enqueue(job, payload, *, queue=None, slot="")` is the only way to
start background work. It reads the board from context. `board_async` keeps
its two function names during the sync window and forwards to it, so that
upstream patches still apply.

### 5.4 Schedules without per-board resources

Creating a board must be a few writes to DynamoDB. It must not create AWS
resources, because resource creation is slow, has quotas, and fails halfway.

- Each board has schedule rows: `BOARD#<boardId>` / `SCHED#<eventId>` with a
  cron expression, an enabled flag and the next due time. Cron is read in
  the board's time zone. The parser is the one in `board_duties`, extended
  with `next_scheduled`.
- Each enabled schedule has exactly one row in the due index:
  `DUE#<shard>` / `<dueAtUtc>#<boardId>#<eventId>`. The shard is a hash of
  the board id modulo 16.
- `DispatcherFn` runs every minute. For each shard it queries rows with a
  sort key up to now, sends one job per row, then in one transaction deletes
  the row, writes the next one and updates the schedule row.
- A crash between the send and the transaction sends the job twice. Each
  scheduled job carries `slot = <dueAt>`. The handler claims
  `BOARD#<boardId>#slots` / `<eventId>#<slot>` with a conditional put and a
  TTL, and returns if the claim exists.
- Jobs nobody watches get a fixed per-board offset of up to ten minutes,
  derived from the board id, so that a thousand boards in one time zone do
  not all compile a review in the same second. A meeting the owner set for
  08:30 runs at 08:30.
- A schedule only exists if the plan allows the feature. The entitlement
  resolver rewrites the schedule rows when a plan changes.

The event ids at launch are the schedules in section 12 of
`executive-board.md`: stand-up, staff tick, staff review, review compile,
review send, cache refresh, intel crawl, intel weekly, content plan, content
readout, strategy review, dunning, and the rest. Extension packs add their
own.

### 5.5 The staff tick

Today each board ticks every five minutes whether or not there is work.
Parity comes first: phase 2 keeps a five-minute tick as a schedule row.

H2 then makes it adaptive. A board ticks every five minutes while it has a
queued or running task, a hold due within the hour, or a code job in flight.
Otherwise it ticks every thirty minutes. A board with staff off does not
tick. Anything that creates work calls `saas_due.request_tick()`, which
pulls the next tick forward to now. **Estimate**: this cuts tick
invocations by a factor of five to ten for a typical board.

## 6. API and identity

### 6.1 Routes

Four greedy routes replace 239.

| Route | Authoriser | Goes to | For |
| --- | --- | --- | --- |
| `ANY /v1/app/{proxy+}` | Cognito JWT | `ApiFn` | The console |
| `ANY /v1/partner/{proxy+}` | Lambda authoriser, API key | `ApiFn` | Agents and integrations |
| `ANY /v1/hooks/{proxy+}` | None. Signature checked in code | `HooksFn` | Stripe, Meta, GitHub |
| `ANY /v1/public/{proxy+}` | None | `ApiFn` | Plans, waitlist, signed links |

Paths inside `/v1/app`:

```
/v1/app/me
/v1/app/orgs
/v1/app/orgs/{orgId}
/v1/app/orgs/{orgId}/members
/v1/app/orgs/{orgId}/invites
/v1/app/orgs/{orgId}/subscription
/v1/app/orgs/{orgId}/checkout
/v1/app/orgs/{orgId}/portal
/v1/app/orgs/{orgId}/boards
/v1/app/boards/{boardId}/manifest
/v1/app/boards/{boardId}/connectors/...
/v1/app/boards/{boardId}/keys/...
/v1/app/boards/{boardId}/export
/v1/app/boards/{boardId}/board/...      today's board routes, unchanged below this point
```

`saas_router` strips the prefix and hands the remainder to
`board_routes.handle_board_route`. `BOARD_BASE_PATH` becomes `/board`.

The API sits behind a CDN with a web firewall, because HTTP APIs cannot
attach one directly. Rules: a rate limit per address on `/v1/public` and on
sign-in paths, a body size limit, and the managed common rule set.

### 6.2 The order of checks

For every request under `/v1/app/boards/{boardId}`:

1. Verify the token. Take `sub`.
2. Load the board from the directory. Unknown board: 404.
3. Load the membership of `sub` in the board's organisation. None: 404, not
   403, so that board ids cannot be probed.
4. Check the role against the route class and method.
5. Check the board status. Suspended: 402 on everything except billing and
   export. Read-only: 402 on writes.
6. Check the entitlement the route needs. Missing: 402 with the feature key
   and the lowest plan that has it.
7. Bind the tenant context. Call the handler. Unbind in `finally`.

Memberships and directory rows are cached in the function for 60 seconds,
keyed by user and board. A role change or a suspension takes effect within
that time.

### 6.3 Roles

| Capability | Owner | Admin | Member | Viewer |
| --- | --- | --- | --- | --- |
| Read the board | Yes | Yes | Yes | Yes |
| Chat, start meetings, create tasks | Yes | Yes | Yes | No |
| Approve, reject, release holds | Yes | Yes | No | No |
| Settings, personas, staff, tool levels | Yes | Yes | No | No |
| Connectors and partner keys | Yes | Yes | No | No |
| Invite and remove members | Yes | Yes | No | No |
| Billing, plan, cancel | Yes | No | No | No |
| Delete the board or the organisation | Yes | No | No | No |

The engine's "founder" is whoever holds owner or admin. Mail the board sends
to "the founder" goes to the organisation's owner unless settings name
another member.

### 6.4 Sign-in

- A new Cognito user pool: self sign-up by email with a verified address,
  Google as an identity provider, optional authenticator-app second factor,
  managed sign-in pages, the code flow with PKCE. The console already has a
  hand-written PKCE client and keeps it.
- Tokens carry no tenant claims. Access changes must apply at once, and a
  token cannot be recalled.
- Operators are a group in a second user pool, so that a console bug cannot
  grant operator rights to a customer.

Single sign-on for an enterprise customer would add a SAML or OIDC provider
to the pool per customer and a domain-to-provider lookup at sign-in. Cognito
supports that. A dedicated identity vendor is worth evaluating only if many
customers ask for directory sync.

### 6.5 Partner keys

Today's scheme carries over: a prefixed key, a scrypt hash, scopes. Keys are
issued per board. Scopes lose their `siutindei-` prefix: `board-ops`,
`board-full`, `board-delegate`, `pii`, `assets`. The owner-only list in
`board_public_api.write_blocked` stays the rule for what a key may never do.
The number of keys is an entitlement.

## 7. Credentials

Each board brings its own tokens: a GitHub installation, a Google refresh
token, a Meta token. Secrets Manager charges per secret per month, so one
secret per connector per board does not scale in cost. Instead:

- The control table holds `BOARD#<boardId>` / `CONN#<connector>`.
- The value is encrypted with a KMS key through `Encrypt`, with the
  encryption context `{"boardId": "...", "connector": "..."}`. A ciphertext
  copied to another board's row will not decrypt.
- Values over 4 KB use a data key from `GenerateDataKey` with the same
  context.
- Only worker and API roles may call `Decrypt` on that key. The dispatcher,
  the hooks function and the billing function may not.
- `saas_vault.get(connector)` reads the board from context, decrypts, and
  caches the plaintext for five minutes keyed by board, connector and row
  version. It replaces the module-level caches listed in the extraction
  document.
- A credential is never returned by the API. The console sees status, field
  names, scopes and the last verification.
- Platform secrets stay in Secrets Manager: the Stripe restricted key, the
  Stripe webhook secret, the OpenRouter provisioning key, the link-signing
  key, OAuth client secrets.

## 8. Models and spend

- OpenRouter stays the gateway. `provider.data_collection = "deny"` stays on
  every call.
- Each board gets its own OpenRouter key, minted through the provisioning
  API with a spending limit. The key is stored as the `openrouter`
  connector. The script `scripts/mint-openrouter-app-keys.py` shows the call.
  **Verify** the limit and reset fields, and any cap on the number of keys
  per account, before T4. If keys per account are capped, fall back to one
  platform key and rely on the internal meter alone.
- The internal meter is the one that exists: every call records its cost in
  the board's usage rows, and `board_budget.check_budget` refuses a call
  past the daily cap. B9 adds a second check against the organisation's
  credits for the billing period.
- The provider-side limit is a backstop. If the meter has a bug, the key
  still stops.
- Model choice stays `model_for(kind, settings)`. The plan decides which
  models a board may pick.
- The top plan may bring its own OpenRouter key. Usage is still recorded;
  credits are not charged.

Revisit the single gateway if an OpenRouter incident stops all boards, or if
its rate limits bind at the account level. The client is one module
(`openrouter_client`), so a second provider is an addition behind the same
function, not a rewrite.

## 9. Account, region and environments

- The same AWS account and CDK bootstrap as `lx-software` (D4, answered
  15 December 2026). Cost of goods is the `Project = Run CXO` tag, not a
  separate bill. Customer boards share the account, the IAM boundary and
  the SES reputation with the owner's own books. A dedicated account
  remains the way to split those later, as a cell move (H4), not as a
  prerequisite.
- Region from the GitHub variable `AWS_REGION`, the same name
  `lx-software` already uses. Working choice `us-east-1`. F3 checks the
  region before the first deploy and does not hard-code it.
- Environments: `staging` and `prod` as separate stacks with separate
  tables, pools and Stripe accounts. Stripe sandboxes for staging. Stack
  names are `runcxo-<env>-*`, never `lxsoftware-*`.
- Deploys from GitHub Actions through the existing OIDC roles and
  bootstrap qualifier. `ai-cxo` does not create a second GitHub OIDC
  provider in the account.

Tags, copied from `backend/infrastructure/bin/app.ts` in `lx-software`
and applied with `cdk.Tags.of(app)` so every taggable resource gets them:

| Key | Value |
| --- | --- |
| `Organization` | `LX Software` |
| `Project` | `Run CXO` |
| `Repository` | `ai-cxo` |
| `Environment` | `staging` or `production` |
| `ManagedBy` | `CDK` |
| `Stack` | the stack name |
| `Component` | a short label per stack |

`Organization` and `Project` are the two the owner required. A Jest test
walks the synthesised template and fails if any resource that accepts
tags is missing either. Untaggable resource types are listed in the test
with a reason. Activate both keys as cost-allocation tags in Billing.

The region must support, at the time of deployment: SES email receiving,
EventBridge, SQS fair queues or FIFO, Cognito managed sign-in, and the
arm64 Lambda runtime.

Model calls dominate the time a user waits and those leave the region
anyway, so the choice matters most for the console's reads.

What that means for tenant zero, which runs in `ap-southeast-1` today:

- The cutover copies its table rows and objects across regions in the
  same account. The copy tool (C1) names both regions.
- Its console requests travel from Asia to the United States. Expect a
  few hundred milliseconds more per request. Chat and meetings are jobs
  with polling and are not affected in the same way.
- Its extension pack still reads the company's product database in
  `ap-southeast-1`. The database client takes a region, so that is a
  cross-region call in the same account (C3).
- Its data, including mail from its own customers, is stored in the
  United States, in the same account as the owner's books. Confirmed
  15 December 2026. C2 still rehearses the copy.

A second region is a second cell (H4).

## 10. Mail

| Kind | From | Who | Notes |
| --- | --- | --- | --- |
| Product mail | `hello@`, `billing@` on the product domain | Everyone | Verification, invitations, receipts, payment failures, lifecycle |
| Board mail to its own members | `board@` on the product domain | Every plan | Memo, digests, asks |
| Board mail to third parties | `<slug>@boards.<product-domain>` | Middle plan and up | Replies, outreach, newsletters. Daily caps. Per-board suppression list |
| Board mail from the customer's domain | The customer's address | Top plan | The customer adds DKIM records. An SES identity per board (K4) |
| Inbound | `<slug>@boards.<product-domain>` | Middle plan and up | One receipt rule for the subdomain, to S3, to `MailInFn`, which looks up `INBOUND#<localPart>` |

- The account already has SES production access. F4 still verifies DKIM
  and DMARC for `runcxo.com` and files nothing unless AWS asks for a new
  identity review.
- Configuration sets separate product mail, board-to-member mail and
  board-to-third-party mail, so that complaints are measured apart.
- Bounces and complaints go to a queue. A complaint adds the address to the
  board's suppression list. A board whose complaint rate crosses a threshold
  loses third-party sending until an operator reviews it.
- SES offers tenant-level reputation isolation. **Verify** its current
  shape and limits in K4 and use it if it fits.
- Send through the existing SES account and the carried `mail_kit`. Add
  a Run CxO brand; do not add a second renderer. Product mail uses
  `runcxo.com` From addresses and its own configuration sets, so
  complaints are counted apart from `lx-software.com`. The board engine
  keeps `board_mail`, `board_review_mail` and `board_letter` on that kit.

## 11. Capacity and cost

All figures here are **estimates**. H1 and H8 replace them with
measurements.

Assumptions for a board in full autonomy: 200 model calls a day, 20 seconds
each, 1536 MB workers.

| Quantity | One board | 1,000 boards | 10,000 boards |
| --- | --- | --- | --- |
| Worker seconds per day | 4,000 | 4 million | 40 million |
| Mean concurrent workers | 0.05 | 46 | 460 |
| Peak, at eight times the mean | n/a | about 370 | about 3,700 |
| Lambda cost per month | about USD 2.50 | about USD 2,500 | about USD 25,000 |
| DynamoDB cost per month | under USD 1 | under USD 1,000 | under USD 10,000 |
| Model cost per month | USD 30 to 150 | USD 30,000 to 150,000 | Ten times that, if every board ran in full autonomy |

What follows:

- The default account concurrency of 1,000 holds to about 1,000 active
  boards with queue limits in place. H3 requests more before then.
- Most boards will not be in full autonomy. A chat-and-memo board makes a
  few dozen calls a day.
- Lambda bills for time spent waiting on the model. At 10,000 active boards
  that is real money, and it is the trigger in section 2 for moving workers
  to containers.
- Model cost is ten to fifty times the infrastructure cost. Plans are priced
  on model credits first.

## 12. Repository layout and zones

```
ai-cxo/
  AGENTS.md
  .cursor/rules/            carried and trimmed
  .cursor/skills/           carried: verify-change, add-board-tool, edit-contracts
  .cursor/hooks.json
  contracts/
    executive-board.json    structure and generic persona templates
    board-tools.json
    board-staff.json
    board-timeouts.json
    api-scopes.json
    plans.json              new: plans, prices, entitlements
  backend/
    lambda/admin/           the engine, flat modules. Renamed to lambda/board at C6
      board_*.py            carried
      saas_*.py             new: tenancy, auth, vault, jobs, due index, billing
      ext/siutindei/        the extension pack
    infrastructure/         CDK
  apps/
    admin_web/              the console. Renamed to apps/console at C6
    site/                   the public product site
    ops/                    the operator console (H5)
  tools/
    extract.sh
    sync_upstream.sh
    migrate_tenant_zero.py
    stripe_bootstrap.py
    loadtest/
  docs/
    architecture/
    plans/
    runbooks/
```

The engine directory and the console directory keep their `lx-software`
names until the sync window closes, so that an upstream patch applies with
no path rewriting. New platform modules are flat files with the prefix
`saas_`, in the same directory, so that they ship in the same bundle and
follow the same 500-line ceiling. Do not name a package `platform`: it
shadows a standard-library module.

Proposed zones, for the owner to accept in F2:

| Zone | Paths |
| --- | --- |
| Red | `backend/infrastructure/**`, `contracts/**`, deploy workflows, `.cursor/hooks*`, `saas_tenant.py`, `saas_authz.py`, `saas_vault.py`, `saas_entitlements.py`, `saas_billing*.py`, `saas_stripe*.py`, `saas_provision.py`, `saas_jobs.py`, `saas_due.py`, `board_code.py`, the owner-only list in `board_public_api.py`, `tools/migrate_*`, `tools/stripe_bootstrap.py` |
| Yellow | The rest of `backend/lambda/**`, `apps/admin_web/src/**`, `apps/ops/src/**` |
| Green | `docs/**`, `apps/site/**`, `tools/loadtest/**`, `tools/sync_upstream.sh`, tests |

## 13. Security

The controls that keep boards apart, in the order a request meets them:

1. The token is verified by the gateway.
2. The board id in the path is checked against the caller's membership
   before anything else is read.
3. The tenant context is bound once, at the front door or at the top of a
   worker. Nothing else may bind it. A lint test enforces that.
4. `board_pk` raises without a bound tenant. There is no default in
   production.
5. Storage keys, credential lookups and job enqueues read the same context.
   None takes a board id as an argument from request data.
6. Caches are keyed by board, or hold nothing tenant-specific.
7. Model prompts are built only from the bound board's data. The isolation
   suite checks that a prompt for board A contains no marker planted in
   board B.
8. Logs carry the board id and never carry credentials or message bodies.

Other controls:

- Webhooks verify signatures before any parse. Stripe events are fetched
  again from the API by id before they change state.
- Signed links (unsubscribe, approve from mail) include the board id in the
  signed payload.
- The operator console reads customer data only through a break-glass
  action that records a reason in the audit table and is visible to the
  customer.
- The web tools already refuse private addresses and check `robots.txt`.
  That stays. A board cannot make the product fetch an internal address.
- Prompt injection from inbound mail and web pages is an existing concern
  with existing defences (levels, holds, approvals). In a product the
  consequence grows, because the attacker may be a paying customer aiming at
  the platform. Tool handlers must never read platform secrets, and the
  worker role has no permissions on the control plane beyond reading its own
  board's rows.
- Stronger isolation for a customer that demands it is a cell of their own.

## 14. Observability

- Every log line carries `boardId`, `orgId`, `job` and `traceId`, set from
  the context by the existing `_log_event` helper.
- Metrics through the embedded metric format: jobs started, failed and
  duration by queue; model calls, cost and errors by plan; credit
  exhaustion; webhook lag; dispatcher lag (now minus the oldest due row).
  Board id is a log field, not a metric dimension, to keep metric cost flat.
- Alarms: any dead-letter message; dispatcher lag over three minutes; queue
  age over five minutes on `chat`; Stripe webhook failures; SES complaint
  rate; error rate on `ApiFn`; account concurrency over 70 percent.
- A daily cost-of-goods job writes model cost and an AWS estimate per board
  to the control table for the operator console (H8).

## 15. Limits to check before launch

| Limit | Default | Why it matters | Package |
| --- | --- | --- | --- |
| Lambda concurrent executions | 1,000 | Workers hold one each for the length of a model call | H3 |
| Lambda environment variables | 4 KB total | 67 variables today. Board config must leave the environment | T4, T5 |
| SQS in-flight messages | Per queue | Long visibility timeouts hold messages in flight | H3 |
| DynamoDB item size | 400 KB | Chat and meeting documents are already chunked | None |
| API Gateway routes | 300 | Solved by greedy routes | T8 |
| API Gateway integration timeout | 30 s | Chat is already a job | None |
| Cognito sign-up and token rates | Per pool | A launch spike | H3 |
| SES sending quota and rate | Sandbox until approved | Blocks all mail | F4 |
| SES receipt rule sets | One active per region | One rule for the board subdomain | T16 |
| KMS request rate | Per key | Decrypt on every cold credential read | T4 |
| OpenRouter rate limits and keys per account | Unknown | One key per board | T4 |
| Stripe API rate | Per account. **Verify** | Webhook processing fetches objects | B7 |
