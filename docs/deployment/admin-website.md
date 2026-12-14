# Deploying and operating the admin website

Runbook for the `lxsoftware` and `lxsoftware-admin-web` stacks and the
admin SPA. Prerequisites (OIDC, `GitHubActionsRole`, CDK Bootstrap,
GitHub environment) are in [`setup.md`](./setup.md); the architecture is
in [`../architecture/overview.md`](../architecture/overview.md) and
[`../architecture/security.md`](../architecture/security.md); the
Executive Board design is in
[`../architecture/executive-board.md`](../architecture/executive-board.md).

## Pre-deploy checklist

**Deploy Backend** runs on `main` when `backend/infrastructure/**`,
`backend/lambda/**` or `contracts/**` change (or via **Run workflow**).

1. **GitHub environment** `production` — organization secret
   `AWS_ACCOUNT_ID`. Organization variables `AWS_REGION`, optional
   `CDK_BOOTSTRAP_QUALIFIER`, and `CDK_PARAM_FILE`. Variable
   `ADMIN_GOOGLE_CLIENT_ID`. Secrets `ADMIN_GOOGLE_CLIENT_SECRET`,
   `ADMIN_FEDERATED_EMAIL_ALLOWLIST` (comma-separated lower-case emails
   that receive `admin` via Pre Token Generation — every Google admin),
   and `SIUTINDEI_BOARD_META_VERIFY_TOKEN` (Meta webhook GET handshake;
   letters and digits, 40 or more). **Deploy Backend** passes the Meta
   token only when the secret is non-empty, so a missing secret never
   blanks a value already on the stack. **Deploy Backend** publishes the
   public website stack, then stops before the admin stacks when any
   allow-list entry is empty or not an email address. The live allow-list
   stays.
   **Deploy Admin Web** reads `UserPoolClientId`, `CognitoDomain`, and
   `AdminApiBaseUrl` from the `lxsoftware` stack. Do not set
   `ADMIN_COGNITO_*` or `ADMIN_API_BASE_URL`.
2. **Region** — `AWS_REGION` must match where CDK Bootstrap ran (SSM
   `/cdk-bootstrap/<qualifier>/version` must exist) and where the public
   site deploys.
3. **ACM** — `lxsoftware-admin-web:AdminWebCertificateArn` in the CDK
   parameter file must be an **ISSUED** certificate in **us-east-1**.
4. **Cloudflare** — proxy **off** (gray cloud) for ACM validation and the
   `admin` CNAME.
5. **Google OAuth client** — add
   `https://<cognito-domain>/oauth2/idpresponse` to the authorized
   redirect URIs before the first Hosted UI sign-in.
6. **Docker / QEMU** — `AdminApiFn` bundles Pillow for `linux/arm64`;
   `deploy-backend.yml` and `cdk-diff.yml` register QEMU with
   `docker/setup-qemu-action`. For template-only synth set
   `CDK_SKIP_PYTHON_PIP=1`.

After the first deploy, the value in the production environment secret
`ADMIN_FEDERATED_EMAIL_ALLOWLIST` is the complete admin list: an unlisted
Google account is refused at sign-in (**This account is not authorized.**),
and every listed address is a full administrator. The Cognito **Users**
page only shows accounts that have already signed in.

GitHub does not show the secret again after you save it. `noEcho` masks
`AdminFederatedEmailAllowlist` in the stack console and in
`describe-stacks`. The resolved list remains `ADMIN_EMAIL_ALLOWLIST` on
`PreTokenGenerationFn`. `get-function-configuration` returns it to a
caller who can `kms:Decrypt` `alias/lxsoftware-admin/shared`. Each gate
log line has that attempt's email and `allowlist_size`; the log does not
include the full list. Read the Lambda value before replacing the secret,
then write the whole list back. An address you leave out loses `admin`
on its next token refresh.

```bash
FN=$(aws lambda list-functions --region ap-southeast-1 \
  --query "Functions[?contains(FunctionName, 'PreTokenGenerationFn')].FunctionName" \
  --output text)
aws lambda get-function-configuration --region ap-southeast-1 \
  --function-name "$FN" \
  --query 'Environment.Variables.ADMIN_EMAIL_ALLOWLIST' --output text
```

Keep the repository variable until a deploy of this workflow has succeeded
and you will not revert it. A revert makes **Deploy Backend** read the
variable again. With the variable already deleted, that deploy passes an
empty allow-list, and the guard is gone with the revert.

Sign-in is Google only. There is no password sign-in. If Google sign-in
fails, correct `ADMIN_GOOGLE_CLIENT_SECRET` or
`ADMIN_FEDERATED_EMAIL_ALLOWLIST` and run **Deploy Backend**. Further
recovery needs an IAM principal that can administer the user pool.

The deploy that drops the native bootstrap user leaves that user in the
pool, because the old custom resources had no delete action. The token
gate refuses that user on the next refresh even when the address is still
on the allow-list, because the user is not a Google identity. After the
deploy succeeds, delete the user in the Cognito console, then delete the
GitHub variable `ADMIN_BOOTSTRAP_EMAIL` and the secret
`ADMIN_BOOTSTRAP_TEMP_PASSWORD`. If that address is also a Google admin,
leave it on the allow-list. If it was only the native account, remove it
from `ADMIN_FEDERATED_EMAIL_ALLOWLIST` and run **Deploy Backend** again so
a later Google sign-in for that address is not an administrator. Deleting
the user removes the account. Taking the address off the list does not
invalidate a token by itself.

## 1. CDK Bootstrap and ACM

Bootstrap the stack region and `us-east-1` ([`setup.md`](./setup.md#3-cdk-bootstrap)).
Request a certificate for `admin.lx-software.com` in **us-east-1**, validate
by DNS in Cloudflare with proxy disabled, wait for **ISSUED**, and set
`lxsoftware-admin-web:AdminWebCertificateArn` in the CDK parameter file.

## 2. Deploy admin infrastructure

Run **Deploy Backend** (or `cdk deploy` locally with the same parameters
from `backend/infrastructure/params/*.json`; see that folder's README for
the key list). Confirm both stacks finish:

- `lxsoftware` — Cognito, DynamoDB, S3 assets, HTTP API, SES inbound rule
  set, Executive Board schedules
- `lxsoftware-admin-web` — S3 origin + CloudFront for the SPA

**Deploy Admin Web** reads `UserPoolClientId`, `CognitoDomain` (the full
`https://` origin), and `AdminApiBaseUrl` from this stack when it builds
the SPA. The CloudFront domain is the DNS target for `admin.lx-software.com`.

Run **CDK Diff** on this revision before the first deploy that removes the
bootstrap user. The user pool and the app client update in place
(`AuthUserPool8115E87F`, `AuthUserPoolUserPoolClientBB863FCC`). The diff
also deletes the `BootstrapAdmin*` custom resources and the two bootstrap
parameters. A replacement of the user pool or the app client would change
the client id the SPA reads from the stack outputs. Those logical ids are
pinned in `backend/infrastructure/test/lxsoftware-stack.test.ts`.

If a deploy leaves `lxsoftware` in `UPDATE_ROLLBACK_FAILED` on a resource
with no physical counterpart (a stage that references routes created in
the same changeset, or the `SiutindeiDataApiReceivablesSchema*` custom
resource), continue the rollback skipping that logical id, then redeploy:

```bash
aws cloudformation continue-update-rollback \
  --stack-name lxsoftware --resources-to-skip <logical-id>
```

### Admin web bucket policy

`lxsoftware-admin-web` used to declare two `AWS::S3::BucketPolicy` resources
on the SPA origin bucket: the bucket's own policy (`enforceSSL` deny plus the
OAC read grant CDK adds for `S3BucketOrigin.withOriginAccessControl`) and a
hand-written `AdminWebBucketPolicy` that repeated the OAC grant. S3 keeps one
policy per bucket, so whichever CloudFormation applied last was live and the
other's statements were dropped. The CDK synth reported it as
`Primary identifiers {'Bucket': …} should have unique values`.

The migration is two deploys because deleting an `AWS::S3::BucketPolicy`
calls `DeleteBucketPolicy`, which would wipe the merged policy in the same
run:

1. Current `main`: the bucket's own policy names its OAC statement
   (`AllowCloudFrontServicePrincipalReadOnly`), is applied after the legacy
   resource, and the legacy `AdminWebBucketPolicy` has `DeletionPolicy:
   Retain`. After this deploy the live policy is the complete one. Confirm
   with `aws s3api get-bucket-policy --bucket <origin bucket>`: both the
   `aws:SecureTransport` deny and the CloudFront allow must be present.
2. Done: the `legacyBucketPolicy` block and its `DependsOn` are gone, and
   `test/lxsoftware-admin-web-stack.test.ts` asserts a single policy.
   Retain means CloudFormation drops the resource from the stack without an
   API call, so the live policy is untouched and the synth warning
   (`CloudFormation-Validate::E3019`) is gone.

## 3. DNS and Google IdP

Create a **CNAME** from `admin.lx-software.com` to the CloudFront domain
(Cloudflare proxy off). Add the Cognito `idpresponse` URL to the Google
OAuth client. Do **not** edit Cognito app client callback URLs in the
console; CDK owns them from `AdminWebDomainName` and overwrites drift.

## 4. Deploy the admin SPA

Run **Deploy Admin Web** (on `main` when `apps/admin_web/**`
or this workflow change, after a
successful **Deploy Backend** on `main`, or manually). It builds
`apps/admin_web` with production `VITE_*` values, then
`s3-cloudfront-deploy` with profile `admin-hashed` uploads hashed
`dist/assets/**` with a long immutable cache, uploads `index.html` with
`no-cache`, and invalidates CloudFront. The workflow reads
`AdminWebBucketName` and `AdminWebDistributionId` from
`lxsoftware-admin-web`. Root dotfiles are not uploaded.

## 5. Smoke tests

1. Open `https://admin.lx-software.com`; the login screen appears.
2. **Sign in with Google** (allow-listed email) and complete Hosted UI.
3. Tokens exist in `sessionStorage`.
4. `GET /health` without auth → **200**; `GET /me` with
   `Authorization: Bearer <id_token>` → **200**.
5. Presigned **POST** upload and confirm; a DynamoDB row exists under
   `ASSET#…` / `META`.
6. Sign out, reload, and land on the login screen again.
7. **Sign in with Google** using an address that is **not** on
   `ADMIN_FEDERATED_EMAIL_ALLOWLIST`: Cognito bounces back to the login
   screen with **This account is not authorized.**, `sessionStorage` holds
   no tokens, and the Cognito **Users** page shows no new user.

## Asset list index

The Assets page lists `gsi1pk = ASSET`, newest first. A row written before
that index was stamped does not appear until this backfill runs. Download by
object key still works. The filter searches the index, so it is not limited
to the rows already on screen.

Run the dry run first. It writes nothing. `pending` is how many rows would
change. `--apply` writes `gsi1pk`, `gsi1sk`, and a missing file name or owner.
`updated` is how many rows were written. A second apply skips rows that
already have the index.

```bash
AWS_REGION=ap-southeast-1 \
ASSETS_BUCKET_NAME=<AdminApiFn ASSETS_BUCKET_NAME> \
python3 scripts/backfill-asset-index.py

AWS_REGION=ap-southeast-1 \
ASSETS_BUCKET_NAME=<same bucket> \
python3 scripts/backfill-asset-index.py --apply
```

`ASSETS_BUCKET_NAME` is the value on `AdminApiFn`. With it set, a row that
has no `uploadedAt` takes S3 `LastModified`. Without it, that row stays on
the list with a blank upload time and sorts last. A missing object does not
stop the run. A row deleted between the scan and the update is not recreated.

Apply before the deploy that ships this list, then once more after deploy so
uploads made in between are included. The previous list scan ignores the new
attributes, so applying first does not change the old page. A console left
open across the deploy shows "The asset list was refreshed" the next time
Load more runs, and then loads the first page again.

## Auditing admin sign-ins

Every sign-in, token refresh and first federated sign-up passes through the
`PreTokenGenerationFn` Lambda, which logs one JSON line per decision. To see
who signed in and why they were allowed, run this CloudWatch Logs Insights
query against that function's log group (named
`lxsoftware-AuthPreTokenGenerationFnLogGroup…`; it is the
`AuthPreTokenGenerationFnLogGroup` resource of the `lxsoftware` stack):

```
fields @timestamp, email, username, trigger_source, decision, matched_admin,
       google_identity, in_admin_group, allowlist_size
| filter tag = "admin_auth_gate" or tag = "pre_token_generation"
| sort @timestamp desc
```

