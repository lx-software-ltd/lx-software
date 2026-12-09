import * as path from "node:path";
import * as cdk from "aws-cdk-lib";
import * as iam from "aws-cdk-lib/aws-iam";
import * as kms from "aws-cdk-lib/aws-kms";
import * as lambda from "aws-cdk-lib/aws-lambda";
import type * as sqs from "aws-cdk-lib/aws-sqs";
import { createPythonLambda } from "./constructs/python-lambda";

/** Products invoke this name in the same account and region. */
export const PARTNER_KEY_NOTIFY_FUNCTION_NAME = "lxsoftware-partner-key-notify";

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
    functionName: PARTNER_KEY_NOTIFY_FUNCTION_NAME,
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
  return notifyFn;
}
