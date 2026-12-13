# Deployment setup (AWS + GitHub Actions)

One-time prerequisites shared by every deploy workflow. Do these before
[`public-website.md`](./public-website.md) or [`admin-website.md`](./admin-website.md).

## 1. GitHub OIDC provider

**IAM → Identity providers → Add provider**

- Provider type: **OpenID Connect**
- Provider URL: `https://token.actions.githubusercontent.com`
- Audience: `sts.amazonaws.com`

## 2. `GitHubActionsRole`

The workflows assume an IAM role named `GitHubActionsRole`.

### Create it (if missing)

1. **IAM → Roles → Create role** (tag `Organization: LX Software`,
   `Project: Public Website`).
2. Trusted entity **Web identity**, provider
   `token.actions.githubusercontent.com`, audience `sts.amazonaws.com`.
3. Permissions: `AdministratorAccess` to start; tighten to the list below.
4. Name: `GitHubActionsRole`.

### Trust policy

Apply [`../architecture/github-actions-trust-policy.json`](../architecture/github-actions-trust-policy.json):

```bash
aws iam update-assume-role-policy \
  --role-name GitHubActionsRole \
  --policy-document file://docs/architecture/github-actions-trust-policy.json
```

It trusts every repository in the `lx-software-ltd` organization through
two `sub` formats:

- `repo:lx-software-ltd/*` — name-only format, issued to repositories
  created before July 15, 2026 and not renamed or transferred since.
- `repo:lx-software-ltd@321652495/*` — immutable-ID format
  (`repo:OWNER@OWNER-ID/REPO@REPO-ID:...`) for repositories created,
  renamed or transferred after that date. `321652495` is the organization
  id.

Both end in `*` so branch, environment and pull-request subjects match.
Check which format a repository issues with
`gh api repos/lx-software-ltd/<REPO>/actions/oidc/customization/sub`.

### Permissions

CDK deploys through the roles created by `cdk bootstrap`, so the role must
be able to assume them and read the bootstrap version parameter
(`ACCOUNT_ID` = your account; `hnb659fds` = your qualifier if you changed
it):

```json
{
  "Effect": "Allow",
  "Action": "sts:AssumeRole",
  "Resource": [
    "arn:aws:iam::ACCOUNT_ID:role/cdk-hnb659fds-deploy-role-*",
    "arn:aws:iam::ACCOUNT_ID:role/cdk-hnb659fds-lookup-role-*",
    "arn:aws:iam::ACCOUNT_ID:role/cdk-hnb659fds-file-publishing-role-*",
    "arn:aws:iam::ACCOUNT_ID:role/cdk-hnb659fds-image-publishing-role-*"
  ]
}
```

```json
{
  "Effect": "Allow",
  "Action": "ssm:GetParameter",
  "Resource": "arn:aws:ssm:*:ACCOUNT_ID:parameter/cdk-bootstrap/*"
}
```

For the three stacks (`lxsoftware-public-www`, `lxsoftware`,
`lxsoftware-admin-web`) the role also needs:

- **CloudFormation** `DescribeStacks` on
  `arn:aws:cloudformation:REGION:ACCOUNT_ID:stack/lxsoftware/*`,
  `arn:aws:cloudformation:REGION:ACCOUNT_ID:stack/lxsoftware-public-www/*`,
  and `arn:aws:cloudformation:REGION:ACCOUNT_ID:stack/lxsoftware-admin-web/*`.
  **Deploy Admin Web** reads `UserPoolClientId`, `CognitoDomain`, and
  `AdminApiBaseUrl` from `lxsoftware` before it uploads the SPA. A missing
  grant fails that step with `AccessDenied` and uploads nothing.
- **S3** `GetObject` / `PutObject` / `DeleteObject` / `ListBucket` on the
  two website buckets (`lxsoftware-public-www` origin and
  `lxsoftware-admin-web-*`) for the deploy scripts.
- **CloudFront** `CreateInvalidation` on both distributions.
- For the **Manage Public API Keys** workflow: DynamoDB read/write on
  `lxsoftware-admin-records` (`PutItem` for mint, plus the read and update
  calls behind `list` / `revoke` / `set-write`) and `kms:Decrypt` on the
  shared CMK. An `AccessDenied` in that workflow names the missing action.

If CDK Bootstrap was run from a different repository, confirm the bootstrap
roles' trust policy allows `GitHubActionsRole` to assume them.

## 3. CDK Bootstrap

Once per account/region. The stacks deploy to `AWS_REGION`; CloudFront
certificates for the admin site need `us-east-1` as well.

Via GitHub Actions: **Actions → CDK Bootstrap → Run workflow**.

Locally:

```bash
cd backend/infrastructure
npm ci
npx cdk bootstrap aws://ACCOUNT_ID/REGION
npx cdk bootstrap aws://ACCOUNT_ID/us-east-1   # admin ACM certificate
```

## 4. GitHub environment (`production`)

Organization. `AWS_ACCOUNT_ID` is an organization secret. Workflows read `secrets.AWS_ACCOUNT_ID`. A variable of the same name is not read. `AWS_REGION`, `CDK_BOOTSTRAP_QUALIFIER`, and `CDK_PARAM_FILE` are organization variables. `AWS_REGION` is the target region and must match where CDK Bootstrap ran. Set `CDK_BOOTSTRAP_QUALIFIER` only when the bootstrap did not use the default `hnb659fds`. `CDK_PARAM_FILE` is the parameter-file path, for example `backend/infrastructure/params/production.json` (`backend/infrastructure/params/README.md` lists the keys).

