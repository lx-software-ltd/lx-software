# Architecture overview

This repository ships two single-page applications and the AWS CDK app that
hosts them:

| Piece | Path | Purpose |
|-------|------|---------|
| Public website | `apps/public_www` | LX Software marketing site (Vite, React Router, hand-written CSS). One scrolling page plus privacy, terms, and a WeChat placeholder. Copy is bundled from `src/content/site.json` at build time. |
| Admin console | `apps/admin_web` | Private SPA for finance books, statement import, banking sync and the Siu Tin Dei Executive Board (Vite, React Router, TanStack Query, Bootstrap 5). |
| Infrastructure | `backend/infrastructure` | AWS CDK (TypeScript) defining the three stacks below. |
| Lambda code | `backend/lambda` | Python: admin API (`admin/`), public API key authorizer, Cognito pre-token hook, inbound-mail handlers, siutindei schema custom resource. |
| Shared contracts | `contracts/*.json` | Constants synced into Python, TypeScript and CDK by `scripts/sync-contracts.py`. After an edit, run that script and `python3 scripts/check-contracts.py`. |

## Stacks

| Stack | Purpose |
|-------|---------|
| `lxsoftware-public-www` | Public site: private S3 origin + CloudFront (SPA fallback on 403/404). |
| `lxsoftware` | Admin backend: Cognito (Google federation + Pre Token Generation Lambda), DynamoDB tables, private assets bucket, HTTP API + `AdminApiFn`, SES inbound rule set, KMS key for Enable Banking, Executive Board schedules and secrets. |
| `lxsoftware-admin-web` | Admin SPA delivery: S3 + CloudFront + WAF and a strict CSP. |

Physical resource names use the `lxsoftware-admin-*` prefix (tables
`lxsoftware-admin-records` and `lxsoftware-admin-audit-log`, user pool
`lxsoftware-admin-user-pool`, buckets `lxsoftware-admin-assets-*`,
`lxsoftware-admin-web-*` and their `-logs-*` counterparts, HTTP API
`lxsoftware-admin-api`, hosted UI prefix `lxsoftware-admin-auth`).
Siu Tin Dei board resources add a `siutindei` segment
(`lxsoftware-admin-siutindei-board-*`).

## Admin request flow

```mermaid
flowchart LR
  SPA[Admin SPA]
  CF[CloudFront]
  WB[S3 web bucket]
  APIGW[HTTP API]
  L[AdminApiFn]
  DDB[(DynamoDB)]
  AS[S3 assets]
  COG[Cognito]
  GOO[Google IdP]
  SPA --> CF
  CF --> WB
  SPA --> APIGW
  APIGW --> L
  L --> DDB
  L --> AS
  SPA --> COG
  COG --> GOO
```

Operators reach CloudFront through Cloudflare DNS (gray cloud). The HTTP
API uses a Cognito JWT authorizer; every handler additionally checks the
`admin` group claim. `/v1/partner/*` routes use the API-key Lambda authorizer
instead, and `/v1/webhooks/meta*` plus the newsletter / outreach public routes
have no authorizer (HMAC or signed tokens). Details in
[`security.md`](./security.md).

### `AdminApiFn` invoke permissions

The function sits behind 60+ routes. API Gateway gets **one** API-wide
`AWS::Lambda::Permission` (`AdminApiInvoke`, source ARN
`…/*/*/*`) through `SharedPermissionLambdaIntegration`; per-route
permissions and `events.Rule` targets exceeded the 20 KB resource-policy
limit. Do not switch back to `HttpLambdaIntegration` per route. All
schedules are EventBridge **Scheduler** schedules with an IAM role target,
and SQS uses an event source mapping.

`AdminApiFn` Event-invokes itself for staff steps, meeting phases,
chat/parse workers and crawl pages, so CDK sets `recursiveLoop: Allow` on
that function only. Leave Terminate on the other functions. Application
caps (`maxStepsPerTask`, meeting phase lists, crawl page budget, daily
OpenRouter budgets) bound the chain. The alarm
`lxsoftware-admin-siutindei-admin-api-invocations` (above 250 invocations
per 5 minutes) replaces `RecursiveInvocationsDropped` after Allow. Its
name contains `siutindei` so the hourly cache refresh can open an
architect or CTO task. A Health event
`AWS_LAMBDA_RUNAWAY_TERMINATION_NOTIFICATION` after deploy means a
different function is looping.

## Parameter names

