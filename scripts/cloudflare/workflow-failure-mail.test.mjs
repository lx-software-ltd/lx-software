import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import worker, {
  MAX_BODY_BYTES,
  handle,
  ignoreReason,
  messageFor,
  outcome,
  renderNotice,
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
      workflow_id: 42,
      head_repository: { id: 7, full_name: "lx-software-ltd/example" },
      ...runOverrides,
    },
    repository: {
      id: 7,
      full_name: "lx-software-ltd/example",
      default_branch: "main",
      ...repoOverrides,
    },
  };
}

function memory() {
  const store = new Map();
  return {
    async get(key) {
      return store.has(key) ? store.get(key) : null;
    },
    async put(key, value) {
      store.set(key, value);
    },
  };
}

function env(overrides = {}) {
  return {
    WEBHOOK_SECRET: SECRET,
    MAIL_FROM: "ci@lx-software.com",
    MAIL_TO: "owner@example.com",
    STATE: memory(),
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

test("keeps a failed run on the default branch of the same repository", () => {
  assert.equal(outcome(payload()), "");
  assert.equal(outcome(payload({ conclusion: "timed_out" })), "");
  assert.equal(outcome(payload({ conclusion: "startup_failure" })), "");
  assert.equal(outcome(payload({ head_branch: "trunk" }, { default_branch: "trunk" })), "");
});

test("drops other runs", () => {
  assert.equal(outcome(payload({ conclusion: "success" })), "success");
  assert.equal(outcome(payload({ conclusion: "cancelled" })), "conclusion");
  assert.equal(ignoreReason({ ...payload(), action: "in_progress" }), "action");
  assert.equal(ignoreReason(payload({ event: "pull_request", head_branch: "main" })), "pull_request");
  assert.equal(outcome(payload({ head_repository: { id: 9, full_name: "fork/example" } })), "repository");
  assert.equal(outcome(payload({ head_repository: null })), "repository");
  assert.equal(ignoreReason(payload({ head_branch: "feature" })), "branch");
  assert.equal(ignoreReason(payload({ head_branch: "main" }, { default_branch: "trunk" })), "branch");
  assert.equal(ignoreReason(payload({}, { default_branch: "" })), "branch");
  assert.equal(ignoreReason(null), "body");
});

test("mail names the run and drops a non-github link", () => {
  const message = messageFor(payload({ name: "Test\nBcc: injected", html_url: "https://evil.example/phish" }), env());
  assert.equal(message.to, "owner@example.com");
  assert.deepEqual(message.from, { email: "ci@lx-software.com", name: "LX Software CI" });
  assert.equal(message.subject.includes("\n"), false);
  assert.equal(message.subject, "[LX Software] CI: Test Bcc: injected failed in lx-software-ltd/example");
  assert.equal(message.headers["Auto-Submitted"], "auto-generated");
  assert.match(message.headers["X-LX-Mail"], /^lx\.ci\.workflow-failed;/);
  assert.match(message.html, /Test Bcc: injected failed on the default branch\./);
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
  assert.deepEqual(sent[0].from, { email: "ci@lx-software.com", name: "LX Software CI" });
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

test("refuses a sender outside lx-software.com", async () => {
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

test("a repeated failure sends once and a success sends a recovery", async () => {
  const sent = [];
  const box = env();
  const send = async (message) => {
    sent.push(message.subject);
  };
  const failure = JSON.stringify(payload());
  const again = await handle(await post(failure, {}), box, send);
  const repeat = await handle(await post(failure, {}), box, send);
  const other = await handle(await post(JSON.stringify(payload({ workflow_id: 43 })), {}), box, send);
  const recovered = await handle(await post(JSON.stringify(payload({ conclusion: "success" })), {}), box, send);
  const quiet = await handle(await post(JSON.stringify(payload({ conclusion: "success" })), {}), box, send);
  assert.equal(again.status, 200);
  assert.deepEqual(await repeat.json(), { ignored: "repeat" });
  assert.equal(other.status, 200);
  assert.deepEqual(await recovered.json(), { sent: true });
  assert.deepEqual(await quiet.json(), { ignored: "ok" });
  assert.deepEqual(sent, [
    "[LX Software] CI: Test failed in lx-software-ltd/example",
    "[LX Software] CI: Test failed in lx-software-ltd/example",
    "[LX Software] CI: Test recovered in lx-software-ltd/example",
  ]);
});

test("a failed send leaves the workflow eligible to mail again", async () => {
  const box = env();
  const failing = await handle(await post(JSON.stringify(payload()), {}), box, () => {
    throw new Error("rejected");
  });
  assert.equal(failing.status, 502);
  const sent = [];
  const retry = await handle(await post(JSON.stringify(payload()), {}), box, async (message) => {
    sent.push(message.subject);
  });
  assert.equal(retry.status, 200);
  assert.deepEqual(sent, ["[LX Software] CI: Test failed in lx-software-ltd/example"]);
});

test("a fork run does not send or record state", async () => {
  let calls = 0;
  const box = env();
  const body = JSON.stringify(payload({ head_repository: { id: 9, full_name: "fork/example" } }));
  const response = await handle(await post(body, {}), box, () => {
    calls += 1;
  });
  assert.deepEqual(await response.json(), { ignored: "repository" });
  assert.equal(calls, 0);
  assert.equal(await box.STATE.get("lx-software-ltd/example/42"), null);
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

test("a live notice does not invent a message id", () => {
  const message = messageFor(payload(), env());
  assert.equal(message.headers["X-LX-Mail"].includes("id="), false);
  assert.equal(message.headers["X-LX-Mail"].includes("@"), false);
  assert.equal(message.headers["Auto-Submitted"], "auto-generated");
});

test("the notice matches the kit fixture", () => {
  const fixture = JSON.parse(readFileSync(new URL("./ci-notice-fixture.json", import.meta.url), "utf8"));
  for (const row of fixture.cases) {
    assert.deepEqual(renderNotice(row.input), row.output);
  }
});
