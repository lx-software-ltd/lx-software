/**
 * Organisation webhook: mail one verified inbox when a workflow run fails
 * on that repository's default branch.
 *
 * GitHub cannot filter an organisation webhook by branch. This Worker
 * checks the HMAC signature, then keeps a completed run whose conclusion
 * is failure, timed_out, or startup_failure, whose event is not
 * pull_request, and whose head branch equals repository.default_branch.
 *
 * The workers.dev URL is public. The webhook secret is the only
 * authorisation. A GitHub redelivery sends another email; nothing is stored.
 *
 * The sender is an address on siutindei.com. The recipient and the secret
 * come from Worker bindings, not from this file.
 *
 * Publish: python3 scripts/cloudflare/publish-workflow-failure-mail.py apply
 */

export const SENDER_DOMAIN = "siutindei.com";
export const MAX_BODY_BYTES = 2000000;
const FAILURES = new Set(["failure", "timed_out", "startup_failure"]);
const SIGNATURE_PREFIX = "sha256=";

export function ignoreReason(payload) {
  if (!payload || typeof payload !== "object" || Array.isArray(payload)) return "body";
  if (payload.action !== "completed") return "action";
  const run = payload.workflow_run;
  if (!run || typeof run !== "object" || Array.isArray(run)) return "run";
  if (!FAILURES.has(run.conclusion)) return "conclusion";
  if (run.event === "pull_request") return "pull_request";
  const repository = payload.repository;
  const branch = repository && !Array.isArray(repository) ? repository.default_branch : "";
  if (typeof branch !== "string" || branch.length === 0 || run.head_branch !== branch) return "branch";
  return "";
}

export async function verifySignature(secret, body, header) {
  if (typeof secret !== "string" || secret.length === 0) return false;
  if (typeof header !== "string" || !header.startsWith(SIGNATURE_PREFIX)) return false;
  const expected = header.slice(SIGNATURE_PREFIX.length).toLowerCase();
  if (!/^[0-9a-f]{64}$/.test(expected)) return false;
  const key = await crypto.subtle.importKey(
    "raw",
    new TextEncoder().encode(secret),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"],
  );
  const bytes = body instanceof Uint8Array ? body : new Uint8Array(body);
  const mac = await crypto.subtle.sign("HMAC", key, bytes);
  const actual = [...new Uint8Array(mac)].map((part) => part.toString(16).padStart(2, "0")).join("");
  return constantTimeEqual(actual, expected);
}

function constantTimeEqual(left, right) {
  if (left.length !== right.length) return false;
  let diff = 0;
  for (let index = 0; index < left.length; index += 1) {
    diff |= left.charCodeAt(index) ^ right.charCodeAt(index);
  }
  return diff === 0;
}

function oneLine(value, fallback) {
  if (typeof value !== "string") return fallback;
  const cleaned = value.replace(/[\r\n\t]+/g, " ").trim();
  if (!cleaned || cleaned.length > 300) return fallback;
  return cleaned;
}

function repositoryName(payload) {
  const full = payload.repository && payload.repository.full_name;
  if (typeof full !== "string") return "unknown";
  const parts = full.split("/");
  if (parts.length !== 2) return "unknown";
  if (!/^[A-Za-z0-9_.-]+$/.test(parts[0]) || !/^[A-Za-z0-9_.-]+$/.test(parts[1])) return "unknown";
  return full;
}

function login(run) {
  const actor = run.actor && run.actor.login;
  if (typeof actor === "string" && actor.trim()) return actor;
  const triggering = run.triggering_actor && run.triggering_actor.login;
  return typeof triggering === "string" ? triggering : "";
}

function commit(value) {
  if (typeof value !== "string" || !/^[0-9a-f]{7,64}$/i.test(value)) return "";
  return value.toLowerCase();
}

function attempt(value) {
  if (!Number.isInteger(value) || value < 1 || value > 100) return "";
  return String(value);
}

function runUrl(href) {
  if (typeof href !== "string") return "";
  try {
    const url = new URL(href);
    if (url.protocol !== "https:" || url.hostname !== "github.com") return "";
    return url.toString();
  } catch {
    return "";
  }
}

export function messageFor(payload, env) {
  const run = payload.workflow_run;
  const repo = repositoryName(payload);
  const workflow = oneLine(run.name, "workflow");
  const lines = [
    `Repository: ${repo}`,
    `Workflow: ${workflow}`,
    `Conclusion: ${run.conclusion}`,
    `Branch: ${oneLine(run.head_branch, "")}`,
    `Event: ${oneLine(run.event, "")}`,
    `Commit: ${commit(run.head_sha)}`,
    `Actor: ${oneLine(login(run), "unknown")}`,
    `Attempt: ${attempt(run.run_attempt)}`,
  ];
  const href = runUrl(run.html_url);
  if (href) lines.push(`Run: ${href}`);
  const subject = `${run.conclusion}: ${repo} ${workflow}`.replace(/[\r\n]+/g, " ").slice(0, 180);
  return {
    to: env.MAIL_TO,
    from: env.MAIL_FROM,
    subject,
    text: `${lines.join("\n")}\n`,
  };
}

function oneAddress(value) {
  if (typeof value !== "string" || value !== value.trim()) return false;
  if (/[\s,;]/.test(value)) return false;
  const parts = value.split("@");
  if (parts.length !== 2 || parts[0].length === 0) return false;
  const domain = parts[1];
  return domain.includes(".") && !domain.startsWith(".") && !domain.endsWith(".");
}

function mailConfigured(env) {
  if (!env || !oneAddress(env.MAIL_FROM) || !oneAddress(env.MAIL_TO)) return false;
  return env.MAIL_FROM.split("@")[1].toLowerCase() === SENDER_DOMAIN;
}

function json(status, body) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function sendErrorCode(error) {
  const code = error && typeof error.code === "string" ? error.code : "";
  return /^E_[A-Z0-9_]{1,40}$/.test(code) ? code : "send_failed";
}

export async function handle(request, env, send) {
  if (request.method !== "POST") return json(405, { error: "method" });
  const buffer = await request.arrayBuffer();
  if (buffer.byteLength > MAX_BODY_BYTES) return json(413, { error: "body" });
  const header = request.headers.get("x-hub-signature-256") || "";
  const valid = await verifySignature(env && env.WEBHOOK_SECRET, buffer, header);
  if (!valid) return json(401, { error: "signature" });
  if ((request.headers.get("x-github-event") || "") !== "workflow_run") {
    return json(200, { ignored: "event" });
  }
  let payload;
  try {
    payload = JSON.parse(new TextDecoder().decode(buffer));
  } catch {
    return json(400, { error: "json" });
  }
  const reason = ignoreReason(payload);
  if (reason) return json(200, { ignored: reason });
  if (!mailConfigured(env)) return json(500, { error: "mail" });
  try {
    await send(messageFor(payload, env));
  } catch (error) {
    console.log(JSON.stringify({ send: sendErrorCode(error) }));
    return json(502, { error: "send" });
  }
  return json(200, { sent: true });
}

export default {
  async fetch(request, env) {
    return handle(request, env, (message) => env.EMAIL.send(message));
  },
};
