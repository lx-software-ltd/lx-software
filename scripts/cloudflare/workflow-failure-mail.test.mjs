import assert from "node:assert/strict";
import { test } from "node:test";

import worker, {
  MAX_BODY_BYTES,
  handle,
  ignoreReason,
  messageFor,
  verifySignature,
} from "./workflow-failure-mail.mjs";

const SECRET = "test-webhook-secret";

function encode(text) {
  return new TextEncoder().encode(text);
}

async function sign(secret, bytes) {
  const key = await crypto.subtle.importKey(
    "raw",
    encode(secret),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"],
  );
  const mac = await crypto.subtle.sign("HMAC", key, bytes);
  const hex = [...new Uint8Array(mac)].map((part) => part.toString(16).padStart(2, "0")).join("");
  return `sha256=${hex}`;
}

function payload(runOverrides = {}, repoOverrides = {}) {
  return {
    action: "completed",
    workflow_run: {
      conclusion: "failure",
      event: "push",
      head_branch: "main",
      head_sha: "0123456789abcdef0123456789abcdef01234567",
      name: "Test",
      html_url: "https://github.com/lx-software-ltd/example/actions/runs/15",
      run_attempt: 2,
      actor: { login: "octocat" },
      ...runOverrides,
    },
    repository: {
      full_name: "lx-software-ltd/example",
      default_branch: "main",
      ...repoOverrides,
    },
  };
}

function env(overrides = {}) {
  return {
    WEBHOOK_SECRET: SECRET,
    MAIL_FROM: "ci@siutindei.com",
    MAIL_TO: "owner@example.com",
    ...overrides,
  };
}

async function post(body, headers, method = "POST") {
  const bytes = typeof body === "string" ? encode(body) : body;
  const signature = await sign(SECRET, bytes);
  return new Request("https://workflow-failure-mail.example.workers.dev/", {
    method,
    body: bytes,
    headers: {
      "content-type": "application/json",
      "x-hub-signature-256": signature,
      "x-github-event": "workflow_run",
      ...headers,
    },
  });
}

test("signature accepts the raw body and rejects a different body", async () => {
  const body = encode('{"ok":true,"name":"caf\u00e9"}');
  const header = await sign(SECRET, body);
  assert.equal(await verifySignature(SECRET, body, header), true);
  assert.equal(await verifySignature(SECRET, body, `sha256=${header.slice(7).toUpperCase()}`), true);
  assert.equal(await verifySignature(SECRET, encode('{"ok":false}'), header), false);
  assert.equal(await verifySignature("", body, header), false);
  assert.equal(await verifySignature(SECRET, body, ""), false);
  assert.equal(await verifySignature(SECRET, body, "sha256=abcd"), false);
});

test("keeps a failed run on the default branch", () => {
  assert.equal(ignoreReason(payload()), "");
  assert.equal(ignoreReason(payload({ conclusion: "timed_out" })), "");
  assert.equal(ignoreReason(payload({ conclusion: "startup_failure" })), "");
  assert.equal(
    ignoreReason(payload({ head_branch: "trunk" }, { default_branch: "trunk" })),
    "",
  );
});

test("drops other runs", () => {
  assert.equal(ignoreReason(payload({ conclusion: "success" })), "conclusion");
  assert.equal(ignoreReason(payload({ conclusion: "cancelled" })), "conclusion");
  assert.equal(ignoreReason({ ...payload(), action: "in_progress" }), "action");
  assert.equal(ignoreReason(payload({ event: "pull_request", head_branch: "main" })), "pull_request");
  assert.equal(ignoreReason(payload({ head_branch: "feature" })), "branch");
  assert.equal(ignoreReason(payload({ head_branch: "main" }, { default_branch: "trunk" })), "branch");
  assert.equal(ignoreReason(payload({}, { default_branch: "" })), "branch");
  assert.equal(ignoreReason(null), "body");
});

