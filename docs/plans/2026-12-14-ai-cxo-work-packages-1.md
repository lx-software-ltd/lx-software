# Plan: AI CxO work packages, phases 0 to 3

**Status**: Draft. Part of the [AI CxO programme](2026-12-14-ai-cxo-programme.md).
**Zone**: This document is green. Each package states its own zone. Nothing here is approval to write a red path.

Foundations, lift, tenancy and cutover. Phases 4 to 7 are in
[`2026-12-14-ai-cxo-work-packages-2.md`](2026-12-14-ai-cxo-work-packages-2.md).

## How to use a package

- One package is one pull request, unless it says otherwise.
- **Zone** is the proposed `ai-cxo` zone, or the `lx-software` zone where
  the repository is `lx-software`. Red: list the paths in chat and wait for
  the owner's yes. Yellow: write a short plan from the template first, and
  the tests before the code. Green: implement and verify.
- **Owner** marks a step only the owner can take.
- **Depends on** lists packages that must be merged first.
- Every package also meets the standing bar below. It is not repeated in
  each one.

Standing bar for `ai-cxo`:

1. The carried Python tests pass. From T12 on, the core job passes with no
   extension pack on the path.
2. `npm run lint`, `npm test` and `npm run build` pass in every app the
   package touches, and in `backend/infrastructure` when CDK changes.
3. The pre-commit hooks pass, including the personal-data check and the
   file-length check.
4. `docs/architecture/` describes what was built, in the same pull
   request.
5. No secret, key or real personal detail is committed. Tests use invented
   people and `example.com`.
6. The pull request states what was run and what it showed.

Paths: until C6 the engine is at `backend/lambda/admin/` and the console
at `apps/admin_web/`. "Engine directory" below means the former.

---

## Phase 0, foundations

### F1. Record the owner's decisions

- **Repository**: `ai-cxo`. **Zone**: green. **Depends on**: nothing.
- **Goal**: One file that later packages cite, so that no package guesses.
- **Files**: `docs/decisions.md`.
- **Steps**:
  1. Copy decisions D1 to D10, the answers already recorded in section 4
     of the programme document, and the open questions.
  2. Write the owner's answer beside each, with the date. Where there is
     no answer, write the default and mark it "default, not confirmed".
  3. Add the working figures: target board count, product domain, region.
- **Done when**: Every decision has an answer or a marked default.
- **Rollback**: None needed.

### F2. Repository bootstrap

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: F1.
- **Goal**: A repository an agent can work in safely, with the same guard
  rails as `lx-software`.
- **Files**: `AGENTS.md`, `.cursor/rules/*.mdc`, `.cursor/skills/*`,
  `.cursor/hooks.json`, `.pre-commit-config.yaml`,
  `.github/workflows/ci.yml`, `.github/PULL_REQUEST_TEMPLATE.md`,
  `.github/dependabot.yml`, `docs/architecture/zones.md`,
  `docs/plans/_template.md`, `docs/plans/README.md`, `README.md`,
  `LICENSE`, `.gitignore`.
- **Steps**:
  1. **Owner**: the repository is already private, with secret scanning
     on (D2). Replace the Apache-2.0 licence file with a proprietary
     notice. Turn on branch protection for `main` and required checks.
  2. Carry the rules, skills, hooks, pull-request template and pre-commit
     configuration from `lx-software`. Trim what names LinkedIn, finance
     or the public site there. Pin `lx-software-ltd/actions` at the same
     commit `lx-software` uses (`9d9c8edff267f7386e01f311b9f6fb4fa987a708`
     at the time of writing). Pre-commit hooks from that repository:
     `check-pii`, `validate-agent-rules`, `check-file-length`,
     `check-test-focus`. Do not copy those hook implementations into
     `ai-cxo`.
  3. Write `zones.md` from section 12 of the architecture document. State
     that every path is red until the owner accepts the map.
  4. Write `AGENTS.md`: bootstrap, zones, services, evidence, hooks. Same
     shape as the one in `lx-software`.
  5. Copy this plan set into `docs/plans/`. From here on the copy in
     `ai-cxo` is the working copy. The copy in `lx-software` is history.
  6. CI: workflows call composites from `lx-software-ltd/actions` at that
     pin. Do not rewrite them. Use at least: `setup-node`, `setup-python`,
     `aws-oidc`, `cdk-bootstrap-check`, `cdk-diff`, `cdk-deploy`,
     `s3-cloudfront-deploy`, `cfn-stack-outputs`, `require-jobs`,
     `workflow-conformance`, `gitleaks`, `ruff` via the carried local
     hook, `semgrep`, `bandit`, `pip-audit`, `npm-audit`,
     `dependency-submission`, `sync-labels`, `verify-rulesets`,
     `playwright-install`, `mail-preview`. Skip Flutter, iOS, Android and
     App Store actions. Dependabot watches `lx-software-ltd/actions/*` as
     in `lx-software`. Jobs pass on an empty tree and pick up code as it
     lands.
- **Tests**: The hooks deny the same commands as in `lx-software`: force
  push, push to `main`, hard reset, `cdk deploy`, `cdk destroy`, AWS
  deletes. `validate-agent-rules` passes.
- **Done when**: CI is green on a pull request that changes only a
  document.
- **Rollback**: Revert the commit.

### F3. Deploy roles in the existing account, tagged stacks

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: F2.
- **Goal**: CI can deploy an empty stack to staging in the existing
  `lx-software` AWS account, using the existing CDK bootstrap.
