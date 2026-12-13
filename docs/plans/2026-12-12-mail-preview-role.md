# Plan: mail preview send-only role

**Status**: In progress
**Zone**: red

The owner approved this phase on 12 Dec 2026. It adds the send-only role for the customer mail preview.

## Goal

A role the mail-preview workflow can assume, and a parameter for the test inbox. The role can send customer previews to that inbox and nowhere else.

## Non-goals

Creating the GitHub environment, the repository secret, or `MAIL_PREVIEW_ROLE_NAME`. Those stay with the owner. No configuration set. The first send waits for the environment, the secret, and the role variable.

## Files

- `backend/infrastructure/lib/mail-preview-role.ts` — `LxSoftwareMailPreviewRole`
- `backend/infrastructure/lib/admin-parameters-product.ts` — `MailPreviewTo`
- `backend/infrastructure/lib/lxsoftware-stack.ts` — wires the role
- `backend/infrastructure/params/production.json` and `params/README.md`
- `.github/workflows/deploy-backend.yml` and `cdk-diff.yml` — map `CDK_PARAM_MAIL_PREVIEW_TO`
- `docs/deployment/setup.md` and `docs/deployment/admin-website.md`

## Invariants this change preserves

The role trusts only `repo:lx-software-ltd@321652495/lx-software@1147603768:environment:mail-preview`. The policy allows `ses:SendEmail` and `ses:SendRawEmail`. `ses:Recipients` must be present and equal to `MailPreviewTo`. `ses:FromAddress` must be `news`, `hello`, `billing`, or `board` on `SiutindeiBoardMailDomain`, or the outreach local part on `SiutindeiBoardOutreachSendingDomain`. Those local parts match the mail code defaults the render job uses. The resource is `*`. An identity-ARN list denies a raw send in this account, which is why the other SES grants use the same shape. An empty `MailPreviewTo` matches no real recipient. Unset `MAIL_PREVIEW_ROLE_NAME` to stop sends. Deleting the secret leaves the deployed address in place.

## Done when

`npm test` and `npm run build` in `backend/infrastructure` pass. The template shows the role, the two conditions, and no other SES action on that policy.

## Rollback

Revert the commit. Unset `MAIL_PREVIEW_ROLE_NAME` if it was set. `render` keeps working.