test("mail names the run and drops a non-github link", () => {
  const message = messageFor(payload({ name: "Test\nBcc: injected", html_url: "https://evil.example/phish" }), env());
  assert.equal(message.to, "owner@example.com");
  assert.equal(message.from, "ci@siutindei.com");
  assert.equal(message.subject.includes("\n"), false);
  assert.equal(message.subject, "failure: lx-software-ltd/example Test Bcc: injected");
  assert.equal(message.text.includes("evil.example"), false);
  assert.match(message.text, /Actor: octocat/);
  assert.match(message.text, /Commit: 0123456789abcdef0123456789abcdef01234567/);
  assert.equal(message.text.includes(SECRET), false);
});

test("keeps a github run link", () => {
  const message = messageFor(payload(), env());
  assert.match(message.text, /Run: https:\/\/github.com\/lx-software-ltd\/example\/actions\/runs\/15/);
});

test("unsigned and wrong events do not send", async () => {
  let calls = 0;
  const send = () => {
    calls += 1;
  };
  const body = JSON.stringify(payload());
  const unsigned = new Request("https://workflow-failure-mail.example.workers.dev/", {
    method: "POST",
    body,
    headers: { "x-github-event": "workflow_run", "x-hub-signature-256": "sha256=" + "ab".repeat(32) },
  });
  const denied = await handle(unsigned, env(), send);
  assert.equal(denied.status, 401);
  const ping = await handle(await post(body, { "x-github-event": "ping" }), env(), send);
  assert.equal(ping.status, 200);
  assert.deepEqual(await ping.json(), { ignored: "event" });
  const spaced = '{"action": "completed"}';
  const ignored = await handle(await post(spaced, {}), env(), send);
  assert.equal(ignored.status, 200);
  assert.equal((await ignored.json()).ignored, "run");
  assert.equal(calls, 0);
});

test("a matching run sends one plain text message", async () => {
  const sent = [];
  const response = await handle(await post(JSON.stringify(payload()), {}), env(), async (message) => {
    sent.push(message);
    return { messageId: "m1" };
  });
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), { sent: true });
  assert.equal(sent.length, 1);
  assert.equal(sent[0].to, "owner@example.com");
  assert.equal(sent[0].from, "ci@siutindei.com");
  assert.equal(sent[0].text.includes(SECRET), false);
});

test("a pull request on main does not send", async () => {
  let calls = 0;
  const body = JSON.stringify(payload({ event: "pull_request", head_branch: "main" }));
  const response = await handle(await post(body, {}), env(), () => {
    calls += 1;
  });
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), { ignored: "pull_request" });
  assert.equal(calls, 0);
});

test("refuses a sender outside siutindei.com", async () => {
  let calls = 0;
  const response = await handle(
    await post(JSON.stringify(payload()), {}),
    env({ MAIL_FROM: "ci@example.com" }),
    () => {
      calls += 1;
    },
  );
  assert.equal(response.status, 500);
  assert.equal(calls, 0);
});

test("a failed send is a bad gateway and hides the recipient", async () => {
  const response = await handle(await post(JSON.stringify(payload()), {}), env(), () => {
    const error = new Error("denied owner@example.com");
    error.code = "E_RECIPIENT_NOT_ALLOWED";
    throw error;
  });
  assert.equal(response.status, 502);
  const text = await response.text();
  assert.equal(text.includes("owner@example.com"), false);
  assert.equal(text.includes("E_RECIPIENT_NOT_ALLOWED"), false);
  assert.deepEqual(JSON.parse(text), { error: "send" });
});

test("an oversized body is refused before send", async () => {
  let calls = 0;
  const response = await handle(await post(new Uint8Array(MAX_BODY_BYTES + 1), {}), env(), () => {
    calls += 1;
  });
  assert.equal(response.status, 413);
  assert.equal(calls, 0);
});

test("the default fetch uses the email binding", async () => {
  const sent = [];
  const request = await post(JSON.stringify(payload()), {});
  const response = await worker.fetch(request, {
    ...env(),
    EMAIL: {
      send: async (message) => {
        sent.push(message);
        return { messageId: "m2" };
      },
    },
  });
  assert.equal(response.status, 200);
  assert.equal(sent.length, 1);
});