- **Files**: `backend/infrastructure/` (`bin/`, `lib/foundation-stack.ts`,
  `lib/deploy-role.ts`, `lib/deploy-role-stack.ts`, `cdk.json`,
  `package.json`, `package-lock.json`, `test/`),
  `.github/workflows/deploy-backend.yml`, `docs/deployment/accounts.md`.
  There are no `deploy-staging.yml` or `deploy-prod.yml` files. Workflow
  conformance rejects a workflow that is not a shared template.
- **Steps**:
  1. **Owner**: set the GitHub variable `AWS_REGION` (working choice
     `us-east-1`) on `ai-cxo`, and confirm `AWS_ACCOUNT_ID` and the
     bootstrap qualifier match `lx-software`. Do not create an account.
     Do not run `cdk bootstrap`. Confirm both tag keys are cost-allocation
     tags in Billing: `Organization` and `Project`.
  2. CDK app with one foundation stack per environment, plus
     `runcxo-staging-deploy-role`. Stack names `runcxo-<env>-*`. Reuse the
     existing GitHub OIDC provider and bootstrap asset roles.
     `RunCxoGitHubActionsRole` calls CloudFormation on `runcxo-*` stacks
     and passes only `RunCxoCloudFormationExecutionRole`. It does not
     assume the bootstrap deploy role. The execution role's permissions
     boundary denies every other stack.
  3. Tag every stack from `bin/app.ts` the way `lx-software` does:
     `cdk.Tags.of(app)` for `Organization = LX Software`,
     `Project = Run CXO`, `Repository = ai-cxo`, `ManagedBy = CDK`, and
     `Environment`; then `tagStack` for `Component` and `Stack`. The two
     required tags are `Organization` and `Project`. Values are exact,
     including the space in `LX Software` and `CXO` in capitals.
  4. Deploy through the shared `deploy-backend.yml` template. A push to
     `main` deploys the staging alias. Production is `workflow_dispatch`
     and `cdk-prepare.sh` refuses it unless `deploy_confirm` is `prod`.
     Required reviewers are not available on this private repository.
     Region from `vars.AWS_REGION`. Each job uses `aws-oidc`,
     `cdk-bootstrap-check` and `cdk-deploy` from `lx-software-ltd/actions`.
     Site and console deploys use `s3-cloudfront-deploy`.
  5. Jest guards carried from `lx-software`: no wildcard actions on
     wildcard resources, every table has point-in-time recovery and
     deletion protection, every secret parameter uses `noEcho`. Plus: a
     synth test fails if any resource that accepts tags is missing
     `Organization = LX Software` or `Project = Run CXO`. Untaggable
     types are allow-listed with a reason.
- **Tests**: `npm test` in `backend/infrastructure`. `cdk synth` in CI.
  The tag test on the foundation stack.
- **Done when**: The staging workflow deploys the foundation stack from
  CI, Cost Explorer can filter `Project = Run CXO`, and a second run
  reports no changes.
- **Rollback**: Destroy the `runcxo-*` stacks by hand (**Owner**). Do
  not touch `lxsoftware-*` stacks.

### F4. Domain, DNS, certificates and SES

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: F3.
- **Goal**: The product's names resolve and its mail is trusted.
- **Files**: `backend/infrastructure/lib/edge-stack.ts`,
  `lib/mail-stack.ts`, `docs/deployment/mail.md`.
- **Steps**:
  1. **Owner**: the domain is `runcxo.com`, already registered at
     Cloudflare (D5). Keep Cloudflare as DNS until this package creates
     the Route 53 hosted zone, then either delegate the nameservers or
     CNAME the hosts. Do not change nameservers before the zone exists.
  2. Certificates for `www`, `app`, `demo`, `api`, `ops`.
  3. SES in this account, not a new mail stack. Add identities for
     `runcxo.com` and `boards.runcxo.com` (DKIM, custom mail-from, MX,
     DMARC to `dmarc@`). Reuse the existing production access, bounce and
     complaint handling, and `mail_kit` send path from `lx-software`. Do
     not send product mail through `lx-software.com` From addresses.
  4. Three configuration sets: product mail, board mail to members, board
     mail to third parties. Each sends bounce and complaint events to a
     queue.
  5. **Owner**: the account already has SES production access. Confirm
     `runcxo.com` is allowed to send. File a new request only if AWS
     asks for an identity review.
- **Tests**: DKIM shows verified. A send from staging to a real mailbox
  the owner controls succeeds and its event reaches the queue.
- **Done when**: DKIM, DMARC and a real send all succeed.
- **Rollback**: Remove the records. No data.

### F5. Stripe sandbox and the integration plan

- **Repository**: `ai-cxo`. **Zone**: green. **Depends on**: F1.
- **Goal**: A written integration plan from Stripe's own planner,
  reconciled with the billing document.
- **Files**: `docs/architecture/billing-integration.md`.
- **Steps**:
  1. **Owner**: create the Stripe account, complete the business details,
     create two sandboxes (staging and CI), and store a restricted key for
     each as a repository secret. No key is pasted into chat.
  2. With the owner's yes to install the Stripe CLI, follow the Stripe
     planning skill and run `stripe tools plan` with the inputs in
     section 1 and section 7 of the billing document.
  3. Record the output. List each difference from the billing document
     and which one wins.
  4. List the webhook events to subscribe to, and the restricted key's
     permissions.
- **Done when**: The document is merged and the billing document in
  `ai-cxo` is edited to match it.
- **Rollback**: None needed.

### F6. Waitlist page

- **Repository**: `ai-cxo`. **Zone**: green for the page, red for the
  stack. **Depends on**: F3, F4.
- **Goal**: The product domain shows one page and collects addresses while
  the rest is built.
