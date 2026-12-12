# CDK parameter files

Use `production.json` as a template for CDK parameters consumed from
`CDK_PARAM_FILE` in GitHub Actions.

- **Public website** — keys without a stack prefix are applied to
  `lxsoftware-public-www` (for example `PublicWebsiteDomainName`).
- **Admin stacks** — use a `stack:ParameterName` key for `lxsoftware` or
  `lxsoftware-admin-web` (for example `lxsoftware:CognitoCustomDomainName`).
  Those entries are **not** passed to the public stack deploy.

## Prerequisites: CDK Bootstrap

Before deploying for the first time, you must bootstrap the AWS environment. CDK
bootstrap creates the necessary resources (S3 bucket, IAM roles, SSM parameter)
that CDK uses to deploy stacks.

### Bootstrap via GitHub Actions (recommended)

1. Go to **Actions** > **CDK Bootstrap** workflow
2. Click **Run workflow**
3. Select the branch and click **Run workflow**

The workflow uses the `AWS_ACCOUNT_ID` organization secret and the `AWS_REGION` organization variable.

### Bootstrap locally

```bash
cd backend/infrastructure
npm ci
npx cdk bootstrap aws://ACCOUNT_ID/REGION
```

Replace `ACCOUNT_ID` and `REGION` with your target AWS account and region
(e.g., `aws://<ACCOUNT_ID>/ap-southeast-1`).

## Local deploy

```bash
cd backend/infrastructure
export CDK_PARAM_FILE=params/production.json
npx cdk deploy --require-approval never
```

## GitHub Actions

Set the organization variable `CDK_PARAM_FILE` to the path you want CI to use
(`params/production.json` by default).

Typical committed values include:

- `PublicWebsiteDomainName` (public site). `PublicWebsiteCertificateArn` is `<FROM_GITHUB_SECRET: CDK_PARAM_PUBLIC_WEBSITE_CERTIFICATE_ARN>`.
- **`lxsoftware:SiutindeiClusterArn`** — `<FROM_GITHUB_SECRET: CDK_PARAM_SIUTINDEI_CLUSTER_ARN>`.
- **`lxsoftware:EvolvesproutsClusterArn`** — `<FROM_GITHUB_SECRET: CDK_PARAM_EVOLVESPROUTS_CLUSTER_ARN>`.
- **`lxsoftware:PublicApiWritesEnabled`** — production is `true` so Cloud Agent
  keys with `allowWrite` can POST/PUT/DELETE board routes. The CDK parameter
  default stays `false` (fail-closed) for new stacks. Finance `/v1/partner/*`
  stays GET-only. Keys still need `set-write --allow-write`. Authenticated
  write denials return `403 {"reason": …}` (`writes_disabled`,
  `key_read_only`, `owner_only`, `scope`).
- Optional API hostname on `lxsoftware`: `lxsoftware:ApiCustomDomainName`
  (`api.lx-software.com`) and `lxsoftware:ApiCustomDomainCertificateArn`
  (`<FROM_GITHUB_SECRET: CDK_PARAM_API_CUSTOM_DOMAIN_CERTIFICATE_ARN>`, ACM in
  **ap-southeast-1**). An empty value or the disabled placeholder skips the
  custom domain. The DNS record is DNS-only and points at `ApiCustomDomainTarget`.
- Optional Cognito custom Hosted UI on `lxsoftware`: `lxsoftware:CognitoCustomDomainName`
  and `lxsoftware:CognitoCustomDomainCertificateArn` (`<FROM_GITHUB_SECRET: CDK_PARAM_COGNITO_CUSTOM_DOMAIN_CERTIFICATE_ARN>`, ACM in **us-east-1**).
  An empty value keeps the prefix domain. The template defaults are disabled
  placeholders (`disabled.example.com` and a certificate ARN in account
  `000000000000`) so CloudFormation Validate can resolve them; they select
  the prefix domain too. `production.json` sets the real hostname. The certificate is the secret placeholder.