`decision` is `grant_admin` (allow-listed Google identity), `deny_token`,
`deny_sign_up`, or `allow_sign_up`. A `matched_admin: true` line with
`google_identity: false` is a native user, including a refresh of the old
bootstrap user; group membership does not grant a token. Lines tagged
`pre_token_generation` are from before the fail-closed gate; there
`matched_admin: true` is the only way the token carried `admin`. A
`matched_admin: true` line for an address you did not expect means that
address is in `ADMIN_FEDERATED_EMAIL_ALLOWLIST` — read the live list from
`PreTokenGenerationFn` as in the pre-deploy checklist, remove that address,
write the whole list back to the production environment secret, and run
**Deploy Backend**. The next token refresh for that account is refused. The HTTP API access log (`claimEmail`,
`claimGroups`) and `admin_auth_denied` lines on `AdminApiFn` show the same
identity on the API side.

## Local UI without a stack

`npm run dev` needs a real Cognito pool and API. `npm run dev:mock` (from
`apps/admin_web`) loads `.env.mock`, signs in with a fake admin token and
serves `src/lib/mock/fixtures.ts`. Never set `VITE_ADMIN_MOCK=1` on a
production build.

## Read-only debugging identity

Investigators (including Cursor cloud agents) authenticate as the IAM user
`cursor-cloud-agent`. It has no managed policies; attach the inline policy
`lxsoftware-cloud-agent-read` to let it read S3 access logs, assets-bucket
metadata (never the statements themselves) and query the admin tables:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ReadAssetsAccessLogs",
      "Effect": "Allow",
      "Action": ["s3:ListBucket", "s3:GetObject"],
      "Resource": [
        "arn:aws:s3:::lxsoftware-admin-assets-logs-<ACCOUNT_ID>-ap-southeast-1",
        "arn:aws:s3:::lxsoftware-admin-assets-logs-<ACCOUNT_ID>-ap-southeast-1/*"
      ]
    },
    {
      "Sid": "ReadAssetsBucketMetadata",
      "Effect": "Allow",
      "Action": [
        "s3:GetBucketCORS", "s3:GetBucketPolicy", "s3:GetBucketLocation",
        "s3:GetBucketVersioning", "s3:GetBucketLogging", "s3:GetEncryptionConfiguration"
      ],
      "Resource": ["arn:aws:s3:::lxsoftware-admin-assets-<ACCOUNT_ID>-ap-southeast-1"]
    },
    {
      "Sid": "ReadAdminTables",
      "Effect": "Allow",
      "Action": ["dynamodb:GetItem", "dynamodb:Query", "dynamodb:DescribeTable"],
      "Resource": [
        "arn:aws:dynamodb:ap-southeast-1:<ACCOUNT_ID>:table/lxsoftware-admin-audit-log",
        "arn:aws:dynamodb:ap-southeast-1:<ACCOUNT_ID>:table/lxsoftware-admin-records"
      ]
    },
    {
      "Sid": "ReadBoardSesIdentities",
      "Effect": "Allow",
      "Action": ["ses:GetEmailIdentity"],
      "Resource": [
        "arn:aws:ses:ap-southeast-1:<ACCOUNT_ID>:identity/siutindei.com",
        "arn:aws:ses:ap-southeast-1:<ACCOUNT_ID>:identity/partners.siutindei.com"
      ]
    },
    {
      "Sid": "RetryBoardSesDkim",
      "Effect": "Allow",
      "Action": ["ses:PutEmailIdentityDkimAttributes", "ses:PutEmailIdentityMailFromAttributes"],
      "Resource": [
        "arn:aws:ses:ap-southeast-1:<ACCOUNT_ID>:identity/siutindei.com",
        "arn:aws:ses:ap-southeast-1:<ACCOUNT_ID>:identity/partners.siutindei.com"
      ]
    }
  ]
}
```

```bash
aws iam put-user-policy --user-name cursor-cloud-agent \
  --policy-name lxsoftware-cloud-agent-read --policy-document file://policy.json