- **Files**: `apps/site/` (scaffold copied from `apps/public_www`: Vite,
  pre-render script, content JSON, CSS),
  `backend/infrastructure/lib/site-stack.ts`,
  `lib/control-table.ts`, `lib/public-api.ts`,
  engine directory `saas_public.py`, `saas_control.py`.
- **Steps**:
  1. One pre-rendered page: what the product is, in the copy rules of the
     product-surfaces document, and an email field with a consent line.
  2. Create the control table now, as designed in section 4 of the
     architecture document. It is the real table, used early.
  3. `POST /v1/public/waitlist`: validates the address, stores
     `WAITLIST#<emailHash>` with the consent time and the source, returns
     the same answer whether or not the address was new.
  4. A hidden field and a rate limit against bots.
  5. Static hosting behind the CDN, with security headers.
- **Tests**: Unit tests for the handler. A build check that the page has
  one `<h1>` and inline CSS. A browser test that submits the form against
  a mock.
- **Done when**: The page is live on `www.<product-domain>` and a
  submitted address appears in the table.
- **Rollback**: Point the domain at a static holding page.

### F7. Measure model cost per feature on tenant zero

- **Repository**: `lx-software`. **Zone**: green. **Depends on**: nothing.
- **Goal**: Prices and credit allowances are set from numbers, not from
  guesses.
- **Files**: `docs/plans/<date>-ai-cxo-cost-baseline.md` (new, in
  `lx-software`, with a row in the plans index).
- **Steps**:
  1. Read 30 days of the board's usage rows. They record cost per call
     with the kind of work. Use the board's existing usage endpoint
     through the partner key if it gives per-kind totals. Otherwise the
     **Owner** runs a read-only export.
  2. Report, as median and 90th percentile: cost of one chat turn, one
     stand-up, one deep dive, one strategy review, one staff task on each
     model tier, one daily review with memo, and one day of duties.
  3. Report cost per day in each global mode the board has run in.
  4. From those, propose credit allowances and prices for the three plans
     that leave the margin the owner wants. State the margin assumed.
- **Done when**: The owner has answered D6 with the report in hand, and
  `contracts/plans.json` can be written.
- **Rollback**: None needed.

---

## Phase 1, lift

### L1. Extraction script and the base tag

- **Repository**: both. **Zone**: green in `ai-cxo`. The tag in
  `lx-software` needs the owner's yes.
- **Depends on**: F2. Recommended first: the neutral modules of section 3
  of the extraction document, landed in `lx-software` as their own yellow
  change.
- **Goal**: The board's files and history are in `ai-cxo`, unchanged.
- **Files**: `tools/extract.sh`, `tools/extract-paths.txt`,
  `tools/manifest.py`, `UPSTREAM_SHA`,
  `docs/architecture/extraction-manifest.md`.
- **Steps**:
  1. Tag `lx-software` `main` as `board-extract-base`.
  2. `tools/extract-paths.txt` lists the kept paths of section 4 of the
     extraction document.
  3. `tools/extract.sh`: fresh clone, `git filter-repo` with that list and
     no renames, then merge into `ai-cxo` with unrelated histories
     allowed.
  4. `tools/manifest.py` writes the manifest: modules by class with line
     counts; the shared modules; every environment variable read; every
     module-level mutable value; every thread pool; every hit for the
     company's name, domain and Hong Kong terms; the test count.
  5. Write `UPSTREAM_SHA`.
- **Tests**: `git log --follow` on `board_store.py` shows upstream
  commits. The manifest's counts match section 2 of the extraction
  document, or the document is corrected.
- **Done when**: The files are on `main` in `ai-cxo`. Nothing is edited
  yet.
- **Rollback**: Revert the merge commit.

### L2. Carry the shared modules

- **Repository**: `ai-cxo`. **Zone**: yellow. **Depends on**: L1.
- **Goal**: Every import in the engine resolves, with nothing carried that
  the board does not use.
- **Files**: `config.py`, `dispatch.py`, the 25 shared modules.
- **Steps**:
  1. Trim `dispatch.py` to the board entries of its two internal maps and
     the board HTTP route.
  2. Trim `config.py` to the settings board modules read.
  3. Carry `finance_store.py` for now, with a header comment that T12
     removes it. `board_finance` and `board_receivables` are its only
     callers and both leave the core in T12.
  4. Delete modules nothing imports. List them in the manifest.
- **Tests**: `python -c "import dispatch"` succeeds. A test imports every
  module in the engine directory.
- **Done when**: No engine module imports a file that is absent.
- **Rollback**: Revert.

### L3. Carry the contracts and the sync scripts

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: L1.
- **Goal**: Shared constants have one source and generated copies, as in
  `lx-software`.
- **Files**: `contracts/*.json`, `scripts/sync-contracts.py`,
  `scripts/check-contracts.py`, the generated files in the engine
  directory, the console and the CDK app.
- **Steps**:
  1. Keep the five contracts of section 2.3 of the extraction document.
     Change no value.
  2. Trim the scripts to the outputs `ai-cxo` has.
  3. Run both scripts. Commit the generated files.
- **Tests**: `python3 scripts/check-contracts.py` passes in CI.
- **Done when**: A change to a contract without a sync fails CI.
- **Rollback**: Revert.

### L4. Carried tests green

- **Repository**: `ai-cxo`. **Zone**: yellow. **Depends on**: L2, L3.
- **Goal**: The parity gate exists.
- **Files**: `scripts/ci/test-python.sh`, `scripts/ci/mypy.sh`,
  `.github/workflows/ci.yml`, test files only where an import path
  changed.
- **Steps**:
  1. Carry the test runner and the type-check script.
  2. Run the suite. Fix only breakage caused by the trim in L2.
  3. Record the test count in the manifest. A test removed because its
     subject was not carried is listed by name.
