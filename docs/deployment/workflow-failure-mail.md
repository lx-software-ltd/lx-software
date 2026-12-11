# Workflow failure mail

One organisation webhook emails a verified inbox when a workflow run fails on a repository's default branch. It covers every repository, including ones added later. The Worker is `scripts/cloudflare/workflow-failure-mail.mjs`. Publish it with `scripts/cloudflare/publish-workflow-failure-mail.py`.

## What is mailed

A completed run is kept when all of these hold:

- The conclusion is `failure`, `timed_out`, or `startup_failure`.
- The event is not `pull_request`.
- `workflow_run.head_repository` is the same repository.
- `workflow_run.head_branch` equals `repository.default_branch`.

The first such run for a workflow sends one email. Further failures of that workflow send nothing until a `success` on the same branch. That success sends one recovery, and the next failure sends again. The record is a Workers KV key, `repository/workflow id`. A GitHub redelivery after that record was written does not send a second copy. Two deliveries that overlap can both send.

A failure is mailed as `[LX Software] CI: {workflow} failed in {repo}`. A recovery is `[LX Software] CI: {workflow} recovered in {repo}`.

## Before apply

Onboard `lx-software.com` in Email Sending. Onboarding adds records under `cf-bounce.lx-software.com` and leaves the domain MX in place. `apply` refuses to publish while that domain is not enabled for sending. Email Routing stays off on this zone so inbound mail keeps using the existing MX.

The token needs these permissions, under the names in Cloudflare's API token reference:

| Scope | Permission |
| --- | --- |
| Account | Workers Scripts Edit |
| Account | Workers KV Storage Edit |
| Account | Email Routing Addresses Read |
| Account | Email Sending Read |
| Zone `lx-software.com` | Zone Read |

`MAIL_TO` must already be a verified Email Routing destination. `MAIL_FROM` is one address at `lx-software.com`. The message display name is `LX Software CI`. `WEBHOOK_SECRET` is at least 16 characters and contains no spaces. Keep it in a password manager. None of these values go in git.

## Publish

```bash
python3 scripts/cloudflare/publish-workflow-failure-mail.py check
python3 scripts/cloudflare/publish-workflow-failure-mail.py apply
```

The account must already have a workers.dev subdomain. `apply` reads that before it publishes, so a missing subdomain leaves nothing behind. The command prints the worker URL.

In the organisation's Settings, Webhooks, add a webhook:

- Payload URL: the printed URL
- Content type: `application/json`
- Secret: the same `WEBHOOK_SECRET`
- SSL verification: enabled
- Events: Workflow runs only

On your personal notification settings, enable email for GitHub Actions and notify only for failed workflows. That mail has no branch filter. This webhook is the filter.

## Check and probe

`check` reads the Worker. It fails when the bindings are missing, the published script differs from this checkout, workers.dev is off, or preview URLs are on.

`probe` posts a signed failure and a signed recovery to the Worker. Expect one failure notice and one recovery. A 502 means Email Sending rejected the message. The Worker log has the error code, and the response does not.

```bash
python3 scripts/cloudflare/publish-workflow-failure-mail.py probe
```

## A later apply

`apply` always writes `WEBHOOK_SECRET` from the shell. Cloudflare does not show the current value back. A second apply requires `--confirm-secret`. Pass the current secret to keep it, or a new one and then set the organisation webhook to that same value. Until those two match, deliveries return 401.

## Stop

Disable the organisation webhook. That stops the mail. Deleting the Worker and the `workflow-failure-mail` KV namespace afterwards is optional.
