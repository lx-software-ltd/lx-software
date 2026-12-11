/**
 * Organisation webhook: mail one verified inbox when a workflow run fails
 * on that repository's default branch.
 *
 * GitHub cannot filter an organisation webhook by branch. This Worker
 * checks the HMAC signature, then keeps a completed run whose conclusion
 * is failure, timed_out, or startup_failure, whose event is not
 * pull_request, whose head repository is that repository, and whose head
 * branch equals repository.default_branch. A later failure of the same
 * workflow sends nothing until a success has cleared it. That success
 * sends one recovery. The record is the STATE binding.
 *
 * The workers.dev URL is public. The webhook secret is the only
 * authorisation. STATE records failing or ok after a send. A redelivery
 * after that write sends nothing. A failed send leaves the record unchanged.
 *
 * The sender is an address on lx-software.com. The display name is
 * LX Software CI. The message is the notice template: text and HTML from
 * the same blocks, with X-LX-Mail and Auto-Submitted. The recipient and
 * the secret come from Worker bindings, not from this file.
 *
 * Publish: python3 scripts/cloudflare/publish-workflow-failure-mail.py apply
 */

export const SENDER_DOMAIN = "lx-software.com";
export const FROM_NAME = "LX Software CI";
export const MAX_BODY_BYTES = 2000000;
const FAILURES = new Set(["failure", "timed_out", "startup_failure"]);
const SIGNATURE_PREFIX = "sha256=";

function sameRepository(payload) {
  const repository = payload.repository;
  const head = payload.workflow_run && payload.workflow_run.head_repository;
  if (!repository || !head || typeof head !== "object" || Array.isArray(head)) return false;
  if (repository.id != null && head.id != null) return String(repository.id) === String(head.id);
  return (
    typeof repository.full_name === "string" &&
    repository.full_name.length > 0 &&
    repository.full_name === head.full_name
  );
}

export function ignoreReason(payload) {
  if (!payload || typeof payload !== "object" || Array.isArray(payload)) return "body";
  if (payload.action !== "completed") return "action";
  const run = payload.workflow_run;
  if (!run || typeof run !== "object" || Array.isArray(run)) return "run";
  if (run.event === "pull_request") return "pull_request";
  if (!sameRepository(payload)) return "repository";
  const repository = payload.repository;
  const branch = repository && !Array.isArray(repository) ? repository.default_branch : "";
  if (typeof branch !== "string" || branch.length === 0 || run.head_branch !== branch) return "branch";
  return "";
}

export function outcome(payload) {
  const reason = ignoreReason(payload);
  if (reason) return reason;
  const conclusion = payload.workflow_run.conclusion;
  if (FAILURES.has(conclusion)) return "";
  if (conclusion === "success") return "success";
  return "conclusion";
}

function workflowKey(run) {
  const id = run.workflow_id;
  if (typeof id === "number" && Number.isInteger(id) && id > 0) return String(id);
  if (typeof id === "string" && /^[1-9][0-9]{0,18}$/.test(id)) return id;
  return oneLine(run.name, "workflow");
}