- **Tests**: The suite itself. Ruff and mypy as configured upstream.
- **Done when**: CI runs the full board suite and it passes. The count is
  within the listed removals of the upstream count.
- **Rollback**: Revert.

### L5. Single-board staging stack

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: L4, F3, F4.
- **Goal**: The unchanged engine runs for one board in the existing account.
  This separates "the lift broke it" from "tenancy broke it".
- **Files**: `backend/infrastructure/lib/board-table.ts`,
  `lib/assets-bucket.ts`, `lib/engine-function.ts`, `lib/api.ts`,
  `lib/auth.ts`, `lib/board-schedules.ts` (carried), `lib/python-lambda.ts`
  (carried), tests.
- **Steps**:
  1. Board table for cell `c1` and a bucket, with the settings of section
     4.1 of the architecture document.
  2. One function, as today: same runtime, memory and timeout, allowed to
     invoke itself.
  3. One greedy route on the board's present base path, behind a Cognito
     authoriser on a pool with no self sign-up and one operator user.
  4. The board's schedules, carried as they are.
  5. Environment: only what the board needs to start. Connectors are left
     unset; the board's config-gap handling reports them. One OpenRouter
     key for staging with a low limit, in Secrets Manager.
  6. The data is an empty board with default settings.
- **Tests**: CDK Jest guards. After deploy, a scripted smoke through the
  API: save a brief, send a chat message and poll for the reply, start a
  stand-up and poll until it has minutes.
- **Done when**: The smoke passes in staging and its output is in the pull
  request.
- **Rollback**: Redeploy the previous revision. Staging holds no real
  data.

### L6. Console lift

- **Repository**: `ai-cxo`. **Zone**: yellow. **Depends on**: L1, L5.
- **Goal**: The board's screens run as an app of their own against
  staging.
- **Files**: `apps/admin_web/src/` (routes, shell, config), deletions of
  non-board pages, `backend/infrastructure/lib/console-stack.ts`.
- **Steps**:
  1. Delete the non-board pages, their routes, their client code and
     their tests. Keep the shell, sign-in, and the board tab.
  2. Make the board tab the home route.
  3. Point configuration at the staging API and pool.
  4. Host the build behind the CDN on `app.<product-domain>` for staging.
- **Tests**: The carried board component tests. `npm run build`.
- **Done when**: The operator signs in to staging and sees every board
  section load.
- **Rollback**: Revert.

### L7. Mock mode and the browser smoke

- **Repository**: `ai-cxo`. **Zone**: yellow. **Depends on**: L6.
- **Goal**: The console can be developed and tested with no backend.
- **Files**: the mock fetch layer and fixtures, `npm run dev:mock`, the
  Playwright configuration and smoke.
- **Steps**:
  1. Keep the board fixtures. Remove fixtures for deleted pages.
  2. Trim the Playwright smoke to the board: open each section, send a
     chat message, open a meeting, approve an item.
- **Tests**: `npm run test:e2e`.
- **Done when**: The smoke passes in CI in mock mode.
- **Rollback**: Revert.

### L8. Upstream sync tool

- **Repository**: `ai-cxo`. **Zone**: green. **Depends on**: L4.
- **Goal**: A fix made in `lx-software` reaches `ai-cxo` with one command.
- **Files**: `tools/sync_upstream.sh`, `docs/runbooks/upstream-sync.md`.
- **Steps**:
  1. Implement step 5 of section 4 of the extraction document.
  2. The runbook says: run it at least weekly and before every phase 2
     package is merged; resolve conflicts in favour of the tenant-aware
     form; never edit `UPSTREAM_SHA` by hand.
  3. A scheduled CI job runs the tool in check mode and opens an issue
     when upstream has moved.
- **Tests**: A dry run against the base tag reports nothing to port. A dry
  run after one upstream board commit produces one patch.
- **Done when**: One real upstream commit has been ported with it.
- **Rollback**: None needed.

---

## Phase 2, tenancy

Order: T1, T2, T3, T5, T6, T4, T7, T8, T9, T10, T11. T12 and T13 can start
after T1 and run beside the rest. T15, T16 and T17 follow T8. T18 follows
T10. T14 grows with every package and is the phase gate.

### T1. Tenant context and fail-closed keys

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: L4.
- **Goal**: The board id is a runtime value. Code without one stops.
- **Files**: `saas_tenant.py` (new), `board_store.py`,
  `board_public_api.py`, `contract_constants.py` (generated),
  `contracts/executive-board.json`, every file that names `BOARD_KEY`,
  the test base class.
- **Steps**:
  1. Write `saas_tenant.py` as in section 5.1 of the extraction document.
  2. `board_pk` reads `saas_tenant.board_id()`.
  3. Replace each of the 52 `BOARD_KEY` references with a context read.
     Remove `boardKey` from the contract and regenerate.
  4. Route the one hand-built key in `board_public_api.py` through
     `board_pk`.
  5. The shared test base binds a default board in `setUp` and resets it
     in `tearDown`, so the carried tests run unchanged.
  6. `AICXO_SINGLE_TENANT_BOARD` binds a default at the two entry points
     for the staging stack only. A CDK test fails if a stack named for
     production sets it.
  7. Delete `event_targets_this_board` and its callers.
- **Tests**: `board_pk` raises `TenantUnbound` when nothing is bound. Two
  different bound boards give two different keys for the same suffix. A
  syntax-tree test fails on any use of the name `BOARD_KEY` and on any
  call to `saas_tenant.bound` outside the two entry modules and tests.
- **Done when**: The carried suite passes with the default bound, and the
  three new tests pass.
- **Rollback**: Revert. No data shape changes.

