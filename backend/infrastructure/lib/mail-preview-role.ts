import * as cdk from "aws-cdk-lib";
import * as iam from "aws-cdk-lib/aws-iam";

/**
 * GitHub OIDC subject this repository issues for the mail-preview
 * environment. `use_immutable_subject` is on, so the claim is the ID form.
 */
const MAIL_PREVIEW_SUBJECT =
  "repo:lx-software-ltd@321652495/lx-software@1147603768:environment:mail-preview";

const GITHUB_OIDC_HOST = "token.actions.githubusercontent.com";

/** Local parts the customer catalogue sends from SiutindeiBoardMailDomain. */
const BOARD_DOMAIN_LOCAL_PARTS = ["news", "hello", "billing", "board"] as const;

function mailbox(local: string, domain: string): string {
  return cdk.Fn.join("@", [local, domain]);
}

/**
 * Send-only role for the mail-preview workflow.
 *
 * SES authorizes a raw send against the mailbox identity, and a display
 * name is a different identity, so an identity-ARN resource list denies
 * the call in production. The grant is `Resource: *` with conditions on
 * the sender and the recipient, the same shape as `ses-send.ts`.
 *
 * `ForAllValues` matches a request that omits `ses:Recipients`. `Null`
 * false makes that key required, so a request with no recipient fails.
 */
export function defineMailPreviewRole(
  scope: cdk.Stack,
  input: {
    readonly mailPreviewTo: cdk.CfnParameter;
    readonly boardMailDomain: cdk.CfnParameter;
    readonly outreachSendingDomain: cdk.CfnParameter;
    readonly outreachFromLocalPart: cdk.CfnParameter;
  },
): iam.Role {
  const providerArn = cdk.Stack.of(scope).formatArn({
    service: "iam",
    region: "",
    resource: "oidc-provider",
    resourceName: GITHUB_OIDC_HOST,
  });
  const role = new iam.Role(scope, "LxSoftwareMailPreviewRole", {
    roleName: "LxSoftwareMailPreviewRole",
    description:
      "GitHub environment mail-preview. Sends customer previews only to MailPreviewTo.",
    assumedBy: new iam.WebIdentityPrincipal(providerArn, {
      StringEquals: {
        [`${GITHUB_OIDC_HOST}:aud`]: "sts.amazonaws.com",
        [`${GITHUB_OIDC_HOST}:sub`]: MAIL_PREVIEW_SUBJECT,
      },
    }),
  });
  const senders = [
    ...BOARD_DOMAIN_LOCAL_PARTS.map((local) =>
      mailbox(local, input.boardMailDomain.valueAsString),
    ),
    mailbox(input.outreachFromLocalPart.valueAsString, input.outreachSendingDomain.valueAsString),
  ];
  const policy = new iam.Policy(scope, "LxSoftwareMailPreviewSendPolicy", {
    statements: [
      new iam.PolicyStatement({
        actions: ["ses:SendEmail", "ses:SendRawEmail"],
        resources: ["*"],
        conditions: {
          StringEquals: {
            "ses:FromAddress": senders,
          },
          "ForAllValues:StringEquals": {
            "ses:Recipients": [input.mailPreviewTo.valueAsString],
          },
          Null: {
            "ses:Recipients": "false",
          },
        },
      }),
    ],
  });
  policy.attachToRole(role);
  new cdk.CfnOutput(scope, "MailPreviewRoleName", {
    value: role.roleName,
    description:
      "Set the GitHub variable MAIL_PREVIEW_ROLE_NAME to this name after the role deploys.",
  });
  return role;
}
