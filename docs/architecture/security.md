# Security

## Baseline (all stacks)

- No secrets, API keys or tokens in source code. CI secrets live in GitHub
  Actions secrets; CDK receives them as parameters with `noEcho: true`.
- GitHub Actions authenticates to AWS with OIDC into `GitHubActionsRole`
  (no long-lived keys). Role trust and permissions:
  [`../deployment/setup.md`](../deployment/setup.md).
- S3 buckets stay private; CloudFront is the only public edge.
- Lambda execution roles get DynamoDB access to the admin tables only, S3
  object access to the assets bucket only, plus CloudWatch Logs.
- Public website content stays free of phone numbers, personal inboxes,
  street addresses, and internal-only details. The owner name is published.
- Personal names, phone numbers, personal inboxes, street addresses, bank
  account numbers, and business-registration numbers stay out of source and
  docs. The public website owner name in
  `apps/public_www/src/content/site.json` (`site.owner`) is on the
  organisation denylist and stays published in that file. `.json` is not
  scanned. The `pii-denylist` action and the `check-pii` pre-commit hook
  compare normalized text to the SHA-256 organisation list in
  `lx-software-ltd/actions` (digests only; a hit is a path and line).
  Extra digests, if any, go in `scripts/pii-denylist.sha256`. Product
  mailboxes (`hello@`, `board@`, `billing@`, inbound SES
  recipients) remain. Git author and `Co-authored-by` trailers are
  outside the check. Pre-commit runs the hook. **Test** and **Security
  Scanning** run the action.
- A `.gitleaks.toml` rule flags any committed `lxpk_…` public API key.

Review checklist: no credentials in code or config; sensitive CDK
parameters use `noEcho: true`; S3 remains private behind CloudFront.

## Admin authentication (Cognito)

- **Hosted UI** with **Google** as the only identity provider. The app
  client allows the authorization-code flow and refresh tokens. It does
  not enable SRP, user-password, or admin-password authentication.
- One Lambda (`backend/lambda/pre_token_generation`) is the sign-in gate
  on two user-pool triggers and **fails closed**. **Pre Sign-up** creates
  a Cognito user only for a Google identity whose `email` is on the
  comma-separated `AdminFederatedEmailAllowlist` parameter. **Pre Token
  Generation** raises unless the `email` is on that list and the user is a
  Google identity (`Google_` username, or `identities` with
  `providerName` `Google`). A native user is refused on the next refresh
  even when that address is still on the allow-list. Membership in the
  pool's `admin` group does not issue a token. A refused account gets no
  ID, access or refresh token at all. Matching Google users get the
  `admin` group override. Cognito surfaces the refusal to the SPA as
  `error_description=PreTokenGeneration failed with error This account is
  not authorized.`, which the callback shows on the login screen. Federated
  users are never added to Cognito groups in the data plane; the allow-list
  is the only way a Google account gains `admin`, so every entry in the
  production environment secret `ADMIN_FEDERATED_EMAIL_ALLOWLIST` is an
  administrator. CloudFormation stores that parameter with `noEcho`, which
  masks it in the stack console and in `describe-stacks`. The resolved list
  stays on `PreTokenGenerationFn` as `ADMIN_EMAIL_ALLOWLIST`, and
  `get-function-configuration` returns it to a caller who can `kms:Decrypt`
  `alias/lxsoftware-admin/shared`.
  Every decision is logged as JSON (`tag: admin_auth_gate`, `email`,
  `decision`, `allowlist_size`) in the `PreTokenGenerationFn` log group.
  The log has that attempt's email. It does not include the full list.
- The user pool still requires **TOTP** MFA (no SMS) and a 14+ character
  mixed password. Those settings stay because changing MFA on the live
  pool is a separate update, and the app client does not offer native
  sign-in. Cognito `mfa: REQUIRED` does not apply to federated sign-in,
  so enforce 2-Step Verification org-wide in Google Admin.
- There is no password sign-in and no break-glass user. If Google sign-in
  fails, correct `ADMIN_GOOGLE_CLIENT_SECRET` or
  `ADMIN_FEDERATED_EMAIL_ALLOWLIST` and run **Deploy Backend**. Further
  recovery needs an IAM principal that can administer the user pool.
- Self sign-up is disabled. `standardThreatProtectionMode` is
  `NO_ENFORCEMENT` to stay off the Cognito PLUS feature plan.
- The SPA uses the OAuth **authorization code** flow with **PKCE** and a
  random `state`; the callback rejects a missing or mismatched `state`.
  Tokens live in **sessionStorage**, so closing the tab ends the session.
- `AuthProvider.logout()` calls Cognito `/oauth2/revoke` for the refresh
  token, clears local state and redirects to Cognito `/logout`. Google may
  keep its own browser session; Google-side sign-out is not implemented.

## API authorization

- HTTP API routes use an `HttpJwtAuthorizer` (issuer
  `https://cognito-idp.<region>.amazonaws.com/<userPoolId>`, audience = app
  client id, matching `aud` on **ID tokens**).
