import * as path from "node:path";
import * as cdk from "aws-cdk-lib";
import * as iam from "aws-cdk-lib/aws-iam";
import * as kms from "aws-cdk-lib/aws-kms";
import * as lambda from "aws-cdk-lib/aws-lambda";
import * as ssm from "aws-cdk-lib/aws-ssm";
import type * as sqs from "aws-cdk-lib/aws-sqs";
import { createPythonLambda } from "./constructs/python-lambda";

/** Other product stacks resolve this name. The value is the forwarder ARN. */
export const PARTNER_KEY_NOTIFY_PARAMETER = "/lxsoftware/partner-key-notify-function-arn";

/**
 * A function whose only job is to forward a partner-key use into the admin
 * mailer. Product roles may invoke this function. They may not invoke
 * AdminApiFn, because that function also runs the board workers.
 */
export function definePartnerKeyNotify(
  scope: cdk.Stack,
  input: {
    readonly adminFn: lambda.Function;
    readonly sharedEncryptionKey: kms.IKey;
    readonly lambdaDeadLetterQueue: sqs.Queue;
  },
): lambda.Function {
  const notifyFn = createPythonLambda(scope, "PartnerKeyNotifyFn", {
    entryDir: path.join(__dirname, "..", "..", "lambda", "partner_key_notify"),
    timeout: cdk.Duration.seconds(10),
    memorySize: 256,
    environmentEncryptionKey: input.sharedEncryptionKey,
    logEncryptionKey: input.sharedEncryptionKey,
    deadLetterQueue: input.lambdaDeadLetterQueue,
    environment: {
      ADMIN_API_FUNCTION_NAME: input.adminFn.functionName,
    },
  });
  input.lambdaDeadLetterQueue.grantSendMessages(notifyFn);
  new lambda.EventInvokeConfig(scope, "PartnerKeyNotifyAsyncInvoke", {
    function: notifyFn,
    retryAttempts: 0,
    maxEventAge: cdk.Duration.minutes(10),
  });
  // Identity policy on this function. Do not grantInvoke on AdminApiFn:
  // a resource-based statement would grow the size-capped function policy.
  new iam.Policy(scope, "PartnerKeyNotifyInvokeAdminPolicy", {
    statements: [
      new iam.PolicyStatement({
        effect: iam.Effect.ALLOW,
        actions: ["lambda:InvokeFunction"],
        resources: [input.adminFn.functionArn],
      }),
    ],
  }).attachToRole(notifyFn.role!);

  const parameter = new ssm.StringParameter(scope, "PartnerKeyNotifyFunctionArn", {
    parameterName: PARTNER_KEY_NOTIFY_PARAMETER,
    stringValue: notifyFn.functionArn,
    description: "ARN of the function that accepts a partner-key use report.",
  });
  const cfnParameter = parameter.node.defaultChild as cdk.CfnResource;
  cfnParameter.addMetadata("checkov", {
    skip: [
      {
        id: "CKV_AWS_337",
        comment:
          "The value is a Lambda ARN, not a secret. Product stacks resolve it with a dynamic reference.",
      },
    ],
  });
  return notifyFn;
}