- **`lxsoftware-admin-web:AdminWebCertificateArn`** — `<FROM_GITHUB_SECRET: CDK_PARAM_ADMIN_WEB_CERTIFICATE_ARN>`, an ACM certificate in **us-east-1** for the admin CloudFront alias.
- **`lxsoftware-admin-web:CspCognitoConnectOrigin`** — full HTTPS origin for Cognito OAuth
  in the admin CloudFront CSP `connect-src` (e.g. `https://auth.lx-software.com`), must
  match the effective Cognito Hosted UI URL
- **`lxsoftware:SiutindeiBoardMetaPageId`** / **`lxsoftware:SiutindeiBoardMetaIgUserId`** /
  **`lxsoftware:SiutindeiBoardMetaAdAccountId`** — Facebook Page id, Instagram
  professional-account id and Meta ad account id (digits, without `act_`) for
  Executive Board `meta` tools. Graph identifiers, not secrets. WhatsApp ids stay optional.

### OpenRouter (PDF statement parsing)

The admin **Finance > House > Import statement (PDF)** UI uploads PDFs to S3 and
asks OpenRouter to extract transactions. Configure these `lxsoftware:`-prefixed
parameters to enable it:

- **`lxsoftware:OpenRouterApiKeySecretArn`** — `<FROM_GITHUB_SECRET: CDK_PARAM_OPENROUTER_API_KEY_SECRET_ARN>`,
  the Secrets Manager ARN whose JSON contains the OpenRouter API keys. The secret **must** be a JSON object
  with named keys `statement-parser`, `executive-board`, `linkedin`, `resume`, and `management`
  (a Management API key, not an inference key; see
  `contracts/openrouter-apps.json`). Mint with
  `python3 scripts/mint-openrouter-app-keys.py`. Leave empty to disable PDF
  parsing and the Executive Board LLM.
- **`lxsoftware:OpenRouterModel`** — model slug (default `mistralai/mistral-large-4-0`).
  Pick a model that supports the `file-parser` plugin / file inputs.
- **`lxsoftware:OpenRouterPdfEngine`** — `pdf-text` (free, text-based PDFs),
  `mistral-ocr` (scanned PDFs, paid), or `native` (model-native parsing).
  Defaults to `mistral-ocr`.

Hard-coded in `lxsoftware-stack.ts` (sourced from `contracts/parse-timeouts.json`
via `scripts/sync-contracts.py`): **`AdminApiFn` / `InboundStatementMailFn`
Lambda timeout 300s**, **`OPENROUTER_TIMEOUT_SECONDS` 210s**, **`PARSE_JOB_STALE_SECONDS` /
`PARSE_JOB_STUCK_SECONDS`**, and **async `maxEventAge` 10 minutes** for self-invoked parse
workers. The admin SPA `PARSE_POLL_DEADLINE_MS` must stay above those windows.

Set **`lxsoftware:AdminWebDomainName`** and **`lxsoftware-admin-web:AdminWebDomainName`**
to the same hostname (default in `contracts/admin-domains.json`).

### Statement parse notify email

`AdminApiFn` emails `statements@<InboundMailDomain>` when a parse job
succeeds or fails (inbound mail and admin uploads). Set
**`lxsoftware:StatementParseNotifyEmail`** to one or more comma-separated
addresses. Leave empty to keep notify off. Production uses
`<FROM_GITHUB_SECRET: CDK_PARAM_STATEMENT_PARSE_NOTIFY_EMAIL>` (production
environment secret). The inbound domain must already be a verified SES
identity that can send (out of the SES sandbox, or the destination address
verified).

### Customer mail preview

`lxsoftware:MailPreviewTo` is the test inbox. Production uses
`<FROM_GITHUB_SECRET: CDK_PARAM_MAIL_PREVIEW_TO>`, a repository secret
(the deploy and the preview workflow both read it). A first deploy with
the secret unset leaves the parameter empty, so the role matches no
recipient. The address is copied into the role when the backend deploys.
To change it, update the secret and run **Deploy Backend**. Deleting the
secret leaves the deployed address in place, because an empty value is
dropped and an omitted parameter keeps its previous value. To stop
sends, unset `MAIL_PREVIEW_ROLE_NAME`. After deploy, set that variable
to the `MailPreviewRoleName` output. See
[`setup.md`](../../../docs/deployment/setup.md#5-github-environment-mail-preview).

Secrets should not live in git; pass them via CI secrets or a private
parameter file stored outside of git.