### T2. Context across threads

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: T1.
- **Goal**: A worker thread sees the same board as the code that started
  it.
- **Files**: `board_meeting.py`, `board_meeting_positions.py`,
  `board_ig_publish.py`, `openrouter_client.py`, `board_deadline.py`.
- **Steps**:
  1. Wrap the submitted function in `bind_context` at the four places of
     section 5.3 of the extraction document.
  2. Add a lint test: every `ThreadPoolExecutor.submit`, `.map` and
     `threading.Thread(target=...)` in the engine directory passes a
     wrapped callable, or is on an allow-list with a reason.
- **Tests**: For each pool, bind board A, run the pooled work with a fake
  that records `saas_tenant.board_id()`, assert it is A. Run two boards
  through the same pool in turn and assert no carry-over.
- **Done when**: The tests pass and the lint test has an empty allow-list
  or a justified one.
- **Rollback**: Revert.

### T3. Board-keyed caches

- **Repository**: `ai-cxo`. **Zone**: yellow. **Depends on**: T1.
- **Goal**: A warm function holds nothing of one board that another could
  read.
- **Files**: `saas_cache.py` (new), and the modules of section 5.4 of the
  extraction document except those T4 replaces.
- **Steps**:
  1. `saas_cache.per_board(ttl_seconds, max_boards)`: a small cache keyed
     by the bound board id, with a size bound.
  2. Move the health and identity caches in `board_mail` and
     `board_outreach`, and the dictionaries in `board_meta_token`, onto
     it.
  3. Inspect each `lru_cache`. Record in the manifest whether it holds
     file data or board data. Key the latter.
  4. Add the audit test: list every module-level name bound to a mutable
     value or to `None` and later assigned; fail on any not on the
     allow-list.
- **Tests**: For each moved cache: fill it as board A, read as board B,
  assert a miss.
- **Done when**: The audit test passes and its allow-list has a reason on
  every line.
- **Rollback**: Revert.

### T4. Credential store

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: T1, F3, and the
  control table from F6.
- **Goal**: Each board's tokens are stored encrypted, read through one
  function, and never held in a module global.
- **Files**: `saas_vault.py` (new), `saas_config.py` (new),
  `openrouter_client.py`, `board_github.py`, `board_meta_token.py`,
  `board_web.py`, `board_stores.py`, `board_research.py`,
  `board_places.py`, `backend/infrastructure/lib/` (key policy, function
  roles).
- **Steps**:
  1. `saas_vault`: `put(connector, secret_fields, public_fields)`,
     `get(connector)`, `status(connector)`, `delete(connector)`. Encrypt
     with the credentials key and the encryption context of section 7 of
     the architecture document. Envelope encryption above 4 KB.
  2. `saas_config.get(name)`: one table that maps each of today's
     environment names to platform config, board settings, connector
     config or connector credentials. Section 5.5 of the extraction
     document.
  3. Replace each module's own key or token loading with the two
     functions. Delete the module-level caches they replace.
  4. Research and Places default to a platform key from Secrets Manager.
  5. Key policy: only the API and worker roles may decrypt.
  6. A test fails on `os.environ` or `os.getenv` in an engine module
     other than `config.py` and `saas_config.py`.
  7. **Verify** the OpenRouter provisioning API: per-key limit, reset
     period, keys per account. Record the answer. If keys per account are
     capped below the design ceiling, record the fallback.
- **Tests**: Round trip. A ciphertext moved to another board's row fails
  to decrypt. `get` as board B never returns board A's value. The API
  never returns a secret field. Decryption is cached and the cache
  expires.
- **Done when**: Staging runs with its OpenRouter key in the vault and no
  board credential in the function's environment.
- **Rollback**: Revert the code. Vault rows are additive.

### T5. Time zone, currency and locale per board

- **Repository**: `ai-cxo`. **Zone**: yellow. **Depends on**: T1.
- **Goal**: Nothing in the core assumes Hong Kong time or dollars.
- **Files**: `board_time.py` (new), `board_hk.py`, `board_duties.py`,
  `board_store.py` (settings), console formatting helpers.
- **Steps**:
  1. `board_time` with the helpers of section 6.1 of the extraction
     document, reading the zone from the bound board through `zoneinfo`.
  2. `board_hk`'s time functions forward to `board_time`. Their names
     stay until C6.
  3. Cron in duties is matched in the board's zone.
  4. Settings accept the zone-neutral names and still read the old ones.
  5. A money helper formats with the board's currency.
  6. The console reads zone and currency from one place, fed by settings
     now and by the manifest after T8.
- **Tests**: The carried suite with zone `Asia/Hong_Kong`. A second run of
  the time-sensitive tests with `America/New_York` and `Europe/London`,
  including a daylight-saving change, for: quiet hours, "today", the duty
  cron, the stand-up slot, the daily budget day.
- **Done when**: Both runs pass.
- **Rollback**: Revert.

### T6. Board-scoped storage keys

- **Repository**: `ai-cxo`. **Zone**: yellow. **Depends on**: T1.
- **Goal**: Every object and every index row sits under its board.
- **Files**: `saas_objects.py` (new), `assets.py`, `board_staff_blobs.py`,
  `board_content.py`, `board_meta_media.py`, `board_mail.py`,
  `openrouter_usage.py`.
- **Steps**:
  1. `saas_objects.key(*parts)` returns `boards/<boardId>/…`. No caller
     builds a key by hand.
  2. Presigned URLs are created by `saas_objects.presign_get` and
     `presign_put` only.
  3. The asset index partition becomes `BOARD#<boardId>#assets`.
  4. Model usage rows move under the board.