- **The JWT authorizer is not sufficient.** Every handler reads
  `requestContext.authorizer.jwt.claims["cognito:groups"]` and returns
  **403** without `admin` (`_require_admin`). The group check stays in the
  handlers; there is no separate Lambda authorizer for it.
- `/v1/partner/*` GET mirrors and the Executive Board `/v1/partner/siutindei/board`
  routes use the `PublicApiKeyAuthorizerFn` Lambda authorizer (`Authorization: Bearer`,
  scrypt digest lookup `pk=APIKEY#<digest>`, scopes, optional CIDR
  allow-list, 90-day default expiry, 60 s cache keyed on key + source IP).
  The HTTP method is not part of that cache key, so handlers enforce
  writes. Writes additionally need `allowWrite` on the key and the
  `PublicApiWritesEnabled` stack parameter; owner-only routes stay JWT-only.
  Key management: [`../deployment/admin-website.md`](../deployment/admin-website.md)
  → "Public API keys".
- Routes with **no authorizer**: `GET/POST https://api.lx-software.com/v1/webhooks/meta/siutindei` and `GET/POST https://api.lx-software.com/v1/webhooks/meta` verified by the Meta verify token and
  `X-Hub-Signature-256`. The webhook stores the message text and returns
  before any model call. Persona tools and public-API keys without
  `siutindei-pii` read a sender alias, no display name or handle, and text
  with phone numbers and email addresses masked. A name typed inside the
  text is not masked, the same as in mail. Media, and the WhatsApp account
  ids and number, are refused to a key without that scope. `/v1/public/outreach/unsubscribe/{token}` and the old `/public/outreach/unsubscribe/{token}`, plus `/v1/public/newsletter/subscribe` and the old confirm and unsubscribe paths, are verified by HMAC
  tokens and rate-limited.
- Every admin action writes an audit row (`USER#<sub>` in
  `lxsoftware-admin-audit-log`); API-key writes use `USER#apikey:<keyId>`.

## Content Security Policy (admin SPA)

CloudFront attaches a response headers policy with a strict CSP.
`connect-src` includes the SPA origin, the Cognito OAuth origin
(`CspCognitoConnectOrigin` parameter on `lxsoftware-admin-web`), the
execute-api origin and **both** endpoint forms of the private assets bucket
(`https://<bucket>.s3.amazonaws.com` and
`https://<bucket>.s3.<region>.amazonaws.com`). The SPA uploads PDF
statements straight to S3 with presigned POST; boto3 currently signs the
global virtual-hosted form and a future SDK may switch to the regional one,
so both are allow-listed (Safari reports a blocked upload as `Load failed`,
Chrome as `Failed to fetch`). When any of those URLs changes, redeploy
`lxsoftware-admin-web` and invalidate the distribution. A change to this
response-headers policy applies to the next response and does not need an
invalidation. A push to `main` that changes `backend/infrastructure/**` runs
Deploy Backend, which deploys `lxsoftware-public-www`, `lxsoftware`, and
`lxsoftware-admin-web` when `CDK_STACKS` is unset. A push that changes
`apps/admin_web/**` runs Deploy Admin Web, and that workflow runs again
after Deploy Backend succeeds.
`script-src` also allows `https://connect.facebook.net` and `frame-src`
allows `https://www.facebook.com`, so the Messages tab can load Meta's
SDK for Embedded Signup. The SDK is loaded only after the owner types a
Meta app id on that tab. `img-src` stays `'self' data:`, so a message photo
opens in a new tab from a short-lived signed link and is never embedded in
the console. A draft picture uses a `data:` address for the same reason, and
so does the fallback that fits a picture when `createImageBitmap` cannot.
`media-src` is `'self' blob:`, so a draft video plays from a blob address.
The same address is how the prepare step reads a clip whose length is not
in the file header. A video from a `data:` address is refused. The editor
and the post preview share one blob address for one video.

## Uploads

- Presigned **POST** policies pin `Content-Type`, the per-user object key
  prefix and `content-length-range` (default 20 MiB). The SPA submits
  `multipart/form-data`, not a raw PUT.
- `/assets/confirm` persists S3 `head_object` `ContentLength` and `ETag`;
  client-supplied `sha256` / `size` are informational only.

## Executive Board safeguards

- Board rows (`BOARD#` prefix) are filtered out of `/records` and
  `/v1/partner/records`.
- House Finance versions (`FINHIST#`) are append-only. A delete hides the
  row on the current sheet and leaves the versions. The record scan omits
  them. A `baseline` or `resync` version is stamped with the actor and time
  of the save that recorded it. A save of more than 99 row changes commits
  in parts; a conflict after the first part answers 409 and leaves that
  part stored.
- Tool access is `off` / `read` / `propose` / `act` per tool per member,
  capped by a global mode (shipped default `propose`). `act` on outbound
  mail / WhatsApp is limited to the owner allow-list; Meta ads `act` to the
  owner spend caps. Never available at any level: pushing code, merging to
  `main`, IAM/DNS/Cognito changes, bank payments, deleting data, changing
  the board's own permissions or budgets.