Board-only `CfnParameter`s are `SiutindeiBoard*` (kill switches, models,
outreach, mail, Meta / stores / web ids). Product resources the stack
integrates with are `Siutindei*` (`SiutindeiClusterArn`,
`SiutindeiDbSecretArn`, `SiutindeiDbSecretName`) or `Evolvesprouts*`.
Stack-wide knobs stay unprefixed (`PublicSiteOrigins`, `PublicApiBaseUrl`,
Cognito, OpenRouter, inbound mail, Enable Banking). Lambda env vars stay
short (`BOARD_*`, `OUTREACH_*`). A Jest guard in
`backend/infrastructure/test/lxsoftware-stack.test.ts` fails synth if a
new `Board*` / `Outreach*` / `Meta*` parameter is added without the
prefix. Keys in `backend/infrastructure/params/*.json` must match; an
unknown `lxsoftware:*` key fails `cdk deploy`.

## CDK deploy order

`lxsoftware-admin-web` depends on `lxsoftware` for the HTTP API URL and
the two assets-bucket origins used in the CSP `connect-src`. The Cognito
OAuth origin is the plain parameter `CspCognitoConnectOrigin`, not a
cross-stack export, so `lxsoftware` can change Cognito domain resources
without blocking on stale exports.

**Deploy Backend** first runs `cdk deploy --exclusively lxsoftware-admin-web`
(so the admin template stops importing any export about to be removed),
then deploys `lxsoftware` and `lxsoftware-admin-web` together.
`--exclusively` matters: touching `lxsoftware` in that first phase with only
`lxsoftware-admin-web:*` parameters would flip the Cognito conditional
resources and clash with the live `lxsoftware-admin-auth` domain.

```mermaid
flowchart TD
  L[lxsoftware]
  W[lxsoftware-admin-web]
  L --> W
```

## CI/CD

- GitHub Actions assumes `GitHubActionsRole` through OIDC (no long-lived
  keys); setup in [`../deployment/setup.md`](../deployment/setup.md).
- **Deploy Public Website** and **Deploy Admin Web** build the SPA, sync
  `dist/` to S3 and invalidate CloudFront (`scripts/deploy/*.sh`).
- **Deploy Backend** runs `cdk deploy` when `backend/infrastructure/**`,
  `backend/lambda/**` or `contracts/**` change.
- **Test** and **Lint** run on every pull request with no path filter.
  The required check contexts are the aggregator jobs `test` and `lint`.
  A skipped required check would leave the pull request blocked. **Test**
  runs Vitest, the Python unit tests, the CDK Jest assertion tests
  (`backend/infrastructure`, `npm test`), `scripts/check-contracts.py`,
  the `pii-denylist` action, and the Playwright viewport smoke. **Lint**
  includes the agent-harness checks. **Security Scanning** runs the same
  PII check on every pull request.
- Dependabot watches the workflows, the three npm projects, and the admin
  Lambda pip requirements.

## House Finance

Income, expenses, investments, savings, pension, accounts, liabilities, and
allocations keep their current rows on `FINANCE#sheet#<slug>`. Each change
appends immutable `FINHIST#` rows in the same records table. A delete drops
the row from the current sheet and leaves those versions.
`GET /v1/admin/finance/history` and `GET /v1/partner/finance/history` return
them. Query `sheet`, and optionally `record_id`, `after_revision`, `since`,
`until`, `order`, `limit` (max 200), and `cursor`. The console kebab on a
row that was created or changed after history started includes **Show history**.
The dialog lists the UTC date, what changed, and the value the table shows for
that version. A lone baseline snapshot does not add the button. Deleted records
stay available from **Deleted records** on the sheet.

A save replaces the whole sheet. If the stored revision changed, the save
answers 409 and leaves the newer sheet in place. A transient transaction
conflict is retried. Bank sync retries by applying the new balances onto the
sheet as it stands, and a failed sync marks those accounts as errors.

More than 99 changed rows commit in consecutive transactions. A conflict
after an earlier transaction answers 409 and says that part of the save was
stored.

The first real change of a sheet with no revision writes one `baseline` row
per stored row. A later gap between the versions and the sheet is a `resync`.
Both record the actor and the time of the save that noticed them, which is
not when those values were first entered.

`revision` is a consistent read of the current sheet. The version list for
the whole sheet is a consistent read too. A `record_id` query uses an index
and can lag that revision for a moment. A cursor from another sheet or
record is rejected. The partner history route allows 10 requests per second
so a reader can page; other partner reads stay at 2. A save with a duplicate
record id is rejected.

## Executive Board

The Siu Tin Dei Executive Board (AI personas, tools, staff tasks, holds,
daily review, outreach, content, engineering runner) runs entirely on
`AdminApiFn` and the records table. Its design is in
[`executive-board.md`](./executive-board.md); setup and operating steps
are in [`../deployment/admin-website.md`](../deployment/admin-website.md).