- **Tests**: An object written as board A cannot be signed or read as
  board B. A search for string literals starting `board/` in the engine
  directory finds none.
- **Done when**: The tests pass and the staging smoke still passes.
- **Rollback**: Revert. Staging data is disposable.

### T7. Control-plane table, board directory, provisioning

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: T4.
- **Goal**: A board can be created by writing rows.
- **Files**: `saas_control.py`, `saas_provision.py` (new),
  `tools/board_admin.py`, CDK for the audit table.
- **Steps**:
  1. Typed readers and writers for the items of section 4.2 of the
     architecture document. No other module writes control rows.
  2. `saas_provision.create_board` as the saga of section 9 of the billing
     document, without the billing parts.
  3. `saas_tenant.load(board_id)` builds a `BoardCtx` from the directory
     row, cached for 60 seconds.
  4. `tools/board_admin.py`: create an organisation, create a board, list,
     pause, resume. For staging and for the operator until H5.
  5. The audit table and `saas_audit.write`.
- **Tests**: Provisioning is idempotent at every step: kill it after each
  step in turn, run again, assert one board and no duplicate rows. Two
  boards created back to back have disjoint keys.
- **Done when**: Two boards exist in staging, created by the tool.
- **Rollback**: Delete the rows with the tool.

### T8. Front door, membership and roles

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: T7.
- **Goal**: One HTTP entry point that knows who is asking and for which
  board.
- **Files**: `saas_router.py`, `saas_authz.py` (new), `board_routes.py`
  (base path), `backend/infrastructure/lib/api.ts`, console `paths.ts`,
  the fetch wrapper, routes.
- **Steps**:
  1. The four greedy routes of section 6.1 of the architecture document.
  2. `saas_router.handler`: the check order of section 6.2.
  3. `saas_authz`: the role table of section 6.3 as data. Each route class
     names the capability it needs.
  4. `GET /v1/app/me`, `GET /v1/app/orgs`, `GET …/boards`,
     `GET /v1/app/boards/{id}/manifest`.
  5. `BOARD_BASE_PATH` becomes `/board`.
  6. Console: route `/b/:boardId/:section`; path helpers read the board id
     from context; the query cache is keyed by board; a board switcher.
  7. The CDN and web firewall in front of the API.
- **Tests**: For every role and every route class: allowed or refused as
  the table says. A member of organisation A gets 404 for a board of
  organisation B. A removed member loses access within the cache time. In
  the console, switching board never renders the previous board's data.
- **Done when**: One operator user who belongs to two organisations works
  in both staging boards from one browser.
- **Rollback**: Redeploy the previous revision.

### T9. Job queues in place of self-invocation

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: T7.
- **Goal**: Background work is queued, bounded and retried safely.
- **Files**: `saas_jobs.py` (new), `board_async.py`,
  `backend/infrastructure/lib/queues.ts`, function roles.
- **Steps**:
  1. Five queues and their dead-letter queues, as section 5.2 of the
     architecture document. **Verify** fair queues in the region.
  2. `saas_jobs.enqueue` and `saas_jobs.handler` with the envelope of
     section 5.3.
  3. `board_async.invoke_async` and `try_invoke_event` forward to
     `enqueue`. The inline fallback stays for tests.
  4. Go through every job in the table of section 5.7 of the extraction
     document. For each, write down what makes a second delivery
     harmless. Where nothing does, add a claim.
  5. Remove the function's permission to invoke itself.
- **Tests**: Each job delivered twice has the effect of once. A job with
  no board id is rejected. A job for a suspended board is dropped and
  logged. A handler that raises leaves the message for redelivery and
  reaches the dead-letter queue after three receives.
- **Done when**: Staging runs a full stand-up and a staff task through
  the queues, and no function invokes itself.
- **Rollback**: Redeploy the previous revision, which still self-invokes.

### T10. Split the Lambda

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: T8, T9.
- **Goal**: Each kind of work has its own timeout, memory, role and
  concurrency limit.
- **Files**: `backend/infrastructure/lib/functions.ts`, entry modules.
- **Steps**:
  1. The functions of section 5.1 of the architecture document, all from
     one bundle.
  2. Least-privilege roles: the hooks and dispatcher functions cannot
     decrypt credentials or read the board table.
  3. `MaximumConcurrency` on each event source mapping.
  4. Delete `dispatch.py`.
- **Tests**: CDK tests assert each role's permissions and each limit.
- **Done when**: Staging runs on the split functions and the smoke
  passes.
- **Rollback**: Redeploy the previous revision.

### T11. Due index and dispatcher

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: T9.
- **Goal**: Schedules are rows. No AWS resource exists per board.
- **Files**: `saas_due.py` (new), `board_duties.py` (`next_scheduled`),
  `saas_provision.py`, CDK (one rule, the dispatcher function; delete
  `board-schedules.ts`).
- **Steps**:
  1. `next_scheduled(expr, after, tz)` beside the existing cron parser.
  2. Schedule rows and due rows as section 5.4 of the architecture
     document. Provisioning writes them.
  3. The dispatcher: query each shard, enqueue, reschedule in one
     transaction.
  4. Slot claims in each scheduled handler.
  5. The per-board offset for unattended jobs.
  6. Remove the per-board schedules from CDK.
- **Tests**: A schedule in three zones fires at the right local minute
  across a daylight-saving change. A dispatcher crash between send and
  reschedule causes one run, not two. A disabled schedule has no due row.
  10,000 due rows in one minute are drained within the dispatcher's
  timeout or carried to the next minute with nothing lost.
- **Done when**: Both staging boards hold their stand-ups at different
  local times, and the account has no schedule resource per board.
- **Rollback**: Redeploy the previous revision with its schedules.