Variables:

| Variable | Purpose |
|----------|---------|
| `PUBLIC_WEBSITE_STACK_NAME` | Defaults to `lxsoftware-public-www`. |
| `VITE_MEDIA_BASE_URL` | Public site only. `https://media.lx-software.com` (no trailing slash). Empty serves the harbour files from the site itself. |
| `VITE_CONTACT_TEL` | Public site only. E.164 with a leading `+`, or empty. |
| `VITE_CONTACT_WHATSAPP` | Public site only. Digits only, or empty. |
| `VITE_CONTACT_EMAIL` | Leave unset. The mailto address is `site.email` in `apps/public_www/src/content/site.json`. A value here overrides that. Delete `VITE_OWNER_NAME` if it is still set; nothing reads it. |
| `VITE_CONTACT_WECHAT_ID` | Public site only. Shown on `/wechat`, or empty. |
| `VITE_CONTACT_LINKEDIN` | Public site only. LinkedIn profile URL or `in/<slug>`, or empty. |
| `VITE_GTM_ID` | Public site only. Google Tag Manager container id (`GTM-XXXXXXX`), or empty for no analytics. Setup in [`public-website.md`](./public-website.md#google-analytics-4-and-tag-manager). |
| `ADMIN_GOOGLE_CLIENT_ID` | Google OAuth client id. See [`admin-website.md`](./admin-website.md). The admin certificate is `lxsoftware-admin-web:AdminWebCertificateArn` in the CDK parameter file. **Deploy Admin Web** reads the client id, Hosted UI origin, and API URL from the `lxsoftware` stack. |

Secrets:

| Secret | Purpose |
|--------|---------|
| `ADMIN_GOOGLE_CLIENT_SECRET` | Google OAuth client secret (CDK `noEcho`). |
| `ADMIN_FEDERATED_EMAIL_ALLOWLIST` | Comma-separated lower-case Google admin emails (CDK `noEcho`). **Deploy Backend** reads this production environment secret, publishes the public website stack, then stops before the admin stacks when any entry is empty or not an email address. See [`admin-website.md`](./admin-website.md). |
| `SIUTINDEI_BOARD_META_VERIFY_TOKEN` | Meta webhook GET handshake (`SiutindeiBoardMetaVerifyToken`, CDK `noEcho`). Production environment secret. **Deploy Backend** passes it only when non-empty, so an unset secret never blanks the live token. Letters and digits, 40 or more. See [`admin-website.md`](./admin-website.md#board-meta-page-instagram-whatsapp). |
| `PUBLIC_API_KEY_GPG_PASSPHRASE` | Encrypts minted keys in the public workflow logs. |
| `OPENROUTER_MANAGEMENT_API_KEY` | For **Mint OpenRouter App Keys**. |

## 5. GitHub environment (`mail-preview`)

Repository environment. Deployment branch: `main` only. No required reviewers.

| Name | Kind | Purpose |
|------|------|---------|
| `CDK_PARAM_MAIL_PREVIEW_TO` | Repository secret | Test inbox. `lxsoftware:MailPreviewTo`. Both **Deploy Backend** and the preview workflow read it, so it is not an environment secret. |
| `MAIL_PREVIEW_ROLE_NAME` | Repository variable | `LxSoftwareMailPreviewRole`, set after that role deploys. Empty skips the send job. |
| `MAIL_PREVIEW_CONFIGURATION_SET` | Repository variable | Leave unset. This stack does not create a preview configuration set. |

The role trusts only `repo:lx-software-ltd@321652495/lx-software@1147603768:environment:mail-preview`. This repository issues that ID-form subject. The organization id and the repository id are already public through the GitHub API. This repository is public, so the deployment branch rule above is the control that matters: `main` only. That rule keeps the send job on `main`. The role can still email only the test inbox.

The address is copied into the role's policy when the backend deploys. To change the inbox, update `CDK_PARAM_MAIL_PREVIEW_TO` and run **Deploy Backend**. Deleting the secret leaves the deployed address in place. The deploy script drops an empty value, and CloudFormation keeps the previous value of an omitted parameter. To stop sends, unset `MAIL_PREVIEW_ROLE_NAME`. The render job keeps working.

`MailPreviewTo` is `noEcho`. That hides the parameter value in CloudFormation events. The address remains in the deployed IAM policy, readable by anyone in the account who can read IAM.

The policy allows From `news@`, `hello@`, `billing@`, and `board@` on `SiutindeiBoardMailDomain`, plus the outreach local part on `SiutindeiBoardOutreachSendingDomain`. The render job builds those same addresses from the mail code defaults, because that job has no Lambda environment. The parameter defaults match those code defaults, and `production.json` does not override the mail domain or the outreach parameters. If one side changes, SES denies the send.

## Troubleshooting

**`SSM parameter /cdk-bootstrap/hnb659fds/version not found`** — bootstrap
has not run in that region, or the role lacks `ssm:GetParameter` (see §2).

**`current credentials could not be used to assume … deploy-role`** — the
role lacks the `sts:AssumeRole` statement in §2, or the bootstrap roles do
not trust it.