function stateKey(payload) {
  return `${repositoryName(payload)}/${workflowKey(payload.workflow_run)}`.slice(0, 512);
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

const SEVERITY = {
  failure: { word: "Failed", colour: "#9b2335" },
  recovered: { word: "Recovered", colour: "#1e7a46" },
};
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const DARK = `<style>
@media (prefers-color-scheme: dark) {
  .lx-page { background:#121212 !important; }
  .lx-card { background:#1c1c1c !important; }
  .lx-text, .lx-text p, .lx-text li, .lx-text h1, .lx-text td { color:#f3f3f3 !important; }
  .lx-muted, .lx-muted p { color:#d0d0d0 !important; }
  .lx-quote { background:#2a2a2a !important; color:#f3f3f3 !important; border-left-color:#888888 !important; }
}
html.lx-dark .lx-page { background:#121212 !important; }
html.lx-dark .lx-card { background:#1c1c1c !important; }
html.lx-dark .lx-text, html.lx-dark .lx-text p, html.lx-dark .lx-text li,
html.lx-dark .lx-text h1, html.lx-dark .lx-text td { color:#f3f3f3 !important; }
html.lx-dark .lx-muted, html.lx-dark .lx-muted p, html.lx-dark .lx-muted a { color:#d0d0d0 !important; }
html.lx-dark .lx-quote { background:#2a2a2a !important; color:#f3f3f3 !important; border-left-color:#888888 !important; }
html.lx-dark .lx-button { outline:1px solid #f3f3f3; }
@media (prefers-color-scheme: dark) {
  .lx-muted a { color:#d0d0d0 !important; }
  .lx-button { outline:1px solid #f3f3f3; }
}
</style>`;

function esc(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#x27;");
}

function escText(value) {
  return esc(value).replace(/\n/g, "<br>");
}

function formatHkt(iso) {
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Hong_Kong",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(new Date(iso));
  const get = (type) => parts.find((part) => part.type === type).value;
  return `${Number(get("day"))} ${MONTHS[Number(get("month")) - 1]} ${get("year")}, ${get("hour")}:${get("minute")} HKT`;
}

function clipSubject(text) {
  const chars = Array.from(text);
  return chars.length <= 120 ? text : `${chars.slice(0, 119).join("")}…`;
}

export function renderNotice(input) {
  const severity = SEVERITY[input.severity] || SEVERITY.failure;
  const subject = clipSubject(`[LX Software] CI: ${input.happened}`);
  const facts = Array.isArray(input.facts) ? input.facts : [];
  const action = input.action && input.action.url ? input.action : null;
  const footer = [
    "Sent automatically.",
    input.catalogueId,
    input.environment,
    input.jobId,
    formatHkt(input.sentAt),
  ].join("\n");
  const text = [
    `${severity.word} · LX Software · CI`,
    input.headline,
    facts.map(([label, value]) => `${label}: ${value}`).join("\n"),
    action ? `${action.label}: ${action.url}` : "",
    footer,
  ]
    .filter((part) => part)
    .join("\n\n")
    .replace(/\s+$/, "")
    .concat("\n");
  const factRows = facts
    .map(
      ([label, value]) =>
        `<tr><td style="padding:4px 12px 4px 0;color:#4a4a4a;vertical-align:top;">${escText(label)}</td><td style="padding:4px 0;vertical-align:top;">${escText(value)}</td></tr>`,
    )
    .join("");
  const actionHtml = action
    ? `<tr><td style="padding:8px 28px 0;"><table role="presentation" cellspacing="0" cellpadding="0"><tr><td class="lx-button" style="border-radius:6px;background:#111111;"><a href="${esc(action.url)}" style="display:inline-block;padding:12px 18px;color:#ffffff;text-decoration:none;font-weight:700;">${esc(action.label)}</a></td></tr></table><p style="margin:8px 0 0;font-size:13px;">${esc(action.url)}</p></td></tr>`
    : "";
  const html =
    "<!DOCTYPE html>" +
    '<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">' +
    '<meta name="color-scheme" content="light dark"><meta name="supported-color-schemes" content="light dark">' +
    `${DARK}</head><body class="lx-page" style="margin:0;padding:0;background:#f4f4f4;">` +
    '<table role="presentation" class="lx-page" width="100%" cellspacing="0" cellpadding="0" style="background:#f4f4f4;">' +
    '<tr><td align="center" style="padding:24px 12px;">' +
    '<table role="presentation" class="lx-card lx-text" width="100%" cellspacing="0" cellpadding="0" ' +
    'style="max-width:600px;width:100%;background:#ffffff;font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif;color:#222222;font-size:15px;line-height:1.5;">' +
    `<tr><td style="padding:10px 28px;background:${severity.colour};color:#ffffff;font-size:13px;font-weight:700;">${escText(`${severity.word} · LX Software · CI`)}</td></tr>` +
    `<tr><td style="padding:8px 28px 0;"><h1 style="margin:0 0 16px;font-size:22px;line-height:1.3;">${escText(input.headline)}</h1></td></tr>` +
    `<tr><td style="padding:8px 28px 0;"><table role="presentation" cellspacing="0" cellpadding="0" style="margin:0 0 16px;">${factRows}</table></td></tr>` +
    actionHtml +
    `<tr><td class="lx-muted" style="padding:8px 28px 24px;color:#4a4a4a;font-size:12px;">${escText(footer)}</td></tr>` +
    "</table></td></tr></table></body></html>\n";
  return {
    subject,
    text,
    html,
    headers: {
      From: `${input.fromName} <${input.fromAddress}>`,
      "X-LX-Mail": catalogueHeader(input),
      "Auto-Submitted": "auto-generated",
    },
  };
}

function catalogueHeader(input) {
  const base = `${input.catalogueId}; env=${input.environment}`;
  const id = String(input.messageId || "").trim();
  return id ? `${base}; id=${id}` : base;
}

function safeId(value) {
  const cleaned = String(value || "").replace(/[^A-Za-z0-9._-]/g, "");
  return cleaned || "run";
}

export function messageFor(payload, env, kind = "failure") {
  const run = payload.workflow_run;
  const repo = repositoryName(payload);
  const workflow = oneLine(run.name, "workflow").replace(/[\[\]]/g, "");
  const recovered = kind === "success";
  const facts = [
    ["Repository", repo],
    ["Workflow", workflow],
    ["Conclusion", oneLine(String(run.conclusion || ""), "")],
    ["Branch", oneLine(run.head_branch, "")],
    ["Event", oneLine(run.event, "")],
    ["Commit", commit(run.head_sha)],
    ["Actor", oneLine(login(run), "unknown")],
    ["Attempt", attempt(run.run_attempt)],
  ];
  if (recovered) facts.push(["Status", "recovered"]);
  const href = runUrl(run.html_url);
  const id = safeId(run.id || run.workflow_id);
  const rendered = renderNotice({
    catalogueId: recovered ? "lx.ci.workflow-recovered" : "lx.ci.workflow-failed",
    severity: recovered ? "recovered" : "failure",
    happened: `${workflow} ${recovered ? "recovered" : "failed"} in ${repo}`,
    headline: `${workflow} ${recovered ? "recovered" : "failed"} on the default branch.`,
    facts,
    action: href ? { label: "Run", url: href } : null,
    jobId: id,
    environment: "production",
    sentAt: new Date().toISOString(),
    fromAddress: env.MAIL_FROM,
    fromName: FROM_NAME,
  });
  return {
    to: env.MAIL_TO,
    from: { email: env.MAIL_FROM, name: FROM_NAME },
    subject: rendered.subject,
    text: rendered.text,
    html: rendered.html,
    headers: {
      "X-LX-Mail": rendered.headers["X-LX-Mail"],
      "Auto-Submitted": rendered.headers["Auto-Submitted"],
    },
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
  const decision = outcome(payload);
  if (decision !== "" && decision !== "success") return json(200, { ignored: decision });
  if (!mailConfigured(env) || !env.STATE) return json(500, { error: "mail" });
  const key = stateKey(payload);
  let current = "";
  try {
    current = (await env.STATE.get(key)) || "";
  } catch (error) {
    console.log(JSON.stringify({ state: sendErrorCode(error) }));
    return json(502, { error: "state" });
  }
  const failing = current === "failing";
  if (decision === "" && failing) return json(200, { ignored: "repeat" });
  if (decision === "success" && !failing) return json(200, { ignored: "ok" });
  try {
    await send(messageFor(payload, env, decision === "success" ? "success" : "failure"));
  } catch (error) {
    console.log(JSON.stringify({ send: sendErrorCode(error) }));
    return json(502, { error: "send" });
  }
  try {
    await env.STATE.put(key, decision === "success" ? "ok" : "failing");
  } catch (error) {
    console.log(JSON.stringify({ state: sendErrorCode(error) }));
    return json(502, { error: "state" });
  }
  return json(200, { sent: true });
}

export default {
  async fetch(request, env) {
    return handle(request, env, (message) => env.EMAIL.send(message));
  },
};