### T12. Extension seam and the Siu Tin Dei pack

- **Repository**: `ai-cxo`. **Zone**: yellow, with `board_code.py` red.
  **Depends on**: T1. Several pull requests, in the order of section 7.3
  of the extraction document.
- **Goal**: The core runs with no class C module present. Tenant zero
  loses nothing.
- **Files**: `saas_ext.py` (new), `ext/siutindei/` (new, with
  `manifest.json`), the class C modules (moved), each core module that
  references one, `board-tools.json`, `board-staff.json`, the test jobs.
- **Steps**:
  1. `saas_ext` with the hooks of section 7.1.
  2. For each group in section 7.3: move the modules into the pack,
     register their hooks, replace each core reference with a registry
     call.
  3. Move the pack's tools, seats and duties out of the two contracts
     into the pack's manifest.
  4. Remove `finance_store.py`. The pack's finance tools call the
     `lx-software` partner API for the books.
  5. Two test jobs: core with no pack on the path, and core plus pack.
  6. The console reads pack sections from the manifest.
- **Tests**: A test imports every core and connector module with the pack
  directory absent. With the pack present and listed on the board, every
  carried class C test passes. With the pack present and not listed, its
  tools, routes and sections do not exist for that board.
- **Done when**: Both jobs pass. A grep for class C module names in the
  core finds none.
- **Rollback**: Each pull request reverts on its own.

### T13. Generic personas, seats and defaults

- **Repository**: `ai-cxo`. **Zone**: red (contracts). **Depends on**:
  T12.
- **Goal**: A new board knows nothing about tenant zero.
- **Files**: `contracts/executive-board.json`, `board-tools.json`,
  `board-staff.json`, `board_personas.py`, `board_store.py` (defaults),
  `saas_provision.py`, `mail_kit/`, prompt text across the engine.
- **Steps**:
  1. Persona vision, mission and mandate become templates with the fields
     of section 6.4 of the extraction document. Check whether the charter
     fields are already stored per board; if so, provisioning fills them.
  2. Tool descriptions lose the company's name.
  3. The general seat list and duties.
  4. Work through the manifest's list of hits for the company's name,
     domain and Hong Kong terms. Each becomes a setting, a template
     field, a pack value, or is deleted.
  5. One product brand in the mail kit.
  6. A migration helper writes tenant zero's present persona text and
     defaults into its settings, for use in C1.
- **Tests**: A test renders every prompt and every mail for a fresh board
  of a fictional company and asserts that none contains the company's
  name, its domain, or "Hong Kong". The carried tests pass for a board
  given tenant zero's settings.
- **Done when**: Both pass.
- **Rollback**: Revert.

### T14. Isolation test suite

- **Repository**: `ai-cxo`. **Zone**: yellow. **Depends on**: T1. Grows
  with every package. Gate for the phase.
- **Goal**: Proof, repeated on every pull request, that two boards cannot
  see each other.
- **Files**: `test_isolation_*.py`, console tests, a staging script.
- **Steps**:
  1. Fixtures for board A and board B, each with a marker string planted
     in its brief, a chat, a task, a mail, an object and a credential.
  2. Run every job type and every route class as A. Assert that no
     prompt, response, log line, object key or table write contains B's
     marker or B's id.
  3. Interleave: A and B jobs alternating in one process, with warm
     caches.
  4. The fuzz: for every route, replace the board id with B's while
     authenticated as a member of A only. Expect 404.
  5. A staging script does steps 2 and 4 against deployed code.
- **Tests**: The suite.
- **Done when**: The suite passes in CI and in staging, and it is a
  required check.
- **Rollback**: None. It is tests.

### T15. Partner keys per board

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: T8.
- **Goal**: An agent can work a board through a key, as the founder's
  agent does today.
- **Files**: the authoriser function (carried), `board_public_api.py`,
  `contracts/api-scopes.json`, the key routes and screen.
- **Steps**:
  1. Keys in the control table, per board, with the renamed scopes.
  2. The authoriser returns the board id and scopes. `saas_router` binds
     the board from the key, not from the path, and refuses a path that
     names another board.
  3. The owner-only list is unchanged.
- **Tests**: A key for A on B's path is refused. Each scope allows and
  refuses what it does today.
- **Done when**: The staging smoke passes with a key in place of a user.
- **Rollback**: Revert.

### T16. Inbound mail routing

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: T8, F4.
- **Goal**: Mail to a board's address reaches that board only.
- **Files**: `saas_mail_in.py` (new), `board_mail.py`, CDK (receipt rule,
  bucket, function).
- **Steps**:
  1. One receipt rule for `boards.<product-domain>` to a bucket.
  2. The function reads the recipient's local part, looks up
     `INBOUND#<localPart>`, binds the board, stores the raw message under
     the board's prefix and enqueues ingest.
  3. Unknown recipients are dropped and counted.
  4. Provisioning reserves the address.
- **Tests**: A message to A's address appears in A and not in B. A
  message to both appears once in each. A message to nobody is dropped.
- **Done when**: A real message sent to a staging board appears in its
  Mail section.
- **Rollback**: Disable the rule.

### T17. Webhook routing by board

- **Repository**: `ai-cxo`. **Zone**: yellow. **Depends on**: T8, T9.
- **Goal**: Calls from outside find their board without trusting the
  caller.
- **Files**: `saas_hooks.py` (new), `board_meta.py`, `board_outreach.py`,
  `board_newsletter.py`.
- **Steps**:
  1. Meta: verify the signature with the platform's app secret, read the
     page or phone id from the payload, look up `EXT#…`, enqueue for that
     board.
  2. Signed links (unsubscribe, confirm, approve): the board id is inside
     the signed payload. A link is honoured only for that board.
  3. The Stripe hook is added in B7.
