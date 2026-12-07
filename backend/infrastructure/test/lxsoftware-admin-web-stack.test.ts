import * as cdk from "aws-cdk-lib";
import { Template } from "aws-cdk-lib/assertions";
import {
  ADMIN_CSP_AFTER_CONNECT,
  ADMIN_CSP_BEFORE_CONNECT,
  adminContentSecurityPolicy,
  mockAdminContentSecurityPolicy,
} from "../lib/admin-content-security-policy";
import { LxsoftwareAdminWebStack } from "../lib/lxsoftware-admin-web-stack";

type Statement = {
  Sid?: string;
  Effect: string;
  Action: string | string[];
  Principal?: Record<string, unknown>;
  Condition?: Record<string, Record<string, unknown>>;
};

type BucketPolicyResource = {
  Properties: { Bucket: unknown; PolicyDocument: { Statement: Statement[] } };
};

describe("LxsoftwareAdminWebStack bucket policy", () => {
  let policies: Record<string, BucketPolicyResource>;
  let bucketLogicalId: string;
  let ownPolicyId: string;

  beforeAll(() => {
    const app = new cdk.App({
      context: { "aws:cdk:bundling-stacks": [] },
    });
    const stack = new LxsoftwareAdminWebStack(app, "lxsoftware-admin-web", {
      env: { account: "123456789012", region: "ap-southeast-1" },
      cspApiConnectOrigin:
        "https://example.execute-api.ap-southeast-1.amazonaws.com",
      cspAssetsConnectOrigins: "https://bucket.s3.amazonaws.com",
    });
    policies = Template.fromStack(stack).findResources(
      "AWS::S3::BucketPolicy",
    ) as Record<string, BucketPolicyResource>;

    const logicalId = (construct: cdk.IResource) =>
      stack.getLogicalId(construct.node.defaultChild as cdk.CfnElement);
    bucketLogicalId = logicalId(stack.bucket);
    ownPolicyId = logicalId(stack.bucket.policy!);
  });

  function policiesForOriginBucket(): string[] {
    return Object.entries(policies)
      .filter(([, res]) => (res.Properties.Bucket as { Ref: string }).Ref === bucketLogicalId)
      .map(([id]) => id)
      .sort();
  }

  test("the bucket's own policy carries both the HTTPS-only deny and the OAC read grant", () => {
    const statements = policies[ownPolicyId].Properties.PolicyDocument.Statement;

    const sslDeny = statements.find(
      (s) => s.Effect === "Deny" && s.Condition?.Bool?.["aws:SecureTransport"] === "false",
    );
    expect(sslDeny?.Action).toBe("s3:*");

    const oacRead = statements.find(
      (s) => s.Sid === "AllowCloudFrontServicePrincipalReadOnly",
    );
    expect(oacRead?.Effect).toBe("Allow");
    expect(oacRead?.Action).toBe("s3:GetObject");
    expect(oacRead?.Principal).toEqual({ Service: "cloudfront.amazonaws.com" });
    expect(oacRead?.Condition?.StringEquals?.["AWS:SourceArn"]).toBeDefined();
  });

  test("no other policy targets the origin bucket", () => {
    expect(policiesForOriginBucket()).toEqual([ownPolicyId]);
  });
});

function flatten(value: unknown): string {
  if (typeof value === "string") return value;
  if (value && typeof value === "object" && "Fn::Join" in value) {
    const [separator, parts] = (value as { "Fn::Join": [string, unknown[]] })["Fn::Join"];
    return parts.map((part) => (typeof part === "string" ? part : "REF")).join(separator);
  }
  return "";
}

function directives(csp: string): Map<string, string[]> {
  const out = new Map<string, string[]>();
  for (const part of csp.split(";")) {
    const [name, ...values] = part.trim().split(/\s+/);
    if (name) out.set(name, values);
  }
  return out;
}

describe("LxsoftwareAdminWebStack content security policy", () => {
  let csp: Map<string, string[]>;
  let policyText: string;

  beforeAll(() => {
    const app = new cdk.App({
      context: { "aws:cdk:bundling-stacks": [] },
    });
    const stack = new LxsoftwareAdminWebStack(app, "lxsoftware-admin-web-csp", {
      env: { account: "123456789012", region: "ap-southeast-1" },
      cspApiConnectOrigin:
        "https://example.execute-api.ap-southeast-1.amazonaws.com",
      cspAssetsConnectOrigins: "https://bucket.s3.amazonaws.com",
    });
    const policies = Template.fromStack(stack).findResources(
      "AWS::CloudFront::ResponseHeadersPolicy",
    );
    const [policy] = Object.values(policies) as {
      Properties: {
        ResponseHeadersPolicyConfig: {
          SecurityHeadersConfig: { ContentSecurityPolicy: { ContentSecurityPolicy: unknown } };
        };
      };
    }[];
    policyText = flatten(
      policy.Properties.ResponseHeadersPolicyConfig.SecurityHeadersConfig.ContentSecurityPolicy.ContentSecurityPolicy,
    );
    csp = directives(policyText);
  });

  test("pictures stay on data addresses and a draft video may use a blob address", () => {
    const origins = [
      "https://auth.example",
      "https://example.execute-api.ap-southeast-1.amazonaws.com",
      "https://bucket.s3.amazonaws.com",
    ];
    expect(ADMIN_CSP_BEFORE_CONNECT + origins.join(" ") + ADMIN_CSP_AFTER_CONNECT).toBe(
      adminContentSecurityPolicy(origins),
    );
    expect(policyText.startsWith(ADMIN_CSP_BEFORE_CONNECT)).toBe(true);
    expect(policyText.endsWith(ADMIN_CSP_AFTER_CONNECT)).toBe(true);
    expect(csp.get("default-src")).toEqual(["'self'"]);
    expect(csp.get("script-src")).toEqual(["'self'", "https://connect.facebook.net"]);
    expect(csp.get("img-src")).toEqual(["'self'", "data:"]);
    expect(csp.get("media-src")).toEqual(["'self'", "blob:"]);
    expect(csp.get("style-src")).toEqual(["'self'", "'unsafe-inline'"]);
    expect(csp.get("frame-src")).toEqual(["https://www.facebook.com"]);
    expect(csp.get("frame-ancestors")).toEqual(["'none'"]);
    const flat = [
      csp.get("default-src"),
      csp.get("script-src"),
      csp.get("connect-src"),
      csp.get("img-src"),
      csp.get("media-src"),
      csp.get("style-src"),
      csp.get("frame-src"),
      csp.get("frame-ancestors"),
    ];
    expect(flat.every((values) => values && values.length > 0)).toBe(true);
    expect(mockAdminContentSecurityPolicy()).toContain("media-src 'self' blob:");
    expect(mockAdminContentSecurityPolicy()).toContain("script-src 'self' 'unsafe-inline'");
    expect(mockAdminContentSecurityPolicy()).not.toContain("execute-api");
  });
});