# remove:
aws iam delete-user-policy --user-name cursor-cloud-agent --policy-name lxsoftware-cloud-agent-read
```

`ReadBoardSesIdentities` lets a Health `AWS_SES_DKIM_PENDING_TO_FAILED` be
diagnosed; `RetryBoardSesDkim` is only needed for
`scripts/sync-ses-sending-dns.py --retry` and can be left out.
No `s3:GetObject` on the assets bucket, no `dynamodb:Scan`, no KMS
(AWS-managed keys). CloudWatch Logs read access is a separate policy on the
user. S3 access logs under `assets-data-bucket/` follow the standard S3 log
format; for presigned-upload failures look at `Operation`
(`REST.POST.OBJECT`), `HTTP status` (204 = success) and `Error Code`
(`AccessDenied`, `EntityTooLarge`, `MalformedPOSTRequest`).

## Public API keys

The HTTP API mirrors admin endpoints under `/v1/partner/*`, authenticated with
a static key in the `Authorization: Bearer` header instead of a Cognito JWT. Keys are
scoped; existing keys stay GET-only unless minted or updated with
`allowWrite`.

| Route | Mirrors |
|-------|---------|
| `GET /v1/partner/finance`, `/v1/partner/finance/history`, `/v1/partner/finance/quotes`, `/v1/partner/records`, `/v1/partner/fx/rates` | the JWT GETs (finance stays GET-only) |
| `GET /v1/partner/lx-software/linkedin/posts` | LinkedIn posts (text, pillar, time, reactions, comments, impressions). Published only unless `?status=` names `drafted`, `approved`, `archived`, `failed`, a comma-separated list, or `all` |
| `POST /v1/partner/lx-software/linkedin/posts` | Create a drafted post from `body`, `firstComment`, `hashtags`, and `pillar`. Same key, `allowWrite`, and `PublicApiWritesEnabled` |
| `GET` / `PUT` / `DELETE /v1/partner/lx-software/linkedin/posts/{id}` | Read one post, update those four fields, or archive it. A published post cannot be edited or archived here |
| `GET /v1/partner/siutindei/board` and `GET /v1/partner/siutindei/board/{proxy+}` | every JWT GET under `/v1/admin/siutindei/board` |
| `PUT` / `POST` / `DELETE /v1/partner/siutindei/board/{proxy+}` | the matching JWT write, when the key has `allowWrite` and `PublicApiWritesEnabled` is `true` |

Assets and parse-job endpoints are not mirrored. `/v1/partner/records`
excludes `BOARD#` rows. Legacy keys with only `scope=read` are finance-only.
The handler enforces scopes, the write flag and the kill switch
(`PUBLIC_READ_PATHS` / `PUBLIC_BOARD_PREFIX` in `dispatch.py`).

| Scope | Routes |
|-------|--------|
| `finance` | `/v1/partner/finance`, `/v1/partner/finance/history`, quotes, records, FX (GET only) |
| `siutindei-board-ops` | overview, staff, tasks, breakers, review, holds, ramp, tools, tool-calls; writes on those heads with `allowWrite` (except owner-only) |
| `siutindei-board-full` | every JWT GET under `/v1/admin/siutindei/board` except the PII heads; matching writes with `allowWrite`, including `GET …/decisions/review`, `POST …/decisions/catalog` (add a focus area), and `POST …/decisions/tasks/{id}` (accept or return). Not approve, not cancel |
| `siutindei-board-delegate` | on top of the path's own scope and `allowWrite`: reject an approval (note required), dismiss a task (note required), and `POST …/settings/focus`. Not approve |
| `siutindei-pii` | unmasked mail; `allowList` / `digestTo` on overview and `GET /tools` `config.allowList`; `prospects`, `outreach`, `receivables` (with board-full); prospect import / PUT / merge |
| `siutindei-assets` | content creative presigned URLs (GET only) |
| `lxsoftware-linkedin` | `GET /v1/partner/lx-software/linkedin/posts` and `GET …/posts/{id}`. Text, time, and impression, reaction, and comment counts. No `status` parameter returns published posts. `?status=drafted` (also `approved`, `archived`, `failed`, a comma-separated list, or `all`) returns those posts on the same key; each item carries `status`. With `allowWrite`, `POST` creates a draft, `PUT …/posts/{id}` updates `body`, `firstComment`, `hashtags`, and `pillar`, and `DELETE …/posts/{id}` archives a post that is not published. No approve, mark-posted, regenerate, picture, connection, or tokens. A use sends the same partner-key mail as the other partner routes, one mail per key and kind per 10 minutes |

Writes need **`allowWrite`** on the key (`create --allow-write` or
`set-write`) **and** stack parameter **`PublicApiWritesEnabled=true`**
(CDK default `false`; production `true`). Denied writes return **403**
`{"message": "Forbidden", "reason": "writes_disabled"|"key_read_only"|"owner_only"|"scope"}`;
GET denials stay 404; unknown keys get API Gateway 401/403. Owner-only
even for a write key: `PUT settings` / `boundaries` / `tools`,
`POST approvals/{id}/approve|reject`, `code/promote`, `code/sync-staging`, `catalog/preview`, `catalog/import`,
`catalog/skip`, `catalog/requeue`, `catalog/reimport`,
`ramp/{classKey}/promote|pause`, `mail/selftest`, `DELETE chat/{persona}`,
`POST meetings/{id}/cancel`, `POST tasks/{id}/cancel`, `POST staff/tick`.
A key that also has `siutindei-board-delegate` may reject (not approve),
dismiss a task, and `POST …/settings/focus`. Each of those needs a note
except focus. Focus accepts only `districtsFirst`, `typesEnabled`,
`qualifiedPerWeek`, `microBatchEnabled`, and `autoImport: false`.
The owner sets the same weekly number in the console under Settings →
Partnerships. That save is the owner-only `PUT /settings`.
`PUT settings` stays owner-only, so caps, holds and the tool matrix do not
move. The decision is stored on the row and as a board update naming the key.

A full-scope write key, without delegate or `siutindei-pii`, may also:

| Route | Effect |
|-------|--------|
| `GET …/decisions/review` | Hour and sample size. `digestTo` is blank without `siutindei-pii`, the same as the overview |
| `POST …/decisions/approvals/{id}` | Refused for a key (`approving stays with the owner`), before the card is decided. `POST …/approvals/{id}/approve` stays owner-only |
| `POST …/decisions/catalog` | `addFocusAreas` only (area id or name, such as Repulse Bay). The add keeps the areas already in force, including Stanley when none are stored. A replacement list, micro-batch, and auto-import are refused; those last two stay on `POST …/settings/focus` |
| `POST …/decisions/tasks/{id}` | `action` of `accept` or `return`. `return` needs `note`. `cancel` is refused; dismiss a task on `POST …/tasks/{id}/cancel`. A key accept is labelled `key:` and does not skip the evidence check |
| `GET` / `POST …/calendar`, `PUT` / `DELETE …/calendar/{id}`, `POST …/calendar/seed` | Founder's calendar. A full-scope key creates, reads, updates, ticks, and deletes. `POST …/calendar/seed` adds the planned rows once. Ops and delegate keys are out of scope |
| `POST …/asks/{id}/answer` | Owner only. A partner key with board scope is refused (`owner_only`, 403). The body is yes, no, or one line. Yes and no release or hold a decision ask. A fact ask records the answer |

`siutindei-board-ops` cannot call `/decisions`. A key write is stored as a board update naming the key. An owner using the same route does not get that extra update.

`PUT charter` / `brief` / `members` and `POST updates` / `tasks` / `chat`
feed persona and staff prompts, so a leaked write key can steer the board
within the existing propose / act / hold boundaries. Mint write keys with
`--allowed-cidrs` and a short `--expires-at`. `POST` is not idempotent; the
1 req/s write throttle limits accidental duplicates.

Without `siutindei-pii`, mail is aliased, allow-list / digest addresses
are stripped (a blank `settings.review.digestTo` on the public overview
means the key lacks the scope, not that it is unset) and `prospects` /
`outreach` / `receivables` return 404. Without `siutindei-assets`,
creative GETs return the object key only.

Keys expire in **90 days** unless `--expires-at` is set; optional
`--allowed-cidrs` fail closed when the client IP is missing. The
`PublicApiKeyAuthorizerFn` authorizer looks up the scrypt digest
(`pk = APIKEY#<digest>`, `sk = META`; only the digest is stored or
logged) and API Gateway caches verdicts **60 seconds** per key + source
IP, so revocation takes up to that long. Throttles: GET 2 req/s burst 10;
board writes 1 req/s burst 5.

Every partner-key use emails `settings.review.digestTo` from
`security@lx-software.com` (display name `LX Software Security`). The subject is
`Partner key used`. Reads, writes, and denied known keys
(revoked, expired, or outside the CIDR list) each send one mail per product
and key per 10 minutes. A read does not silence a later write or denial.
The mail names the key id and never the secret. Notification needs `digestTo`
and `SiutindeiBoardMailSendingEnabled`; the request succeeds either way.
The stack creates `LxSoftwareSecuritySendingIdentity` for the address
`security@lx-software.com` under that same switch, with MAIL FROM
`mail.lx-software.com`. It does not create a domain identity for
`lx-software.com`. Board replies stay on `SiutindeiBoardMailDomain`.

The send grant sits on the admin Lambda role (`SiutindeiBoardMailSendPolicy`).
It allows `From` `security@lx-software.com` for any code in that function.
`send_plan` accepts the address only when `sent_by` is `partner-key`.

Production already sets `SiutindeiBoardMailSendingEnabled` to `true`, so the
first deploy creates the address identity and SES sends the verification
message immediately. Create the `security@lx-software.com` mailbox in iCloud
before that deploy. The zone MX is iCloud, and this repository does not route
that mailbox. The link in the verification message expires 24 hours after SES
sends it. If the mailbox does not exist yet, the message bounces. After the
mailbox exists, resend the verification from the SES identity page, or delete
the identity and deploy again so SES sends a new link. Until the link is
opened, SES refuses the send and the partner request still succeeds. If the
address identity already exists in SES, CloudFormation create fails and the
deploy rolls back. A failed send logs `lx_mail_failed` with the catalogue id
and the SES error code, and no address, then `public_api_notify_failed`.

The address identity has no Easy DKIM tokens. SES signs as `amazonses.com`.
`_dmarc.lx-software.com` is `v=DMARC1; p=none` (checked 2026-12-10). DMARC
alignment for this mail is SPF on `mail.lx-software.com`, which the script
publishes as `v=spf1 include:amazonses.com ~all`. A forwarder that rewrites
the envelope, including a `digestTo` that forwards to iCloud, fails DMARC.
`p=none` does not reject that copy.

Confirm `mail.lx-software.com` has no MX and no TXT before the first run.
The script replaces a Cloudflare record of the same name and type. Checked
2026-12-10: that name had neither. Then publish the MAIL FROM records:

```bash
dig +short MX mail.lx-software.com
dig +short TXT mail.lx-software.com
CLOUDFLARE_API_TOKEN=... python3 scripts/sync-ses-sending-dns.py \
  --domain security@lx-software.com --zone lx-software.com --retry
```

Reverting this stack and deploying again deletes
`LxSoftwareSecuritySendingIdentity`. The MX and SPF records on
`mail.lx-software.com` stay in Cloudflare until removed by hand.

`findingalpha`, `evolvesprouts`, and `siutindei` do not send this mail
themselves. Their admin function invokes `lxsoftware-partner-key-notify`
by that name, in the same account and region as this stack. The function
keeps only a report for one of those three products and then invokes this
function. A product deploy does not read the function ARN. Until this
function exists, the report fails open and the partner request still
succeeds. Replacing the function keeps the name. The four stacks are
separate apps; the shared account is the single-invoice layout in the AWS
bill section below, and it was not checked against live account ids.
A key those products reject in the authorizer (revoked, expired, or
outside the CIDR list) never reaches the handler, so it sends no mail.
This API still mails those denials. The follow-up is
`docs/plans/2026-12-09-partner-key-authorizer-denials.md`.
Audit rows for key writes use `USER#apikey:<keyId>`.

Mint a Cloud Agent key as `finance,siutindei-board-ops`, not
`siutindei-board-full`, and without `--allow-write` unless it should
mutate board state. Add `lxsoftware-linkedin` when that agent should read
or, with `--allow-write`, edit LinkedIn drafts. A key minted without that scope does not gain it
on deploy. The list follows every index page, once per requested status.
`truncated` is true only when a status stops after 50 pages. `?status=drafted`
reads the unpublished queue; the default read stays published posts.

```bash
# Mint (prints the key exactly once; keys look like lxpk_…)
python3 scripts/manage-public-api-keys.py create --label "reporting" \
  --scopes finance,siutindei-board-ops --expires-at 2027-01-01 \
  --allowed-cidrs 203.0.113.0/24

# Write-capable key (also flip lxsoftware:PublicApiWritesEnabled=true)
python3 scripts/manage-public-api-keys.py create --label "board-writer" \
  --scopes finance,siutindei-board-ops --allow-write

# Toggle write, list, revoke
python3 scripts/manage-public-api-keys.py set-write --key-id <keyId> --allow-write
python3 scripts/manage-public-api-keys.py set-write --key-id <keyId> --read-only
# set-scopes replaces the list. Copy it from `list` and add the new scope.
python3 scripts/manage-public-api-keys.py set-scopes --key-id <keyId> \
  --scopes finance,siutindei-board-full,siutindei-board-delegate
python3 scripts/manage-public-api-keys.py list
python3 scripts/manage-public-api-keys.py revoke --key-id <keyId>
```

**Via GitHub Actions:** **Manage Public API Keys**
(`.github/workflows/manage-api-keys.yml`) runs the same script through
`GitHubActionsRole` and the `production` environment. One-time setup: add
the `PUBLIC_API_KEY_GPG_PASSPHRASE` secret. Because the repository and its
logs are public, a minted key is emitted as a gpg-encrypted block in the
run summary (`gpg --decrypt key.asc`). `list`, `revoke`, `set-write` and
`set-scopes` print to the summary directly. `set-scopes` replaces the list.

Set `ADMIN_API_BASE_URL` in your shell to the `AdminApiBaseUrl` output of
the `lxsoftware` stack. It is not a GitHub variable.

```bash
curl -H "Authorization: Bearer lxpk_..." "$ADMIN_API_BASE_URL/v1/partner/finance"
# History pages with limit (max 200). This route allows 10 requests per second.
# baseline and resync versions use the actor and time of the save that recorded them.
curl -H "Authorization: Bearer lxpk_..." \
  "$ADMIN_API_BASE_URL/v1/partner/finance/history?sheet=investments"
curl -H "Authorization: Bearer lxpk_..." "$ADMIN_API_BASE_URL/v1/partner/lx-software/linkedin/posts"
curl -H "Authorization: Bearer lxpk_..." "$ADMIN_API_BASE_URL/v1/partner/lx-software/linkedin/posts?status=drafted"
curl -X POST -H "Authorization: Bearer lxpk_..." -H "Content-Type: application/json" \
  -d '{"body":"A hook.","firstComment":"The detail.","hashtags":["CDK"],"pillar":"platforms"}' \
  "$ADMIN_API_BASE_URL/v1/partner/lx-software/linkedin/posts"
curl -X PUT -H "Authorization: Bearer lxpk_..." -H "Content-Type: application/json" \
  -d '{"body":"A shorter hook.","firstComment":"The detail."}' \
  "$ADMIN_API_BASE_URL/v1/partner/lx-software/linkedin/posts/li_abc"
curl -X DELETE -H "Authorization: Bearer lxpk_..." \
  "$ADMIN_API_BASE_URL/v1/partner/lx-software/linkedin/posts/li_abc"
curl -H "Authorization: Bearer lxpk_..." "$ADMIN_API_BASE_URL/v1/partner/siutindei/board/breakers"
curl -X POST -H "Authorization: Bearer lxpk_..." -H "Content-Type: application/json" \
  -d '{"assignee":"support","brief":"Triage inbound"}' \
  "$ADMIN_API_BASE_URL/v1/partner/siutindei/board/tasks"
```

## Statement PDF import

The admin SPA polls parse jobs for up to eight minutes
(`apps/admin_web/src/hooks/useParseStatement.ts`). That window matches the
`lxsoftware` stack Lambda timeout (300s), `OPENROUTER_TIMEOUT_SECONDS`
(210s), and `PARSE_JOB_STUCK_SECONDS` (420s) on `AdminApiFn`. Change those
together when extending OCR-heavy parsing.

## Enable Banking account sync

The **Banking** page links PSD2 bank accounts via
[Enable Banking](https://enablebanking.com) and refreshes `recordedValue`
on the finance **Accounts** sheet from live balances ("Sync now" plus a
daily EventBridge Scheduler schedule `lxsoftware-admin-bank-sync` at 05:30 HKT). Only balances are read.
Authentication is an RS256 JWT signed by the stack's asymmetric KMS key
(`alias/lxsoftware-admin/enable-banking`, `backend/lambda/admin/bank_sync.py`);
no private key material leaves KMS. The feature stays off until
`EnableBankingAppId` is set.

One-time setup:

1. Deploy the stack (the KMS key exists even while the feature is off).
2. Export the public key as PEM with admin AWS credentials:

   ```bash
   { echo "-----BEGIN PUBLIC KEY-----"
     aws kms get-public-key --key-id alias/lxsoftware-admin/enable-banking \
       --region ap-southeast-1 --query PublicKey --output text | fold -w 64
     echo "-----END PUBLIC KEY-----"; } > enable-banking.pem
   ```

3. Create an account at enablebanking.com, register a **production**
   application, paste the PEM as the certificate and add the redirect
   URLs `https://<AdminWebDomainName>/banking/callback` and
   `http://localhost:5173/banking/callback`.
4. Activate the application by linking your own accounts ("Activate by
   linking accounts"). Restricted applications can only read accounts you
   link, which is this use case.
5. Set the application id as `lxsoftware:EnableBankingAppId` in
   `backend/infrastructure/params/*.json` and redeploy. Blank keeps the
   feature off.

Then **Banking → Connect a bank**, map each linked account to an
Accounts-sheet record and run **Sync now**. Consents expire per PSD2 (90
days for most UK banks; the stack caps requests at 180 days); reconnect
from the same page.

## Executive Board

Design: [`../architecture/executive-board.md`](../architecture/executive-board.md).
Everything runs on `AdminApiFn` and the records table.

### Stack parameters

All optional, set in `backend/infrastructure/params/*.json`; an unknown
`lxsoftware:*` key fails `cdk deploy`. Naming: board-only knobs are
`SiutindeiBoard*`; Siu Tin Dei product resources are `Siutindei*`;
stack-wide knobs are unprefixed. Lambda env vars stay short
(`BOARD_*`, `OUTREACH_*`).

| Parameter | Purpose |
|-----------|---------|
| `OpenRouterApiKeySecretArn` | Existing secret (also used by statement parsing). Must be JSON with named keys `statement-parser`, `executive-board`, and `management` (a Management API key, not an inference key). |
| `SiutindeiBoardGitHubRepo` | `owner/name` to read (default `lx-software-ltd/siutindei`). |
| `SiutindeiBoardToolsEnabled` | `true` (default) / `false`. Deploy-time kill switch for every tool call. |
| `SiutindeiBoardStaffEnabled` | `false` (default) / `true`. Deploy-time kill switch for staff tasks; fail-closed (`1|true|yes|on`), set on `AdminApiFn` and `InboundStatementMailFn`. Production sets `true`; the Staff UI toggle is still required. |
| `PublicSiteOrigins` | CSV of extra browser origins on the HTTP API CORS list (admin origin always included). Needed by the public newsletter form. |
| `PublicApiBaseUrl` | Public base URL of the HTTP API for unsubscribe / confirm links. Blank uses `https://ApiCustomDomainName` when that domain is on, otherwise the CloudFormation endpoint. |
| `SiutindeiBoardOutreachSendingDomain` / `SiutindeiBoardOutreachFromLocalPart` | Cold-outreach From (`partnerships@partners.siutindei.com`). Publish the three `SiutindeiOutreachDkimCnameN` outputs (or run `python3 scripts/sync-ses-sending-dns.py --domain partners.siutindei.com --retry`) plus MAIL FROM MX + TXT and DMARC before `outreach_send` will send. SES Easy DKIM that sits in `FAILED` does not re-check DNS on its own. |
| `SiutindeiBoardAwsStackPrefix` / `SiutindeiBoardAwsLambdaNames` | Alarm-name prefix (default `siutindei`) and CSV of siutindei Lambda names for `aws_lambda_health`. `aws_monthly_cost` filters by the `Project` tag and falls back to the account (`scope: account`). |
| `SiutindeiClusterArn` | Aurora cluster ARN. When set, CDK enables the HTTP Data API and applies `scripts/siutindei/receivables.sql`; required for `finance` / `product` tools. |
| `SiutindeiDbSecretArn` / `SiutindeiDbSecretName` | DB credentials secret (default name `lxsoftware-siutindei-database-credentials`; RDS-owned, do not recreate). |
| `SiutindeiBoardMetaVerifyToken` | Meta GET verify token (not a Secrets Manager secret). Set it as the GitHub Actions secret `SIUTINDEI_BOARD_META_VERIFY_TOKEN` on the `production` environment. **Deploy Backend** passes it only when the secret is non-empty. |
| `SiutindeiBoardMetaPageId` / `MetaIgUserId` / `MetaWaPhoneNumberId` / `MetaAdAccountId` / `MetaWabaId` | Graph ids for the `meta` tools. |
| `SiutindeiBoardAppStoreConnectAppId` / `AppStoreConnectVendorNumber` / `GooglePlayPackageName` | Store ids if not inside the secrets. The vendor number is needed for Apple download counts. |
| `SiutindeiBoardGa4PropertyIds` / `SiutindeiBoardGtmContainers` | CSV of GA4 properties; `account:container` pairs. |
| `SiutindeiBoardSearchConsoleSite` | Search Console property (`sc-domain:siutindei.com` or an https origin). Empty leaves the scoreboard rows as "needs D5". Production sets `sc-domain:siutindei.com`. |
| `SiutindeiBoardMailDomain` | Domain the board indexes (default `siutindei.com`). |
| `SiutindeiBoardMailSendingEnabled` | `false` (default) / `true`. Flip only after DKIM / SPF / DMARC are in the zone; creates the SES identity and send policy. The Lambda reads `BOARD_MAIL_SENDING_ENABLED` with the shared flag parser (`1`, `true`, `yes`, `on`). |
| `SiutindeiBoardChatModel` / `MeetingModel` / `DeepDiveModel` | Default OpenRouter slugs (`openai/gpt-4.1-mini`, `openai/gpt-4.1-mini`, `anthropic/claude-sonnet-4`); overridable in **Settings**. They are also sent as `models` fallbacks so a 429 on a cheap primary continues on the defaults. Each call turns reasoning off when that model's row allows it, and otherwise uses the lowest effort plus 1000 tokens. |
| `SiutindeiBoardCatalogImportEnabled` | `false` (CDK default) / `true`. Kill switch for `catalog_import`; preview and local dry-run work while it is off. Production is `true`. |
| `SiutindeiAdminApiBaseUrl` / `SiutindeiUserPoolId` / `SiutindeiBoardImporterClientId` / `SiutindeiBoardCatalogManagerId` | siutindei admin API base URL, Cognito user pool and importer app client for the catalog importer user, and the default manager id stamped on imported organisations. Blank until the product side exists. Production sets the base URL to `https://api.siutindei.com`. The importer appends `/v1/admin/imports`. |
| `ApiCustomDomainName` / `ApiCustomDomainCertificateArn` | Optional `api.lx-software.com` and its certificate in **ap-southeast-1**. Both empty, or the disabled placeholders, leave the custom domain off. Production sets the hostname and `<FROM_GITHUB_SECRET: CDK_PARAM_API_CUSTOM_DOMAIN_CERTIFICATE_ARN>`. |

### API hostname

The HTTP API is also served at `https://api.lx-software.com`, the same
shape as findingalpha's `api.findingalpha.app`. The certificate is
requested in **ap-southeast-1**, the stack's region. It is not the
us-east-1 certificate used by CloudFront. Set the production
environment secret `CDK_PARAM_API_CUSTOM_DOMAIN_CERTIFICATE_ARN` when
the certificate is **ISSUED**. An empty secret leaves the custom domain
off, and the execute-api URL keeps working for the admin SPA.

The DNS record is a DNS-only CNAME to the stack output
`ApiCustomDomainTarget` (a `d-<id>.execute-api.ap-southeast-1.amazonaws.com`
name). It does not point at `<api-id>.execute-api.ap-southeast-1.amazonaws.com`,
and Cloudflare does not proxy it. The record is published in the
`lx-software.com` zone. There is no repository script for it.

### Secrets

The `lxsoftware-admin-siutindei-board-*` secrets are **imported by name**
(they outlive stack rollbacks under `RemovalPolicy.RETAIN`); CDK grants
`AdminApiFn` read and never recreates them. Replace the dummy values in
Secrets Manager (`ap-southeast-1`):

| Secret | Replace with |
|--------|--------------|
| `…-board-github-token` | Fine-grained PAT scoped to `siutindei`: Contents **read and write**, Issues read/write, Pull requests **write**, Actions **read and write**, Metadata read, Security events read (for CISO findings). Public reads work without it. |
| `…-board-search-api-key` | Brave Search key; until then `research` falls back to OpenRouter `:online`. |
| `…-board-meta-token` / `…-board-meta-app-secret` | Meta System User long-lived token; app secret for `X-Hub-Signature-256`. |
| `…-board-app-store-connect-key` | JSON `{keyId, issuerId, appId, vendorNumber, privateKey}` (`.p8` body in `privateKey`). |
| `…-board-google-play-sa` | Play Console service-account JSON (+ `packageName` if not a parameter). |
| `…-board-google-analytics-sa` | Dedicated GA4 / GTM service-account JSON (not the Play key); may carry `propertyIds` / `gtmContainers`. |
| `…-board-google-places-key` | Google Places API (New) key. |
| `…-board-importer-credentials` | `{username, password}` of the siutindei Cognito `importer` service user (catalog import). |
| `…-board-link-signing-key` | Generated on first deploy; leave as is. |

The seven unused `lxsoftware-admin-*` connector placeholders (github read
token, search, meta token, meta app secret, app store, play, analytics)
are not in this stack. They were created with `RemovalPolicy.RETAIN`, so
dropping them from the template leaves the Secrets Manager values in the
account. Delete those orphans in the console when they are no longer
needed. `AdminApiFn` reads the imported `lxsoftware-admin-siutindei-board-*`
secrets instead.

### OpenRouter bill (shared account)

LX Software pays one OpenRouter invoice; sibling products share it by
tagging requests. Catalog:
[`contracts/openrouter-apps.json`](../../contracts/openrouter-apps.json).

| App id | Product | How spend is recorded |
|--------|---------|----------------------|
| `statement-parser` | Statement OCR (this repo) | Metered here |
| `executive-board` | Executive Board (this repo) | Metered here |
| `linkedin` | LinkedIn drafts on LX Software (this repo) | Metered here |
| `resume` | Resume extract and tailor on LX Software (this repo) | Metered here |
| `evolvesprouts` | [lx-software-ltd/evolvesprouts](https://github.com/lx-software-ltd/evolvesprouts) | Pulled hourly (`ingestUsage`) |
| `siutindei` | [lx-software-ltd/siutindei](https://github.com/lx-software-ltd/siutindei) | Pulled hourly once `lxsoftware:siutindei` exists |
| `findingalpha` | [lx-software-ltd/findingalpha](https://github.com/lx-software-ltd/findingalpha) | Pulled hourly once `lxsoftware:findingalpha` exists |

Each request sets `HTTP-Referer` / `X-OpenRouter-Title` from the catalog,
`X-OpenRouter-App-Visibility: hidden` and a stable `user`
`{app-id}:{owner-or-workload}` (no PII). Mint one named key per app
(`lxsoftware:{app-id}`):

```bash
OPENROUTER_MANAGEMENT_API_KEY=sk-or-... python3 scripts/mint-openrouter-app-keys.py
```

or **Actions → Mint OpenRouter App Keys** (secrets
`OPENROUTER_MANAGEMENT_API_KEY` and `PUBLIC_API_KEY_GPG_PASSPHRASE`;
leave **Preview only** checked to list existing names, uncheck to mint,
decrypt the armored block with `gpg --decrypt keys.asc`). Create the
management key at
[openrouter.ai/settings/management-keys](https://openrouter.ai/settings/management-keys);
it stays in GitHub, not in AWS.

This admin's secret `lxsoftware-admin-openrouter-api-secret-*` must be
JSON — parser and board calls fail without their named field, and the
sibling pull stays at USD 0.00 without `management`:

```json
{
  "statement-parser": "sk-or-v1-parser",
  "executive-board": "sk-or-v1-board",
  "linkedin": "sk-or-v1-linkedin",
  "resume": "sk-or-v1-resume",
  "management": "sk-or-v1-management"
}
```

`management` is a [Management API key](https://openrouter.ai/settings/management-keys),
not an inference key. Leave it off the statement-parser and executive-board
fields. An hourly schedule (`lxsoftware-admin-openrouter-usage-pull`, no
board key) lists every key on the account. It calls
`GET /api/v1/activity` once for the whole account and
`GET /api/v1/activity?api_key_hash=` once per key that has usage. Catalog
keys are stored under their app id. Any other key name is its own line.
`Other` is the account total minus every key, which is where OpenRouter
Chat lands. A completed day OpenRouter has not aggregated yet is stored
as USD 0.00 and replaced on the next pull that includes it.
The current UTC day uses the key's `usage_daily` and has no call count until
Activity includes that day. A failed request leaves the previously saved
days in place and marks the bill `partial` or `http_error`. Days older
than 30 stay as last saved, so history builds from the first successful pull.

Evolve Sprouts stores `lxsoftware:evolvesprouts` in its own secret (plain
string) and tags requests with `https://evolvesprouts.com` / `Evolve
Sprouts` / `evolvesprouts:{workload}`. When siutindei gets a client, mint
`lxsoftware:siutindei` and tag with `https://siutindei.com` / `Siu Tin
Dei` / `siutindei:{workload}`. Until that named key exists, the dashboard
shows Siu Tin Dei at USD 0.00 with no spend on the key. Finding Alpha
stores `lxsoftware:findingalpha` as JSON `{"findingalpha": "<key>"}` in
the secret `findingalpha/openrouter`. Until that named key exists, the
dashboard shows Finding Alpha at USD 0.00 with no spend on the key.
Extra keys and `Other` appear on the card only in a month that has spend.

**LX Software → Dashboard → OpenRouter** (`GET /openrouter/usage`) rolls up
UTC spend by app, month-to-date by default with the previous 12 months on
the dropdown (`?from=YYYY-MM-DD&to=YYYY-MM-DD`). Sibling lines, extra key
names, and Other are the pulled Activity totals. Parser and board lines
are still metered here, so a gap between that meter and the key's own
Activity is not added to Other.

### LinkedIn drafts

LX Software → **Dashboard → LinkedIn** (`GET /lx-software/linkedin?view=plan`)
sits beside the fiscal year card. Planned is the number of approved posts
whose slot has not arrived, including an approved post that has no slot yet.
Overdue is approved posts whose slot has passed and that are still not marked
posted. The next empty slot is the first open time on the schedule, the same
instant the next approval would take, shown in Hong Kong time. The response
is only those figures plus `refreshAt`. The card refetches when the window is
focused and when `refreshAt` arrives. If that instant is more than a day
away, it waits a day and checks again, so a slot that has passed does not stay
on screen. It still renders while the statement book is loading or when that
book failed to load.

LX Software → **LinkedIn** (`/lx-software?tab=linkedin`) stores a personal
posting queue. A star on each draft row marks a favourite (`starred` on the
post); it does not change approval or copy. Rows use the `LINKEDIN#` prefix and stay out of `/records`.
Drafts are written as a senior architect with the `lxsoftware:linkedin`
key. The company name stays blocked in every draft. Draft calls turn
reasoning off (`reasoning: {enabled: false, exclude: true}`) when that
model's catalogue row allows it. The row is one `GET /api/v1/model/{author}/{slug}`,
kept for ten minutes; a failed read is tried again after a minute, and
concurrent callers share the read. A model marked reasoning-mandatory, or
that answers 400 with "Reasoning is mandatory", is called at its lowest
effort (`low` when the row lists no efforts, because every effort is then
allowed), with the trace left out of the reply. The allowance is the
ordinary 2000 plus 1000 for that trace, then 5000 after a length cut-off.
The disabled attempt and the retry share one timeout. A 400 that names
`exclude` is retried without it; a 400 that names the effort steps up once.
A learned rejection expires with the row. A reply that is still cut off
fails the batch (`linkedin_draft_parse_failed` carries `finish_reason`). `RECOMMENDED_VOICE`
is mirrored as `RECOMMENDED_LINKEDIN_VOICE` in `linkedinModel.ts`; keep
both texts identical and under 1000 characters. The Image API has no
`data_collection: deny`. Character headshots are the `linkedin_character`
job.
Generation uses the `linkedin` OpenRouter key above and books each call on the OpenRouter usage ledger.
Settings → Drafts can pin an OpenRouter model slug next to Notify; an empty field uses `OpenRouterModel` (stack default `mistralai/mistral-large-4-0`). That same slug writes the post and, when pictures are on, the scene, expression, and caption. The Picture model only draws the panel.
Voice is the tone the model must follow on new drafts and on guardrail rewrites. It overrides the default tone (first person, short lines, a closing question). Substance rules (written as I, never a company we — one `we` is allowed for a real conversation; one real situation told in the order it happened, with its system, constraint and figures; no sensationalism, buzzwords or emoji; no opening question, no moral first, no `Agree?`) and safety rules (hook length, employer, availability, pitch, blocked phrases) stay in force. **Over lunch**, **At the break**, **They asked**, and **Where it stands** fill the Voice field from `STORY_VOICES` in `linkedin_voices.py`, mirrored as `LINKEDIN_STORY_VOICES`. Over lunch is `RECOMMENDED_VOICE`. Save stores the chosen note. The per-draft shape rotation is unchanged. **Use recommended voice** fills the field with `RECOMMENDED_VOICE` from `linkedin_voices.py`, which is also the default: a plain first line specific to the story, the story in order, named constraints and figures, plain dashes, dry self-deprecation, an admitted gap, and a different way in and out for every post. The voice quotes no catchphrase, because the model copies any phrase it is given. Leave Voice blank to use the default tone only. **Example post** (`styleExample`, up to 3000 characters) is a post in the owner's own words that the system prompt shows for its register only (how plain, how much admitted, how little sold); its structure, opening formula, closing move and phrases are not to be reused. The default is `STYLE_EXAMPLE` in `linkedin_store.py`; replace it with a newer post or clear it to send no example. Within a batch each draft gets its own shape from `linkedin_draft.OPENINGS` × `CLOSINGS` × `LENGTHS` (rotating from the number of existing posts, so successive weeks differ), and the user message lists the openings and closing lines of the example, the last 12 posts, and the drafts already written. A draft that contains an emoji, a phrase from `SLOP_PHRASES` (`linkedin_draft.py`), more than one `we` / `our`, or that opens with the same three words, closes with the same four words, or shares any seven-word phrase with one of those posts (`repeat_findings`) gets the one rewrite pass, which repeats the shape. Draft temperature is 0.9. When Ideas has no `new` rows, each draft is written from a seed in `backend/lambda/admin/linkedin_seeds.py` — first-person situations from problems this codebase solved, with no company or product names — and the post stores `seedId` so a seed is not reused while others remain. Each draft also stores `generation.voiceHash` for the voice that produced it.

Reach rules sit between the substance and the safety rules in the system prompt and the voice cannot override them either (`linkedin_reach.reach_block`): a first line of at most 110 characters that opens on a figure or a person rather than a system name, one line of setting (what I build, for whom, around a full-time job, no product name), the repeatable sentence in the first third, a body of 200 to 260 words with the engineering detail in the first comment, and a closing question only this story can raise. A draft whose first line is over 110 characters or whose body is over 300 words goes to the rewrite pass (`reach_findings`); `HOOK_MAX` (210) stays the hard cap on save. The per-draft shape rotation (`OPENINGS`, `CLOSINGS`, `LENGTHS`) lives in `linkedin_reach.py` and asks for 200 to 260 words. The schema example shows a filled `firstComment`, because the model copied the empty one on every published post. The four story notes say the same length and allow the one closing question; a saved copy of an earlier note loads as the current one (`RETIRED_VOICES` in `linkedin_voices.py`). The measurements behind these rules, and what the owner does in the first hour after a post, are in `docs/architecture/linkedin-reach.md`.

When **Draw a black-and-white comic for each draft** is on (the default), the same call also returns `imageScene`, `imageExpression`, and `imageCaption`, and a separate worker (`linkedin_image`) asks OpenRouter's Image API (`POST /api/v1/images`) for one panel. The default model is `bytedance-seed/seedream-4.5`; `qwen/qwen-image-3` is the alternative named in Settings, and the owner can replace the slug. The Image API call sets resolution `2K` and waits up to `LINKEDIN_IMAGE_TIMEOUT_SECONDS` (default 200; Seedream 4.5 at 2K with a reference sheet answers in 70–120 s, and the old 90 s default failed most draws with `OpenRouter request timed out: The read operation timed out` in `linkedin_image_failed`). A model slug that OpenRouter does not know fails the draw with a 404 in the same log line; Settings only checks the slug shape. Seedream 4.5 rejects `1K` because those sizes are under its 3,686,400 pixel minimum, so a post drawing and the four character headshots never start at that tier. Pillow turns the result grayscale and fits the Settings shape (square 1200×1200, portrait 1080×1350, wide 1200×675). The caption is drawn inside the bottom of that picture, with no quotation marks, using `fonts/NotoSerif-Italic.ttf`. The same line is the LinkedIn alt text. `imageExpression` is two to five words for the face in that scene. All three are written from the post (`imageScene` up to 1200 characters, `IMAGE_SCENE_MAX`): the scene is a light gag cartoon of the author living the moment the post is about (head-scratching at a monitor full of scribbled nonsense, a wall of sticky notes), the expression is the face in that moment, and the caption always ends with a mark (`finish_caption`: a full stop unless the line ends with `?` or `!`). An owner-written post is queued for a picture on save; the worker (`picture_text`) asks the draft model for any field that is blank (`picture_brief`, `LINKEDIN_BRIEF_TIMEOUT_SECONDS` 25) and falls back to a plain desk scene when that call fails (`linkedin_picture_brief_failed`). **New scene, expression and caption** is `POST /lx-software/linkedin/posts/{id}/image/brief` (202): it queues `internal: linkedin_image_brief`, which rewrites all three from the post, books the cost, and does not draw; a ready picture stays until **Redraw picture**. The model call never runs inside the HTTP request, because API Gateway cuts an integration at 30 s and Safari reports that cut as “Load failed”. `image.brief.status` is `pending` / `done` / `failed`; the SPA polls while pending, a pending rewrite older than `BRIEF_PENDING_SECONDS` (120) is shown as failed, and a second click or a redraw during a pending rewrite is a 409. A repeated room is allowed across drafts; only repeated scene wording is sent back for a rewrite. The character sheet is a caricature with a neutral face; redraw it after changing the style or the description, because later pictures copy the sheet you pick. The photo is uploaded once under **Character**, used to draw four headshots, and can be deleted after one is chosen. Draft and character uploads are PNG or JPEG. Stored bytes stay under 1.5 MB (`IMAGE_BYTE_MAX`): the POST is base64 JSON through API Gateway to Lambda, whose sync payload is 6 MB, and generated comics already compress to that budget. The console resizes a larger photo before upload, on a white matte when the file is a transparent PNG, and refuses a source file over 25 MB. Safari on iPad returns no JPEG from a single canvas draw of a full-size photo, so the console scales that photo down in half-size steps and, if needed, reads the canvas another way. Later pictures send that sheet from the private assets bucket (`linkedin/character/`), not the photo. The photo and the sheet are not stored in the repo, DynamoDB, or fixtures. With pictures turned off, the draft prompt does not ask for a scene or caption. A picture that has never been ready is posted as text when the slot arrives, and the row records `imageNote`. A redraw keeps the previous ready picture, and its alt text, until the new panel is saved, so a pending or failed redraw still publishes that picture. Picture spend shares `maxUsdPerMonth`: each image call reserves $0.05 before the request, and the actual cost is booked on the OpenRouter ledger as `linkedin` / `image` only after the panel is saved. `LINKEDIN_IMAGE_TIMEOUT_SECONDS` defaults to 90. Character headshots stop inside 240s so they finish before the 300s Lambda timeout, and a character job still running after six minutes is marked failed on the next read. Candidate ids are only `c1`–`c4`. **Redraw picture** is `POST /lx-software/linkedin/posts/{id}/image/regenerate`.

| Parameter | Default | Production |
|-----------|---------|------------|
| `LxSoftwareLinkedinEnabled` | `false` | `true` |
| `LxSoftwareLinkedinPublishEnabled` | `false` | `true` |

The posting app credentials live in Secrets Manager `lxsoftware-admin-linkedin-app`
(`clientId`, `clientSecret`). The same secret holds the analytics app as
`analyticsClientId` and `analyticsClientSecret`. The stack creates that secret
with `clientId` set to `replace-me`. Replace the posting values in the console,
and add the analytics pair beside them. The redirect URL to register on both
LinkedIn apps is `https://admin.lx-software.com/lx-software/linkedin/callback`.
That URL is the deployed admin origin (`ADMIN_WEB_ORIGIN`), so a local dev
server cannot finish the LinkedIn redirect unless its origin is the one
registered on the app.
The posting app enables Sign In with LinkedIn using OpenID Connect and Share
on LinkedIn, and requests `openid profile w_member_social`. Company pages are
optional: Settings → **Include company pages** also requests
`w_organization_social r_organization_social rw_organization_admin`, which
need Community Management approval. An unapproved scope fails the whole
consent screen, so leave company pages off until that product is approved on
the posting app. `rw_organization_admin` lists the pages you administer.
**Refresh pages** reloads that list without reconnecting. Page impressions use
the same approval and the posting token.
Profile impressions use a second app, because Community Management has to be
the only product on its app. Settings → **Connect analytics** calls
`POST /lx-software/linkedin/analytics/connect` and sends the browser to that
app. **Disconnect analytics** calls
`POST /lx-software/linkedin/analytics/disconnect`. Connect requests
`r_member_postAnalytics r_basicprofile` from that app. Profile posts then read
lifetime impressions, reactions, and comments from `memberCreatorPostAnalytics`
(`IMPRESSION`, `REACTION`, and `COMMENT`, each with `TOTAL`), including posts
already published. Each metric is its own call. The pass stops after 80 of
those calls in a UTC day, under the development-tier member cap. The member
profile read at connect and a token refresh count toward that 80. A failed
read keeps a count already stored; a metric that has never been read stays
empty for six hours. A post from the last 7 days is read again every six
hours. A post from day 8 through day 30 is read again once a day. An older
stored count stays. Due profile posts are read newest first. While the
analytics app is connected, profile reactions are not taken from the posting
app. A denied member-analytics query is logged and not retried. A rate limit
is logged, that post waits six hours, and later profile reads wait until the
next pass. A denied social-actions read, used for page posts and for profile
posts only when analytics is disconnected, is stored and not retried. Page
impressions are read only for posts that went out as a page. Hitting the
daily cap skips further analytics reads and still refreshes page posts.
Disconnecting analytics leaves a stored analytics reaction or comment in
place. Disconnecting posting leaves the analytics connection, and the reverse.

With the first switch on, Sunday 18:00 HKT
(`lxsoftware-admin-linkedin-plan`) drafts the configured batch, and a
15-minute schedule (`lxsoftware-admin-linkedin-publish`) runs. The rate
starts from deploy time, so an 08:30 HKT slot is posted on the first tick
after 08:30, within about 15 minutes. Both schedules are created only when
`LxSoftwareLinkedinEnabled` is `true`. Production sets that, so a deploy
creates the Sunday plan and the 15-minute worker. Connect from **LinkedIn → Settings**. The default
destination is your profile. Choose the company page there when you want
posts to go out as the page. Settings shows when the access expires; a
standard app has no refresh token, so connect again before that time.
When `LxSoftwareLinkedinPublishEnabled` is also `true` and a member is
connected, one due approved draft is posted per tick through the Posts API,
and only when the slot is less than three hours old. Older approved slots
stay for the share box. The first comment is added. One ready PNG, JPEG, or GIF
is uploaded with the post as `content.media` (the caption, without quotes, is
the alt text). Two to twenty pictures use LinkedIn's multi-image content, with
the drawn picture first and each caption as that picture's alt text. LinkedIn
accepts JPEG, PNG, and GIF in that multi-image post. When the drawn picture
is still drawing, or it failed and nothing from an earlier draw is held, the
other pictures are posted and the draft says it went out without that picture.
Removing the first picture does not put the next upload in front of the
pictures that remain. A picture LinkedIn already accepted is not uploaded
again if posting is retried. A ready
MP4 is uploaded as a video, and it cannot sit on the same post as a picture.
The video part upload
sends no Authorization header: LinkedIn's upload URL is pre-signed, and the
image upload is the call that still sends the token. LinkedIn processes that
video before the post can go out. While the status is still processing, or
still `WAITING_UPLOAD`, that draft does not use a publish attempt, does not
send the failure email, and does not take the tick: the next due draft can
go out instead. The video id stays with the draft, including the copy kept
while a picture is being redrawn, and it belongs to the profile or page that
uploaded it. Switching the connection to the other destination uploads the
file again. If the video is still not ready when the slot is more than three
hours old, automatic posting stops and the owner gets the "more than three
hours old" email, not a processing failure. A picture that has never been ready does not hold
the slot: the post goes out as text. A redraw that is still pending or that
failed publishes the previous ready picture or video instead. A comment failure leaves the post
published. An image upload or API failure counts as a failed attempt (three tries,
then a second email that posting has stopped). A missing connection or an
expired token does not use up those tries. The browser stores an H.264 MP4 already between 75 KB and 3 MB when the major brand is one the admin Lambda accepts and the file header gives a duration from 3 seconds to 30 minutes. It does not play that clip to measure it. Any other brand, including QuickTime, and any HEVC clip, is re-encoded. An unknown duration (no `mvhd`, or an all-ones duration) is read from a blob player, which `media-src` allows; the file is not stored without one. Re-encode waits for the picture size, so a portrait clip stays portrait. If this browser cannot decode HEVC, the draft asks for an H.264 MP4. The player still starts in the file-picker gesture, which is what an iPad requires before a clip can be re-encoded, and it is stopped as soon as the file will be stored unchanged. An iPad movie is prepared as an H.264 MP4 under 3 MB, with the audio track counted inside that budget, and shows progress. Cancel stops the prepare. A hidden tab pauses the prepare instead of cutting the clip short. Deploy the admin site and the admin Lambda together: the site contains the prepare change, and `iso4`, `iso5`, and `iso6` are accepted only after the Lambda deploy. The draft shows each picture or the video under the Pictures or videos label, and again in the post preview. A picture uses a data address, which `img-src` allows. A video uses a blob address, which `media-src` allows. The same 15-minute worker refreshes
page reactions and comments from the last 30 days, at most
every six hours, including while automatic posting is off. Profile impressions,
reactions, and comments are read when the analytics app is connected. That pass
also fills older profile posts and posts marked posted from a LinkedIn URL that
contains a share or ugcPost URN. **Mark posted** records the current
destination, so a company page selected in Settings is read as a page.
Posted → **Update LinkedIn URL** saves a replacement address on a row that
is already published. Saving a different share or ugcPost id clears the
stored counts so the next pass reads the live post.
The pass runs after the due-post mail. Each tick updates at most five page
reaction counts and eight profile posts, and stops after about 75 seconds.
Connecting analytics queues one pass immediately. An expired access token is
skipped quietly until the owner connects again. A failed read waits
six hours when the post has no count yet. A denied member-analytics query is
logged and not retried. Due profile posts are read newest first. A post from
the last 7 days is read again every six hours, a post from day 8 through day
30 once a day, and an older stored count stays. Hitting the daily cap still
refreshes page posts. Disconnecting analytics does not replace a stored
analytics reaction or comment. The posted table shows each read count on its
own, and a profile zero that was never read stays blank.
While the publish switch is off, or LinkedIn is not connected, the share
box and **Mark posted** stay the way to publish.
Add any employer name under Settings → extra phrases; do not put it in source.

### Resume

LX Software → **Resume** (`/lx-software?tab=resume`) stores Word, PDF, and Markdown resumes and designates one `.docx` as the template. Sections are Resumes, New resume, Job tracker, and Settings. Rows use the `RESUME#` prefix and stay out of `/records`. Bytes live under `resume/resumes/{id}/`.

`LxSoftwareResumeEnabled` defaults to `false`. Reads still return 200, so the tab can show that writes are off. Writes and the `resume_extract` and `resume_tailor` workers return 403 `resume_disabled` while the flag is off. Production sets the flag `true`. There is no schedule.

Upload accepts `.docx`, PDF, Markdown, and plain text up to 4 MB. Legacy `.doc`, macros, and tracked changes are rejected. Tracked changes need “Accept all changes in Word, then upload again.” Only a ready `.docx` can be the template. PDF and Markdown stay viewable and cannot be the template.

New resume rewrites only the allowed paragraphs of the current template, or of a newly uploaded `.docx` that becomes the template, for a saved or pasted job post. The model call runs in the worker, after the HTTP request has returned. One corrective pass runs. A failed check saves nothing and returns findings. Locked facts (contact, education, certifications, dates, employers, and titles) are not sent to the model and stay byte-identical in the Word XML. Spend reserves US$ 0.05 and books the actual cost as OpenRouter service `resume`, on the `lxsoftware:resume` inference key. The monthly cap defaults to 5 USD.

Download `.docx` is the Word file. View and Download PDF are a rendered copy (`fpdf2`), not a pixel copy of Word. Chinese text needs `fonts/NotoSansTC-Regular.ttf`. Without that font the API says “PDF export is Latin-only for now.”

| Parameter | Default | Production |
|-----------|---------|------------|
| `LxSoftwareResumeEnabled` | `false` | `true` |

### AWS bill (shared account)

One AWS invoice for account `<ACCOUNT_ID>`. Cost allocation tags
**Organization** and **Project** are active. Catalog:
[`contracts/aws-billing.json`](../../contracts/aws-billing.json); first
matching row wins:

| Company | `Organization` | `Project` |
|---------|----------------|-----------|
| Siu Tin Dei | `LX Software` | `Siu Tin Dei` |
| Finding Alpha | `LX Software` | `Finding Alpha` |
| Evolve Sprouts | `Evolve Sprouts` | any |
| LX Software | `LX Software` | anything else |

Untagged resources land in **Unallocated**. AWS's invoice PDF is one
account total; the internal split is **LX Software → Dashboard → AWS**
(`GET /v1/admin/aws/usage`, last complete UTC month by default) and **Download
allocation PDF** (`GET /v1/admin/aws/usage/pdf`). The card lists LX Software,
Evolve Sprouts, Siu Tin Dei, Finding Alpha, then Unallocated. Keep tagging new
stacks with `cdk.Tags` and never rotate the tag keys (Cost Explorer only groups
by activated tags; a key change orphans history).

### Schedules and invoke permissions

Schedules are EventBridge Scheduler with an IAM-role target and are listed
in the architecture doc §12. API Gateway holds one API-wide invoke
permission (`AdminApiInvoke`); when adding triggers for `AdminApiFn` use
Scheduler or an event source mapping, never per-route permissions or
`events.Rule` targets (20 KB resource-policy limit).

`AdminApiFn` has `RecursiveLoop = Allow` because it Event-invokes itself
(staff steps, meeting phases, workers, crawl pages). Alarm
`lxsoftware-admin-siutindei-admin-api-invocations` trips above 250
invocations in 5 minutes (observed stand-up peak ~145). A Health event
`AWS_LAMBDA_RUNAWAY_TERMINATION_NOTIFICATION` after deploy therefore means
a **different** function is looping.

Stand-ups at 06:00 / 18:00 HKT stay off until enabled in **Executive
Board → Settings**; a run is refused when the daily budget is exhausted or
another meeting is running.

### Emergency stop

In order of reach:

1. **Tools enabled** off in Settings, or `settings.staff.enabled` off (UI /
   `PUT settings`).
2. `lxsoftware:SiutindeiBoardStaffEnabled=false` and redeploy (with either
   staff flag off, `POST …/tasks` returns 409 `Staff is disabled`).
3. `lxsoftware:SiutindeiBoardToolsEnabled=false` and redeploy.
4. `lxsoftware:SiutindeiBoardMailSendingEnabled=false` and redeploy.

All leave the permission matrix intact.

### Staff seat rollout

Default-on seats: `support`, `provider-success`, `community-manager`,
`business-analyst`, `data-analyst`. `maxRunningTasks` default 3. Flip
others on from **Staff** (or `PUT /v1/admin/siutindei/board/staff/{id}`):

1. Set `settings.review.digestTo` (Settings card), deploy with
   `SiutindeiBoardStaffEnabled=true` and flip `settings.staff.enabled`.
   Default-on seats handle triage and the daily review.
2. **Market:** activate `market-analyst`; add about five watchlist entries.
   A `listingsIndex` watch (competitor listing index pages) may set a
   district; leave it blank when the URLs already carry an area slug
   (`/area/tung_chung`). Nav chrome is stripped from extracted names.
   The first Monday brief creates CPO `later` actions.
3. **Pipeline:** owner tasks first — DNS for `partners.siutindei.com`
   (SES DKIM CNAMEs, MAIL FROM MX + TXT, DMARC; `scripts/sync-ses-sending-dns.py --retry`
   after a DKIM `FAILED` Health event), Places key into the
   secret, SES production access, mailboxes `partnerships@`, `market@`,
   `news@`, `dmarc@` on Cloudflare (fan-out copies them automatically).
   Then activate `prospector`, approve the default sequences; first sends
   are 24 h holds and the daily cap rises only via the 7-day warm-up
   (max 100).
4. **Content:** activate `content-marketer` and `growth-specialist`; drop
   logo and colours into `backend/lambda/admin/brand/`; Meta App Review
   for `pages_manage_posts` / `instagram_content_publish` is an owner task.
   Every Facebook and Instagram post or story waits in **Approvals** with
   its picture and caption, at any level, and goes out at its slot only
   after the owner approves it (architecture doc §8.1, founder gate).
   Raise **Concurrent tasks** to 6 after the first stable week.
5. **Newsletter / duties:** set `PublicSiteOrigins`; confirm the
   `lxsoftware` stack output `AdminApiBaseUrl` is the live admin HTTP API; activate
   `accountant` and `security-analyst`; then enable
   `settings.staff.dutiesEnabled` (Settings → Run scheduled seat duties).
6. **Engineering:** once the siutindei workflows exist (architecture doc,
   Appendix A) and the GitHub token has Actions / Pull requests / Contents
   write, activate `architect`, `engineer-1`, `engineer-2`, `product-dev`.
   `code_merge_staging` stays an Approval until taken off
   `always_propose`.
7. After two weeks, act on ramp promotions from the daily review.

**Staff → Run staff tick now** queues the same work as the 5-minute
schedule and returns `200 {queued}`; the SPA retries a dropped fetch once.

### Smoke test after deploy

Open the tab, save a company vision / mission, edit one member's mandate,
chat with the CEO (reply within ~30 s), **Run stand-up** and confirm
minutes and actions. Tools: ask the CTO "what is open on GitHub about
bookings?" (reply lists `Searched GitHub issues`); ask the CPO to open an
issue (lands in **Approvals**); ask the CFO "what did AWS cost last month?"
and the CISO "any HIGH findings?" (cached reads after the hourly refresh).
Mail: open **Mail**, toggle **Board's view** (addresses become
`contact#N`), ask the CMO "what's unread?". Receivables: with
`SiutindeiClusterArn` set, open **Receivables** and ask the CFO to draft
the first listing plan.

### Board receivables (Aurora Data API)

1. Set `lxsoftware:SiutindeiClusterArn` to the `lxsoftware-siutindei-db-cluster`
   ARN and redeploy. The stack enables the HTTP Data API and applies
   `scripts/siutindei/receivables.sql`; the secret defaults to
   `lxsoftware-siutindei-database-credentials`.
2. Scheduler `lxsoftware-admin-siutindei-data-api-ensure` (15 min)
   re-enables the endpoint and reapplies the script if a siutindei deploy
   drifts it; the product CDK should still set `enableDataApi: true`. A SQL
   error on the deploy custom resource ACKs SUCCESS so `AdminApiFn` keeps
   its env; the scheduler retries. The custom resource has a 15-minute
   `ServiceTimeout`.
3. `finance_send_invoice` / `finance_send_reminder` mail from
   `billing@siutindei.com` and stay in **Approvals** unless the payer is on
   the allow-list. Bank ingest waits on the HK account; use
   `finance_record_manual_payment` until then.
4. `python3 scripts/siutindei/smoke_data_api.py --cluster-arn … --secret-arn …`
   exercises every view and a rolled-back insert with the same typed
   parameters `AdminApiFn` uses (`--dry-run` prints the statements).

### Finding Alpha statement book

The Finding Alpha page is the statement book `findingAlpha` at
`/findingalpha`. Dashboard, Expenses, and Gains are editable and stored at
`FINANCE#book#findingAlpha`. `GET` and `PUT` are `/v1/admin/findingalpha`.
Statement import is `/v1/admin/findingalpha/parse-statement`.
An expense on LX Software, Siu Tin Dei, or Finding Alpha can move to either of the other two from **Move to…** on the Expenses row. That calls `POST /v1/admin/finance/move-expense` with `from`, `to`, and `lineId`. The line keeps its id, amounts, currency, and attachments. Gains stay where they were recorded. Evolve Sprouts is refused. The Executive Board still totals only the Siu Tin Dei book, so a line that moves onto or off Siu Tin Dei changes that total. The move route goes out with the admin stack deploy.

### Evolve Sprouts finance (Aurora Data API)

The Evolve Sprouts page is the statement book `evolveSprouts`. It is
read-only: expenses and gains are mirrored, and `PUT` or statement import
on that book returns 403. LX Software, Siu Tin Dei, and Finding Alpha stay editable.

1. On the Evolve Sprouts database, set `enableDataApi: true` on that
   product stack and create a **read-only** database user with a
   password login and `SELECT` on `customer_payments`, `expenses`,
   `organizations` (vendor names), and `customer_invoices`. Do not reuse
   `evolvesprouts_app`: it has `rds_iam`, which blocks the password login
   the Data API uses. This stack never writes that database and does not
   apply SQL there. The secret's
   KMS key policy must allow `AdminApiFn` to decrypt via Secrets Manager
   (the default account-root key policy is enough).
2. Set `lxsoftware:EvolvesproutsClusterArn` and either
   `EvolvesproutsDbSecretArn` or `EvolvesproutsDbSecretName` to the
   **read-only** user. Both secret fields default to blank — do not use
   the cluster master name `evolvesprouts-database-credentials`.
   `HasEvolvesproutsDataApi` is the cluster ARN **and** a secret. Redeploy.
   `AdminApiFn` receives `EVOLVESPROUTS_CLUSTER_ARN` and
   `EVOLVESPROUTS_DB_SECRET_ARN` (a secret name or ARN). The database name
   defaults to `evolvesprouts`.
   IAM is `rds-data:ExecuteStatement` on the cluster,
   `secretsmanager:GetSecretValue` on the resolved secret, and
   `kms:Decrypt` via Secrets Manager (`AdminEvolvesproutsDataApiPolicy`).
   Decrypt stays on `*` because `DescribeSecret` returns an alias for the
   AWS-managed key. A customer-managed key still needs this role in its
   key policy.
3. Scheduler `lxsoftware-admin-evolvesprouts-data-api-ensure` (15 min)
   re-enables the HTTP endpoint only (`applySql` false). It exists only
   when the cluster and secret are set. The product stack should still
   set `enableDataApi: true`.
4. Scheduler `lxsoftware-admin-evolvesprouts-finance-mirror` runs at 00:45
   HKT when the Data API is configured. **Sync now** queues the same
   mirror (`POST /v1/admin/evolvesprouts/sync` returns `{queued}`, internal event
   `evolvesprouts_finance_mirror`; the page polls
   `GET /v1/admin/evolvesprouts/summary`). The page load reads the last snapshot
   and does not query Aurora.
5. Mirrored lines replace the previous mirror and leave any other lines
   alone. Issued `customer_invoices` become income `es-inv-*` (Gains).
   Succeeded refunds become expenditure `es-ref-*`, and expenses
   with status `submitted` or `paid` become expenditure `es-exp-*`. Draft,
   voided, and amended expenses are omitted. Issued invoices with
   `balance_due > 0` also stay on the summary (outstanding by currency,
   open-invoice count). Each row keeps its own currency. Invoice and
   expense net is `subtotal`, VAT is `tax` / `tax_total`, and gross is
   `total`. Dates follow the Evolve Sprouts Finance **Tax** panel, which
   classifies revenue and expenses by document date: `invoice_date`, and
   for an issued invoice with no `invoice_date` (issued before
   evolvesprouts migration `0057` added the column, 2 May 2026) the HKT day
   of `issued_at`. A backdated invoice therefore sits in its own fiscal
   year even when the record was created later; the statement table orders
   by that date, not by `created_at` (the Client Invoices list order).
   Lines do not carry `sortUtc`; a stored line that still has it is
   rewritten once.
   Refunds use `succeeded_at`. Calendar days are Asia/Hong_Kong,
   stored as that day at 00:00 UTC. Codes outside GBP, HKD, USD, EUR, CNY,
   SGD, AED are skipped and counted separately from rows missing an
   amount, currency, or date. An issued invoice whose total is 0 is a gain;
   a missing or negative invoice total is still incomplete, and an expense
   total of 0 stays incomplete. That incomplete count opens a list of the
   rows (kind, label, id, and each missing field) saved with the snapshot.
   A snapshot that has the count and no list asks for Sync now. An unpaid
   issued invoice with no currency is counted twice, and its bullet says
   so. The list keeps the first 200 rows. Expense descriptions are the vendor name and
   invoice number. Gain descriptions are the invoice number and bill-to
   name. Refund descriptions use the row id only. Previous `es-pay-*`
   payment income is removed on the next sync. A book that exceeds the
   DynamoDB item limit (or 5,000 lines) fails the sync with a clear error
   instead of a 500.

### Catalog import

Tool `catalog` (`catalog_preview`, `catalog_dry_run`, `catalog_import`;
design in the architecture doc §6.4) turns an accepted catalog
micro-batch sheet into siutindei importer JSON and calls the product admin
API as a dedicated Cognito **importer** user. This stack never writes
Aurora and no LLM runs in that path. `catalog_import` is always an
Approval (`always_propose`, class `catalog_import`); owner
`POST /v1/admin/siutindei/board/catalog/preview`, `POST …/catalog/import`,
`POST …/catalog/skip`, `POST …/catalog/requeue` and
`POST …/catalog/reimport` are JWT-only
(`owner_only` on the public API). Bulk sources live on **Progress**
(`GET …/catalog/sources`, `POST …/catalog/bulk/{source}/preview|import`
and `POST …/catalog/discovery/run` return `200 {queued}` and run in the
background like **Run staff tick now**; Progress shows the job phase and
disables Preview/Import for that source while it is `queued` or
`running`. `GET …/catalog/candidates` filters by `source` / `district` /
`q` and pages with `cursor`; owner `POST …/catalog/candidates/bulk`
approves, rejects, or closes the matching `new` rows (Progress **Close
leftover competitors** uses `decision=close`, `source=competitor`,
`missingPlaceId=true`, and `before` = 7 days ago — the same filter as
the discovery tick).
Go-live runs neighbourhood by neighbourhood (Stanley first, then the
rest of Southern, then Hong Kong Island, then all). The focus is
`settings.catalog.focusAreas` (area ids from `board_catalog_focus.AREAS`;
default `["stanley"]`; `[]` turns it off) plus optional `focusDistricts`
(absent = the go-live district order for rotation only; `[]` = contract order).
Daily discovery sweeps each focus area with the kids-class text queries
(cached 30 days), focus-area Places / competitor / manual rows
auto-approve with a website plus an address, approved focus rows import
first and ahead of the launch gate, and the first micro-batch sheet is a
neighbourhood sheet. Hand-sourced organisations go in with
`POST …/catalog/candidates` (`nameEn` + `district` / `area` / address,
optional `officialUrl`, `category`, `sourceUrl`, `note`,
`status: approved` / `status: new`); the board API key may call it. Progress shows the
focus counts above the bulk sources table; move the focus from
**Settings** (`catalog.focusAreas`) when the neighbourhood is live.
Discovery refreshes LCSD / EDB / SWD on Monday **or** when a cache is
missing/empty, ingests a source in-process
when it has ≤ 500 rows, and queues 500-row `ingest` jobs when it is
larger (EDB today; any later feed over that size uses the same path).
Owner Preview / Import of a large source run those chunks first.
Bulk Import waits 20 s per siutindei hop (a 50-org batch has taken 8.5 s).
A read timeout on one batch leaves that batch `approved` and continues
the rest; click Import again for leftovers. Sync sheet **Import now**
still uses the 8 s cap so API Gateway cannot 504.
Open-data rows gzip to `board/{BOARD_KEY}/opendata/{name}.json.gz`;
Dynamo only stores a pointer so a large file cannot exceed the 400 KB
item limit. An empty official fetch (no `fetchedAt`, or zero rows) writes review gap `opendata-{source}`.
A failed enqueue of the next ingest chunk writes `phase: error` so Preview/Import unlock.
A failed job writes `phase: error` instead of staying
`running`. Per-row candidate approve/reject stay
synchronous). A second
import of the same task returns 409 unless the body has `{"force": true}`.
`settings.catalog.microBatchEnabled` (default on) pauses the 3-per-district
duty while bulk import fills toward 1000 live listings.

Accepted catalog sheets leave **Review** as `awaiting_import` (SPA
**In progress**, **To import** tag) after a siutindei dry-run. Name collisions
(`updated` rows) and rejected rows park at `needs_owner`. The staff
tick backfills older delivered-but-unimported sheets and re-validates
`pending` sheets at most once an hour (using `lastValidatedAt`, including
local-only sheets). It also re-validates a parked `invalid` / `rejected`
sheet whose last dry-run reached siutindei or recorded a `remoteError`
(same 1 h spacing, three attempts). A transient siutindei error keeps
the sheet parked and does not spend an attempt. After three still-parked
retries the sheet stays on **Attention** with an open question; the
daily review Catalog line reports `revalidateExhausted`. Owner Preview
(including local-only `{"remote": false}`) / Requeue reset the counter.
The task drawer shows `Automatic re-validation: N/3`. When
`settings.catalog.autoImport` is on plus
the kill switch, a blank or Hold listing right schedules a `catalog_import`
hold (default 2 h; a stored `holds.catalog_import` of 0 is treated as 2 unless
`holdOverrides.catalog_import` is set). Ask opens one approval per sheet.
An eligible Do imports. Auto bulk-import of a source with ≥ 50 approved
rows uses that same listing right (`catalog_bulk_import`): Hold waits the
window, Ask keeps one approval and raises its limit as the count grows,
and an eligible Do queues at once. A member calling bulk import follows
the same right. A promoted `holdOverrides.catalog_import` of 0 still queues
at once. The sweep does not import immediately while the right is blank or Hold.
**Import now** / **Skip** / **Queue again** drop the
scheduled hold so it cannot fail later as "already imported". The
catalog duty pauses when `catalog.maxAwaitingImport` (3) sheets are
waiting (`awaiting_import` plus parked import `needs_owner` rows), and
when more than `maxLowCompletenessDistricts` (3) imported districts sit
below 50% completeness (then `catalog-enrich` refills hours, price and
address on existing orgs). The gate uses the cached `v_board_catalog_health`
rows only and ignores districts with no score, so a cold cache does not
pause new districts. After deploy, live districts around 28% completeness
will pause `catalog-micro-batch` until enrich + import raise them. The
`content-marketer` seat has `research: read` and `web: read`; official
pages come from `research_fetch_page` (already offered) so a catalog
sheet must not `task_request_help` for `web` (`web_*` is GA4 only). Enrich
sheets that would update existing organisations stay on the import path
(`validated` / `awaiting_import`); they are not parked as collisions.
Accept of a catalog sheet skips the unverified-evidence hold (enrich
briefs mention Fill/send). ALS geocode failures of any kind fail open.
Owner **Re-import failed rows** (`POST …/catalog/reimport`) force-sends
an already-imported or partial sheet so omitted or failed activity rows
can create after the transform always emits an activity. Owner **Import
anyway** (`force:true`) on a delivered sheet is the same live path.
**Skip import** marks the sheet delivered without sending organisations
so the district stays claimed. A partial live import returns 200
`{ok:false,partial:true}` and retries send only the failed
organisations.

1. The siutindei importer group, #502 fields and `dry_run` are already
   on `main`. Create the service user in `importer` and put
   `{username, password}` in
   `lxsoftware-admin-siutindei-board-importer-credentials`.
2. Set `SiutindeiAdminApiBaseUrl` to `https://api.siutindei.com`,
   plus `SiutindeiUserPoolId`, `SiutindeiBoardImporterClientId` and
   `SiutindeiBoardCatalogManagerId` (the `SiutindeiBoardImporterAuthPolicy`
   IAM statement is gated on a non-blank pool id). Production params
   already carry these.
3. **Tasks → In progress** → open a **To import** sheet → **Preview import**. That
   button calls siutindei with `dry_run` (the SPA sends `{remote:true}`;
   the API also defaults to remote). The footer shows **Previewing…**
   until the dry-run returns; the catalog panel then shows
   `remote dry-run` (or a `remoteError` if Cognito / the product API
   failed). A collision parks the sheet on **Attention** and hides
   **Import now** until **Import anyway**. Production has
   `SiutindeiBoardCatalogImportEnabled=true`, so **Import now** is live
   after Deploy Backend. Leave **Auto-import validated catalog sheets**
   off until a few manual imports look right.

### Board Meta (Page, Instagram, WhatsApp)

1. Create a Business-type app under the Siu Tin Dei Business Manager and
   a System User token (`pages_*`, `instagram_*`, `whatsapp_business_*`,
   `ads_read` / `ads_management`); replace the two Meta secrets. Assign the
   System User to the Page (Business settings > Users > System users >
   Assign assets, full control). Page edges on the new Pages experience
   refuse user tokens, so the board exchanges the System User token for a
   Page token through `GET /{page-id}?fields=access_token` once per warm
   Lambda; without the assignment that exchange returns no token and
   `meta` Page reads fail with code 190 / subcode 2069032.
2. Turn on **WhatsApp coexistence** so the owner's phone keeps working. If
   unavailable, the number moves fully to the Cloud API and the owner
   replies from **Approvals**.
3. Put a 40-character letters-and-digits string in the GitHub secret
   `SIUTINDEI_BOARD_META_VERIFY_TOKEN` on the `production` environment,
   run **Deploy Backend**, then confirm the handshake: open
   `https://api.lx-software.com/v1/webhooks/meta/siutindei?hub.mode=subscribe&hub.verify_token=<token>&hub.challenge=123`
   in a private window. The page must show `123`. `forbidden` means the
   token is not on the Lambda yet. Then subscribe the app to
   `GET/POST https://api.lx-software.com/v1/webhooks/meta/siutindei` and
   `GET/POST https://api.lx-software.com/v1/webhooks/meta` with that same token.
4. Set the `SiutindeiBoardMeta*` ids. Production already sets Page and
   Instagram in `params/production.json`. Until then `meta` tools return
   "not configured". `MetaIgUserId` must be the Graph
   `instagram_business_account.id` of the Page (17 digits, usually
   `17841…`), not the id shown in the Instagram app or Business Suite. When
   Meta answers "nonexisting field (insights)" for the configured id,
   `meta_ig_insights` retries with the Page-linked id and reports
   `resolvedFrom: "page"` plus the id to put in the parameter.
   `MetaAdAccountId` is the number after `act=` in the Ads Manager URL.
5. WhatsApp `act` is only inside the 24-hour window and only to
   allow-listed E.164 numbers. Set **Meta ads spend caps** on the Tools
   card (defaults USD 10 / 50; clamped to 500 / 2 000).
6. **Messages** lists Page, Instagram and WhatsApp threads for the owner.
   Subscribe the Page, Instagram and WhatsApp Business Account webhooks
   (messages, echoes, history, `smb_app_state_sync`) to the URL in step 3.
   Subscribing does not attach the Page and does not connect the phone.
   On **Messages**, **Subscribe Page** attaches the Page to the app.
   Connect the phone only after this build is deployed: history can be
   imported once, within 24 hours of connecting. On **Messages**, type the
   Meta app id and the Embedded Signup configuration id, choose **Connect
   WhatsApp**, pick "Connect your existing WhatsApp Business app" in Meta's
   window and scan the code with the phone. The app needs Facebook Login
   for Business with the admin console's domain allowed for the JavaScript
   SDK. The board reads the number back from Meta before it shows
   "Connected", and warns when Meta says the number is not on the Business
   app. Then choose **Import history**, confirm, and accept history
   sharing on the phone. A failed step can be retried; a finished import
   is refused. The console does not keep the history error on the page.
   If Meta answers that the API is only for a WhatsApp Business app number
   onboarded onto the Business Platform, offboard the number and connect it
   again. Retrying the same connection does not clear that refusal. Do not
   use Meta's "add phone number" flow:
   that moves the number off the WhatsApp Business app. Message photos and
   files are deleted after 90 days.

### Board stores (App Store Connect + Google Play)

1. Fill `…-board-app-store-connect-key` (`keyId`, `issuerId`, `privateKey`;
   optional `appId` / `vendorNumber`) and `…-board-google-play-sa`.
2. Set the store parameters if not inside the secrets. Until one store is
   configured the `stores` tools return an error and the hourly refresh
   skips them.
3. `stores_reply_review`: CMO may **act**; `stores_draft_release_notes`
   always stays in **Approvals**.

### Board web (GA4 + GTM + Search Console)

1. Create a GCP service account with `analytics.readonly`,
   `tagmanager.readonly` and `webmasters.readonly`; grant Viewer on every
   GA4 property and GTM container; add the same account as a user on the
   Search Console property; replace `…-board-google-analytics-sa`.
2. Set `SiutindeiBoardGa4PropertyIds` and `SiutindeiBoardGtmContainers`
   (or `propertyIds` / `gtmContainers` inside the secret).
3. Set `SiutindeiBoardSearchConsoleSite`. Production uses
   `sc-domain:siutindei.com`. An empty value, or a site Google has not answered for, leaves search
   clicks and sitemap URLs as "needs D5". The sitemap row counts web URLs
   submitted, not pages Google has indexed.

### Shared inbound SES rule set

SES allows one active receipt rule set per region. `lxsoftware` owns
`lxsoftware-inbound-mail` and activates it on deploy:

| Recipient | Raw store | Processor |
|---|---|---|
| `32-hillmarton@inbound.lx-software.com` | `lxsoftware-admin-inbound-mail-…` / `inbound-raw/hillmarton/` | `InboundStatementMailFn` (house `hillmarton`) |
| `the-morrison@inbound.lx-software.com` | same / `inbound-raw/morrison/` | `InboundStatementMailFn` (house `morrison`) |
| `billing@inbound.lx-software.com` | same / `inbound-raw/lx-software/` | `InboundStatementMailFn` (book `lxSoftware`, expenses only) |
| `siutindei-board@inbound.lx-software.com` | same / `inbound-raw/siutindei/` | `board_mail.ingest_raw_object` |
| `invoices@inbound.evolvesprouts.com` | `evolvesprouts-assets-…` / `inbound-email/raw/` | Evolve Sprouts `InboundInvoiceEmailProcessor` |

`lx-software.com` MX stays on iCloud; forward the iCloud mailbox
`billing@lx-software.com` to `billing@inbound.lx-software.com` (output
`lxsoftware-InboundMailbox-lxSoftware`). The same scanner serves every
statement inbox (`32-hillmarton@`, `the-morrison@`, and `billing@`). A PDF
attachment is the source when the message has one, including a file named
`.pdf` that arrived as an octet-stream. Otherwise the scanner reads an
itemised text, CSV, or HTML attachment, or a receipt image that is not
inline and not a decorative file such as a logo. The message body is read
only when it names an amount and the message has no statement attachment.
A date, a version number, or a discount such as "$10 off" is not an amount.
Each body is stored under its own name, built from the subject and a short
digest, so a later body is not reported as a repeated filename. Text and
image parses ask the provider not to retain the prompt. A message with
nothing to read is left in the raw bucket and is not parsed. Scanned files
are written under
`inbound/{owner}/{batch}/` with an `ASSET#` row so they show on **Assets**
even if parsing fails. Each message is stored under its own
`inbound/{owner}/{batch}/` prefix, so a re-sent PDF has a new S3 key and is
parsed; its lines are appended. The success mail names a filename that was
already imported and says whether the size and S3 etag match an earlier copy.
A retried job uses the same S3 key. When that key is already on a statement
line, the job succeeds, calls no parser, and adds no lines. Hand-entered
lines still reject a filename already linked to another line: that editor
attaches one file to one typed line, while parse must accept a re-sent mail.
The statement panel asks before uploading a repeated filename. A job that
already failed the old already-imported check stays failed. Download that
PDF from Assets and import it again. Inbound mail deletes the raw message
once the job is queued, so the Assets copy is the one to re-parse. Set
`lxsoftware:StatementParseNotifyEmail` (production:
`CDK_PARAM_STATEMENT_PARSE_NOTIFY_EMAIL` environment secret) to get a mail from
`statements@inbound.lx-software.com` when a parse job succeeds or fails. A
success mail lists each ingested line (date, type, amount, description), capped
when the statement is long. Setting that parameter means the mailbox receives
line-level financial detail from the statement, not only a job outcome.
`lxsoftware:MailPreviewTo` (repository secret `CDK_PARAM_MAIL_PREVIEW_TO`)
is the inbox for customer mail previews. The role `LxSoftwareMailPreviewRole`
can send only to that address. The address is copied into the role when
the backend deploys, so changing it takes a new deploy, and deleting the
secret leaves the deployed address in place. To stop sends, unset
`MAIL_PREVIEW_ROLE_NAME`. Set that variable to the `MailPreviewRoleName`
output after deploy. Setup is
[`setup.md`](./setup.md#5-github-environment-mail-preview).

The Evolve Sprouts stack still owns its bucket, topic, queue, role and
processor and must **not** call `SetActiveReceiptRuleSet` on its own set;
its bucket / role / KMS policies must allow the shared-set SourceArn
`…:receipt-rule-set/lxsoftware-inbound-mail:receipt-rule/evolvesprouts-inbound-invoice-email-rule`.

### Board mail (Cloudflare + SES)

**Read path (no DNS change on `siutindei.com`):**

1. Deploy `lxsoftware`; copy the `SiutindeiBoardMailInboundAddress` output.
2. In the `siutindei.com` Cloudflare zone, **Email Routing → Destination
   addresses**, add that address. The verification mail lands in the
   inbound S3 bucket; open it once and click the link.
3. **Workers & Pages → Create**, paste
   `scripts/cloudflare/siutindei-mail-fanout.js`; set `OWNER_DESTINATION`
   (owner's verified inbox) and `BOARD_DESTINATION` (step 1); optional
   `SKIP_SENDERS` (addresses or `@domain`, never copied).
4. **Routing rules → Catch-all**: **Send to a Worker**. Existing
   per-address rules win, so point them at the Worker too or delete them.

**Send path (after DKIM / SPF / DMARC):**

1. Set `lxsoftware:SiutindeiBoardMailSendingEnabled=true` and redeploy.
2. Add the three `SiutindeiBoardMailDkimCnameN` outputs as CNAMEs
   (Cloudflare proxy off), plus the custom MAIL FROM subdomain
   `mail.<SiutindeiBoardMailDomain>` (MX →
   `feedback-smtp.ap-southeast-1.amazonses.com`, TXT
   `v=spf1 include:amazonses.com ~all`). Or sync both in one shot:

   ```bash
   CLOUDFLARE_API_TOKEN=... python3 scripts/sync-ses-sending-dns.py \
     --domain siutindei.com --retry
   ```

   Without the MAIL FROM host, SES keeps `*.amazonses.com` as the envelope
   sender: DMARC SPF stays fail (unaligned) and only Easy DKIM saves the
   message. A single domain-DKIM miss then quarantines under `p=quarantine`.
3. Apex SPF: `v=spf1 include:_spf.mx.cloudflare.net include:amazonses.com ~all`.
4. `_dmarc` TXT: `v=DMARC1; p=quarantine; rua=mailto:dmarc@siutindei.com`
   (dedicated `dmarc@` mailbox, not `hello@`). Google / Yahoo aggregate
   reports to `dmarc@` (or a `Report domain:` subject on `hello@`) are
   archived at ingest and never count as unread. A later human reply on
   that thread returns it to the inbox; an Auto-Submitted bounce does not
   archive a live conversation. Aggregate reports are parsed at ingest
   (`board_dmarc.py`): the hourly refresh writes `dmarc:summary`, the
   daily review **DMARC** section shows reports received in the last 24 h,
   and a medium or high finding opens a security-analyst task when staff
   is on. `own_sender_failing` needs a quarantine / reject / both-fail in
   that same last-24h intake, so a one-off quarantine on an SES IP does not
   stay on the digest for the rest of the week. The same pass removes the
   `dmarc:{sender}` row and keeps one row per gap id. Today's review screen
   reads that live list, hides a row a fresh summary no longer reports, and
   keeps the compiled list when the gap read fails or the date is in the
   past. The stored 07:15 digest is unchanged; its on-screen preview follows
   the live list.
   Unknown sources still accumulate over 7 days, and one under 5 messages
   stays informational.
   A summary older than 26 hours opens one stale-summary task instead of
   paging on the old findings. Defaults treat only `amazonses.com`, the mail
   domain and the outreach domain as our senders, and only when that domain
   authenticated or the header_from is one of those domains. Add
   `google.com` or `icloud.com` under **Executive Board → Settings → DMARC**
   (`settings.dmarc.knownSenderDomains`) if you send as `@siutindei.com` from
   Gmail or iCloud, or the first run flags that source. `security_dmarc_summary`
   reads the hourly cache and does not recompute it. The raw XML is kept
   gzipped under `board/{boardKey}/dmarc/` in the assets bucket.
5. **Settings → Tools & permissions → Recipient allow-list**
   (`@siutindei.com`, vendors, WhatsApp numbers).
6. **Mail → Send test email**: the header shows SES `GetEmailIdentity` /
   `GetAccount` status (cached 10 min), including the custom MAIL FROM
   domain and `MailFromDomainStatus`. One message goes from `hello@` to
   your sign-in address. A refusal shows the full SES error inline. CloudWatch
   logs `lx_mail_failed` with the SES error code and no address. Do this before asking a persona
   to reply. `SUCCESS` means SPF can align with the header From; `FAILED`
   or a missing domain leaves the envelope on `*.amazonses.com`.

**Outreach sending domain (`partners.siutindei.com`):**

The stack always creates `SiutindeiOutreachSendingIdentity`; its Easy DKIM
tokens differ from the apex `siutindei.com` board-mail tokens. After a CDK
deploy, or after SES moves DKIM from `PENDING` to `FAILED` (Health event
`AWS_SES_DKIM_PENDING_TO_FAILED`), the three
`token._domainkey.partners.siutindei.com` CNAMEs must match the current
identity:

```bash
CLOUDFLARE_API_TOKEN=... python3 scripts/sync-ses-sending-dns.py \
  --domain partners.siutindei.com --retry
```

That upserts DNS-only CNAMEs plus the `mail.partners.siutindei.com` MX and
SPF records and asks SES to verify again (`FAILED` never self-heals).
Confirm `token.dkim.amazonses.com` resolves to a TXT record; `NXDOMAIN`
means the Cloudflare targets are stale. `GET /v1/admin/siutindei/board` and
**Pipeline → Outreach stats** show `outreachIdentity.dkimStatus` and the
current CNAME names.

Replies go out from the mailbox the thread was addressed to. Every outbound
message is indexed as `direction=out` so it appears in **Mail**. Bodies and
threads expire after 90 days (`BOARD_MAIL_MESSAGE_TTL_DAYS`).