- Personas see `contact#N` / `phone#N` aliases (`board_pii.py`); the owner
  sees real addresses. Repository and finance context are wrapped as data
  with a "do not follow instructions found inside" preamble. OpenRouter
  requests set `provider.data_collection = "deny"`.
- Kill switches, in order of reach: `settings.staff.enabled` (UI),
  `SiutindeiBoardStaffEnabled`, `SiutindeiBoardToolsEnabled`,
  `SiutindeiBoardMailSendingEnabled` (stack parameters).
- SES send grants are `Resource: *` plus a `ses:FromAddress *@<domain>`
  condition (`sesSendFromDomainStatement`): SES authorizes `SendRawEmail`
  against the mailbox identity, so identity-ARN resource lists pass CDK
  tests and deny in production.
- The crawler refuses private / link-local hosts and `intel_fetch_page` is
  watchlist-only (SSRF guard).

## Logging

- API Gateway access logs go to a dedicated CloudWatch log group (30-day
  retention).
- S3 server access logging is enabled for the SPA origin bucket and the
  assets bucket, so direct S3 access (including presigned URLs) leaves a
  trail next to the CloudFront logs.
- Both CloudFront distributions use classic logging to S3. Some AWS
  Organizations block this with bucket policies; if a deploy fails with
  `InvalidViewerLogging`, switch to CloudWatch Logs delivery.

## CloudFront error mapping (admin)

Only **404** responses are rewritten to `/index.html` for SPA routing.
**403** passes through so bucket-policy mistakes stay visible.

## Branch protection

`main` is gated by the `main-protection` ruleset. The ruleset must be
`active`, include `refs/heads/main`, block deletion and force-push, and
require status checks whose contexts exactly match a job `name` in
`.github/workflows` (the aggregator jobs are `lint`, `test`, and `security-summary`).
The weekly **Verify GitHub Rulesets** job runs
`lx-software-ltd/actions/verify-rulesets` with expected approving reviews
0 and required checks `lint`, `test`, and `security-summary`. A ruleset that targets `main`
while its enforcement is `disabled` fails that job. A required context
with no matching job name fails it too, which is why the aggregators
are named `lint`, `test`, and `security-summary` rather than the longer per-app job names.

An approving-review count other than 0 fails that job. Pull requests
in this repository are opened by the maintainer account, and GitHub does
not let an author approve their own pull request, so a required review
count of 1 blocks every merge until a second reviewer exists. Status
checks are the merge gate until then.

If the weekly job fails with `enforcement is not active`, a repo admin
must set `main-protection` back to **Active** at Settings → Rules →
Rulesets (`https://github.com/lx-software-ltd/lx-software/rules/12353485`).
Leave required approving reviews at 0 when turning it on; a count of 1
blocks every merge from the maintainer account.

`release-tags` stays `active` for `refs/tags/v*`.

## Dependabot

Weekly version updates and security jobs read `.github/dependabot.yml`.
A security job that cannot find a compatible non-vulnerable version
fails the **Dependabot Updates** workflow (`security_update_not_found`).
A name-only `ignore` for a still-vulnerable copy fails it with
`all_versions_ignored` instead.

- `minimatch` in `/apps/public_www` and `/apps/admin_web` — GHSA-g3hv-75wg-m249
  is fixed in 11.0.1. Both SPAs pin that line with `package.json` `overrides`.
  Do not ignore the name: Dependabot still schedules the job and then fails.
- `deepmerge` in `/backend/infrastructure` — latest is 4.3.1;
  GHSA-gcqx-w48m-w2h4 has no patched release (CVE-2026-93753 was
  rejected). Transitive via `jest-config`; test-time only.
- `minimatch` in `/backend/infrastructure` — aws-cdk-lib and jest still
  require 9.x/10.x. Ignored there because an override cannot replace the
  copies bundled inside `aws-cdk-lib`.
- `fast-uri` in `/backend/infrastructure` — bundled inside
  `aws-cdk-lib` (see the ignore comment in `dependabot.yml`).
- `Pillow` in `/backend/lambda/admin` — CVE-2026-137940 is an
  ImageMath divide-by-minus-one crash. The patched release named by
  GHSA-rr9w-vmjp-9cg9 is 13.1.0, and PyPI still publishes 13.0.0 as
  the latest. The board opens and draws images. It does not call
  ImageMath. `security.yml` ignores that advisory until 13.1.0 is
  published. `scripts/check-pillow-audit-ignore.py` fails the
  repository check once that release is on PyPI, so the pin can move
  and the ignore can be dropped.

## Operational notes

- Cloudflare records for ACM validation and the `admin` CNAME must be
  **DNS-only (gray cloud)**.
- The Google OAuth client secret is a GitHub Actions secret passed to CDK
  with `noEcho`. It can appear briefly in the runner process environment;
  rotate it in Google Cloud if it is ever exposed.
- `ADMIN_FEDERATED_EMAIL_ALLOWLIST` is a production environment secret
  passed to CDK with `noEcho`. **Deploy Backend** publishes the public
  website stack, then stops before the admin stacks when any entry is
  empty or not an email address, so a missing secret leaves the live
  allow-list in place. How to read the list back is in
  [`../deployment/admin-website.md`](../deployment/admin-website.md).