- **Tests**: A payload for an unknown page is acknowledged and dropped. A
  link signed for A is refused for B.
- **Done when**: The tests pass.
- **Rollback**: Revert.

### T18. Logs, metrics and alarms per board

- **Repository**: `ai-cxo`. **Zone**: red (CDK). **Depends on**: T10.
- **Goal**: The operator can see what any board did and be told when
  something is wrong.
- **Files**: `http_common.py` (`_log_event`), `saas_metrics.py` (new),
  CDK alarms and a dashboard, `docs/runbooks/`.
- **Steps**:
  1. Every log line carries board, organisation, job and trace ids from
     the context.
  2. Metrics and alarms of section 14 of the architecture document.
  3. Runbooks: dead-letter queue, dispatcher lag, a board stuck in
     provisioning, a failed deploy.
- **Tests**: A log-capture test asserts the fields are present and that
  no credential or message body is logged.
- **Done when**: Each alarm has been made to fire once in staging and its
  runbook followed.
- **Rollback**: Revert.

---

## Phase 3, cutover

### C1. Inventory and copy tool

- **Repository**: `ai-cxo`. **Zone**: yellow for the tool. Running it
  against production is red.
- **Depends on**: T6, T13.
- **Goal**: A repeatable, verifiable copy of tenant zero.
- **Files**: `tools/migrate_tenant_zero.py`,
  `docs/runbooks/tenant-zero-cutover.md`.
- **Steps**:
  1. `inventory`, `copy`, `verify` and `reverse` commands, as section 10
     of the extraction document.
  2. Read access to the source account through a role the **Owner**
     creates for the purpose, read-only, removed after C5. The source is
     in `ap-southeast-1` and the destination in the US region, so the tool
     takes a region for each side.
  3. The runbook is section 10.4, with a named undo for each step.
- **Tests**: Against fixture tables: counts match, the known rewrites are
  applied and nothing else changes, a second run copies nothing, `reverse`
  restores the source shape.
- **Done when**: The tool passes on fixtures.
- **Rollback**: None needed.

### C2. Rehearsal in staging

- **Repository**: `ai-cxo`. **Zone**: yellow. **Depends on**: C1, T14.
- **Goal**: The cutover has been done once where it does not matter.
- **Steps**:
  1. Data location is already confirmed: tenant zero may live in
     `us-east-1` in this account (15 December 2026).
  2. **Owner**: approve a read of production data into staging, or
     provide an export. Staging then holds real data and is treated as
     production for access.
  3. Run inventory, copy and verify.
  4. Run the engine on the copy with every outbound action off: global
     mode read-only, mail to the staging recipient only, no Meta token.
  5. Walk the console. Compare with production as section 10.3.
  6. Rehearse the reverse copy.
  7. Delete the staging copy.
- **Done when**: One rehearsal has no finding. Each finding from earlier
  rehearsals is fixed and listed.
- **Rollback**: Delete the copy.

### C3. Move tenant zero's credentials

- **Repository**: `ai-cxo`. **Zone**: red. **Depends on**: T4, C2.
- **Goal**: Tenant zero's connectors work from `us-east-1` in the existing account.
- **Steps**:
  1. **Owner**: for each of the secrets in section 5.5 of the extraction
     document, enter the value into the production vault through the
     operator tool. No value passes through chat or a pull request.
  2. Where a credential is tied to `ap-southeast-1` (the AWS tools, the
     database client), create its equivalent in `us-east-1` if the
     original is region-bound. Cross-region reads of the product
     database stay in `ap-southeast-1` and take that region explicitly.
  3. Verify each connector with its read-only check.
- **Done when**: Every connector tenant zero uses today reports healthy
  in production `ai-cxo`, with the board still off.
- **Rollback**: Delete the vault rows.

### C4. Cutover

- **Repository**: both. **Zone**: red. **Depends on**: C2, C3.
- **Goal**: Tenant zero runs on `ai-cxo`.
- **Steps**: Section 10.4 of the extraction document, with the owner
  present. The inbound-mail change and the webhook change in `lx-software`
  are red there and need their own yes.
- **Done when**: The one-day watch list in step 6 is complete and the
  owner says so.
- **Rollback**: Section 10.4, before the 14 days end.

### C5. Remove the board from `lx-software`

- **Repository**: `lx-software`. **Zone**: red. **Depends on**: C4 plus 14
  days.
- **Goal**: One copy of the engine.
- **Steps**: Section 11 of the extraction document, seven pull requests in
  order.
- **Tests**: `lx-software`'s own suite, lint and builds. A grep for
  `board_` in `backend/lambda/admin` finds only the neutral modules'
  history.
- **Done when**: Programme done-test 4 holds.
- **Rollback**: Each pull request reverts. The data deletion does not, and
  is last.

### C6. Close the sync window and rename paths

- **Repository**: `ai-cxo`. **Zone**: yellow. **Depends on**: C5.
- **Goal**: The names say what the things are.
- **Steps**:
  1. Delete `tools/sync_upstream.sh` and `UPSTREAM_SHA`.
  2. Rename `backend/lambda/admin` to `backend/lambda/board` and
     `apps/admin_web` to `apps/console`.
  3. Rename the `board_hk` time call sites to `board_time` and delete the
     forwards. Rename `linkedin_reasoning`.
  4. Remove `AICXO_SINGLE_TENANT_BOARD`.
  5. Drop the old settings names after a settings version bump.
- **Tests**: The full suite and both builds.
- **Done when**: No file or symbol in `ai-cxo` is named for `lx-software`'s
  layout.
- **Rollback**: Revert.
