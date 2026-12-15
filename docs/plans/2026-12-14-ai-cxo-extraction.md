# Plan: AI CxO extraction map

**Status**: Draft. Part of the [AI CxO programme](2026-12-14-ai-cxo-programme.md).
**Zone**: This document is green. It describes red and yellow work in two repositories and approves none of it.

What moves out of `lx-software`, how the moved code becomes tenant-aware,
how the existing board becomes tenant zero, and how the board is then
removed from `lx-software`.

All counts were taken on `lx-software` `main` at the time of writing, in
`backend/lambda/admin`. L1 re-runs them against the extraction tag and
commits the result in `ai-cxo` as `docs/architecture/extraction-manifest.md`.

## 1. Principles

1. **Move first, change second.** Phase 1 produces a copy that behaves the
   same for one board. No rename, no refactor, no clean-up in that phase.
2. **Paths stay identical while two copies exist.** `backend/lambda/admin/`
   and `apps/admin_web/` keep their names in `ai-cxo` until the cutover. An
   upstream fix then ports as a plain patch.
3. **No signature changes for tenancy.** The tenant travels in a context
   variable, the way the deadline and the request id already do. 104 call
   sites of `board_pk` stay as they are.
4. **Fail closed.** Code that runs without a bound tenant raises. It does not
   fall back to a default board.
5. **The tests are the parity gate.** About 1,740 board tests move with the
   code and must pass before and after every package in phases 1 and 2.
6. **Tenant zero is a tenant.** Nothing in the core may test for its id.
   What only it needs lives in its extension pack.

## 2. What moves

### 2.1 Board modules

165 modules, about 60,700 lines. Three classes:

| Class | Modules | Lines | Treatment |
| --- | --- | --- | --- |
| A. Core | 67 | about 24,700 | Move. Become tenant-aware |
| B. Connectors | 57 | about 17,600 | Move. Read credentials and config per board |
| C. Siu Tin Dei or Hong Kong | 41 | about 18,400 | Move to the extension pack, or make general. Sections 6 and 7 |

**A. Core.** `board_actions`, `board_asks`, `board_async`,
`board_breakers`, `board_budget`, `board_cache`, `board_calendar`,
`board_calendar_http`, `board_calendar_rules`, `board_calendar_seed`,
`board_chat`, `board_config_gaps`, `board_context`, `board_cycle`,
`board_deadline`, `board_decisions`, `board_delegate`, `board_duties`,
`board_duty_stale`, `board_duty_yield`, `board_factsheet`, `board_founder`,
`board_headline`, `board_holds`, `board_lessons`, `board_meeting`,
`board_meeting_json`, `board_meeting_positions`, `board_meeting_room`,
`board_memo`, `board_minutes`, `board_operators`, `board_personas`,
`board_pii`, `board_policy`, `board_public_api`, `board_ramp`,
`board_review`, `board_review_claims`, `board_review_clip`,
`board_review_expiry`, `board_review_gaps`, `board_review_gate`,
`board_review_mail`, `board_review_sample`, `board_routes`,
`board_scoreboard`, `board_sheet`, `board_staff`, `board_staff_assign`,
`board_staff_blobs`, `board_staff_help`, `board_staff_review`,
`board_staff_review_read`, `board_staff_tick`, `board_staff_tokens`,
`board_store`, `board_strategy`, `board_stuck`, `board_tools`,
`board_tools_board`, `board_tools_calendar`, `board_tools_core`,
`board_tools_staff`, `board_tools_task`, `board_voice`, `board_week`.

**B. Connectors**, by connector:

| Connector | Modules |
| --- | --- |
| AWS and security | `board_aws`, `board_tools_aws`, `board_security`, `board_tools_security`, `board_security_mail` |
| GitHub | `board_github`, `board_github_http`, `board_tools_github` |
| Mail | `board_mail`, `board_tools_mail`, `board_dmarc`, `board_dmarc_gaps`, `board_inbound_ignore`, `board_triage` |
| Meta | `board_meta`, `board_meta_attachments`, `board_meta_backfill`, `board_meta_error`, `board_meta_inbox`, `board_meta_ingest`, `board_meta_media`, `board_meta_metrics`, `board_meta_profile`, `board_meta_store`, `board_meta_token`, `board_meta_triage`, `board_meta_whatsapp`, `board_tools_meta`, `board_ig_publish`, `board_publish_gate`, `board_routes_messages` |
| Research | `board_research`, `board_tools_research`, `board_places` |
| App stores | `board_stores`, `board_tools_stores` |
| Web analytics | `board_web`, `board_web_live`, `board_search`, `board_tools_web` |
| Market intelligence | `board_intel`, `board_intel_notes`, `board_crawl`, `board_tools_intel` |
| Outreach | `board_outreach`, `board_tools_outreach` |
| Content | `board_content`, `board_content_brief`, `board_content_http`, `board_content_insights`, `board_content_pause`, `board_content_remove`, `board_content_render`, `board_tools_content` |
| Newsletter | `board_newsletter`, `board_newsletter_area`, `board_tools_newsletter` |

**C. Siu Tin Dei or Hong Kong**:

| Group | Modules | Destination |
| --- | --- | --- |
| Catalog | `board_catalog`, `board_catalog_bulk`, `board_catalog_candidates`, `board_catalog_discovery`, `board_catalog_evidence`, `board_catalog_focus`, `board_catalog_focus_discovery`, `board_catalog_import`, `board_catalog_pause`, `board_catalog_rows`, `board_tools_catalog`, `board_listings`, `board_progress` | Extension pack |
| Product database | `board_data_api`, `board_product`, `board_tools_product` | Extension pack. A general product tool comes in K8 |
| Finance and receivables | `board_finance`, `board_receivables`, `board_invoice_pdf`, `board_tools_finance` | Extension pack. A general finance tool comes in K7 |
| Prospects | `board_prospects`, `board_prospect_facts`, `board_prospect_identity`, `board_prospect_neighbour`, `board_sequences`, `board_targets` | Extension pack at first. A general prospect model is post-launch |
| Creatives | `board_creative`, `board_creative_kit`, `board_creative_photo`, `board_creative_text`, `board_pictures`, `board_pictures_http` | Extension pack. They draw one brand |
| Hong Kong data | `board_hk`, `board_geocode`, `board_opendata` | Time helpers move to a general module (section 6). The rest goes to the pack |
| Engineering runner | `board_code`, `board_tools_code` | Extension pack until K10. It dispatches workflows in one named repository |
| Other | `board_watch`, `board_phase2`, `board_templates`, `board_letter` | `board_watch` and `board_templates` are made general. `board_phase2` settings fold into core and its one-off upgrade goes to the pack. `board_letter` follows the mail kit's brand work |

The classification is by what a module does today, not by what it could
do. Several class C modules hold a general idea inside a specific
implementation. The plan moves them aside first and brings the idea back
as a general feature later, so that the launch does not wait on it.

### 2.2 Shared modules the board imports

25 modules, about 7,000 lines, outside the `board_` prefix:

| Module | Carry | Note |
| --- | --- | --- |
| `contract_constants` | Regenerated | From the carried contracts |
| `http_common`, `runtime`, `admin_runtime`, `timeutil`, `config`, `ddb_convert`, `wire_format` | Yes | `config` loses the non-board settings |
| `openrouter_client`, `openrouter_message`, `openrouter_usage`, `openrouter_completion`, `openrouter_fallback` | Yes | The key cache and the usage ledger become per board |
| `linkedin_reasoning` | Yes, renamed at C6 | It holds the reasoning policy every board call uses |
| `secret_store` | Yes | Platform secrets only. Board credentials go through `saas_vault` |
| `assets` | Yes | The asset index becomes per board |
| `mail_addresses`, `mail_outbound`, `mail_selftest`, `mail_kit/` | Yes | One product brand replaces four |
| `newsletter_mail`, `outreach_mail`, `leads_mail` | Yes | They wrap board mail in the kit |
| `billing_mail` | To the pack | It is the Siu Tin Dei receivables mail |
| `finance_store` | **Not kept** | 2,400 lines of the owner's own books. `board_finance` and `board_receivables` are its only board callers and both go to the pack. It is carried in phase 1 so the lift changes nothing, and removed in T12. The pack then reaches the books through a partner API call to `lx-software`, not through the table |

Directories: `board_data/` and `test_fixtures/` move. `brand/` (224 KB) and
`fonts/` (22 MB) belong to the Siu Tin Dei creatives and go to the pack.
`requirements.txt` moves with its four pins.

### 2.3 Contracts

| File | Carry | Change |
| --- | --- | --- |
| `contracts/executive-board.json` | Yes | `boardKey` goes. Persona text becomes templates (T13) |
| `contracts/board-tools.json` | Yes | Descriptions lose the company's name (T13). Pack tools move to the pack's manifest (T12) |
| `contracts/board-staff.json` | Yes | Pack seats and duties move to the pack's manifest. Hong Kong lists move with them |
| `contracts/board-timeouts.json` | Yes | Unchanged |
| `contracts/public-api-scopes.json` | Board scopes only | Renamed, see section 6.5 of the architecture document |
| `contracts/openrouter-apps.json` | No | One app, the product. Attribution is per board |
| `scripts/sync-contracts.py`, `scripts/check-contracts.py` | Yes | Outputs trimmed to what `ai-cxo` generates |

### 2.4 Tests

80 board test files, about 1,740 tests, about 42,000 lines, on `unittest`
with the in-repository `FakeTable` and `FakeOpenRouter`. They move
unchanged. Tests of class C modules move with the pack and run in a second
test job, so that the core suite proves the core runs without the pack.

### 2.5 Console

The board screens are about 161 files and 25,400 lines of the admin
console. They sit under one lazy tab, `ExecutiveBoardTab`, inside
`StatementBookPage`. Section 9 covers the lift.

### 2.6 Documents, rules and skills

- `docs/architecture/executive-board.md` moves and becomes the engine
  reference in `ai-cxo`. It is edited as each phase 2 package lands.
- The board plans under `docs/plans/` stay in `lx-software` as history.
  `ai-cxo` links to them by commit.
- `.cursor/rules/board.mdc`, `backend-admin.mdc`, `admin-web.mdc`,
  `infrastructure-cdk.mdc` and `00-repository-core.mdc` are carried and
  trimmed. Skills `verify-change`, `add-board-tool`, `edit-contracts`,
  `cdk-parameter` and `cursor-cloud` are carried.
- The shared repository `lx-software-ltd/actions` is used as it is.
  Pre-commit hooks and GitHub composite actions are consumed from it at
  the pin `lx-software` uses. F2 lists which actions `ai-cxo` calls.
  Nothing from that repository is copied into `ai-cxo`.

## 3. What stays, and what depends on the board

33 modules outside the board import board modules. They decide how the
board can be removed in C5.

| Importer | Imports | What to do in C5 |
| --- | --- | --- |
| `assets`, `finance_routes`, `finance_history_api`, `statement_book_http`, `statement_book_move`, `parse_jobs`, `parse_statement`, `openrouter_usage`, `openrouter_usage_pull`, `resume_store`, `linkedin_store`, `linkedin_analytics`, `linkedin_member_analytics`, `linkedin_image_route`, `linkedin_relink` | `board_store` only | They use `records_table()` and small helpers. Move those helpers to a neutral module, `records_store.py`, and repoint the imports |
| `linkedin`, `linkedin_image`, `linkedin_metrics`, `resume` | `board_store`, `board_async` | As above, plus move `invoke_async` to a neutral `async_invoke.py` |
| `bank_sync` | `board_hk`, `board_store` | Keep the Hong Kong time helpers in `lx-software` under a neutral name |
| `evolvesprouts_finance` | `board_data_api`, `board_async`, `board_store` | Keep `board_data_api` in `lx-software` under a neutral name. It is a database client, not board logic |
| `aws_billing`, `mail_previews` | `board_invoice_pdf`, `board_letter` | Keep the invoice renderer in `lx-software` under a neutral name. Drop the board previews |
| `billing_mail` | `board_mail`, `board_receivables` | Decision in C5: the receivables stay an `lx-software` back-office feature, or move with the pack. Default: they move with the pack, and `billing_mail` with them |
| `inbound_email_handler`, `inbound_statement_sources`, `mail_outbound`, `leads_mail`, `mail_selftest` | `board_mail`, `board_pii` | The inbound handler stops routing to the board. Shared mail helpers move to a neutral module |
| `newsletter_mail`, `outreach_mail` | `board_newsletter`, `board_outreach`, `board_letter` | Leave with the board |
| `linkedin_public` | `board_public_api` | Key hashing and scope checks move to a neutral module. Both repositories keep a copy |
| `dispatch` | 18 board modules | Remove the board entries from the two internal maps and the HTTP route |

The neutral modules are created in `lx-software` **before** the board is
deleted, as a yellow change of their own, with the board importing from
them too. That change can be made at any time and does not wait for the
programme. It also makes the extraction cleaner if it is done before the
tag.

## 4. Extraction mechanics

1. **Tag.** On `lx-software` `main`: `board-extract-base`. Record the
   commit in `ai-cxo` as `UPSTREAM_SHA`.
2. **Filter.** On a fresh clone, `git filter-repo` keeps these paths and
   nothing else, with no renames:
   - `backend/lambda/admin/board_*.py` and their tests
   - the 24 carried shared modules and their tests, and `mail_kit/`
   - `backend/lambda/admin/board_data/`, `test_fixtures/`, `brand/`,
     `fonts/`, `requirements.txt`
   - the carried contracts and the two contract scripts
   - `apps/admin_web/` whole
   - `docs/architecture/executive-board.md`
   - the carried rules and skills
3. **Merge.** Merge the filtered history into `ai-cxo` `main` with
   unrelated histories allowed. History and blame survive.
4. **Prune.** Delete what came along and is not needed: non-board pages in
   `apps/admin_web`, non-board settings in `config`. One commit, listed in
   the manifest.
5. **Sync.** `tools/sync_upstream.sh` does this:
   - fetch `lx-software` `main`
   - `git format-patch UPSTREAM_SHA..FETCH_HEAD -- <kept paths>`
   - `git am -3` each patch on a branch named for the upstream range
   - on conflict, stop and report the patch
   - on success, write the new `UPSTREAM_SHA` in the same pull request
6. **Close.** After C5 there is no upstream. C6 deletes the tool, renames
   `backend/lambda/admin` to `backend/lambda/board` and `apps/admin_web` to
   `apps/console`, and renames `linkedin_reasoning`.

Why not a submodule or a shared package: the engine must change in ways the
single-tenant deployment does not want (no default board, queues, a
different front door). Two deployments of one package would need the
tenancy work finished before either could ship. A short window with two
copies and a sync tool is cheaper and ends.

## 5. Tenancy mechanics in the code

### 5.1 The context

New module `saas_tenant.py`:

```python
@dataclass(frozen=True)
class BoardCtx:
    board_id: str
    org_id: str
    cell: str
    tz: str            # IANA name
    currency: str      # ISO 4217
    locale: str        # BCP 47
    status: str        # active | read_only | suspended
    plan: str
    entitlements: Mapping[str, Any]
    packs: frozenset[str]

_BOARD: ContextVar[BoardCtx | None] = ContextVar("board_ctx", default=None)

class TenantUnbound(RuntimeError): ...

def current() -> BoardCtx          # raises TenantUnbound
def board_id() -> str
def bound(ctx: BoardCtx)           # context manager: set, yield, reset
```

Rules:

- Only `saas_router` (HTTP) and `saas_jobs` (workers) call `bound`. A test
  reads every module's syntax tree and fails on any other caller.
- `BoardCtx` is immutable. A handler cannot widen its own entitlements.
- During phase 1 only, `AICXO_SINGLE_TENANT_BOARD` supplies a default so
  that the lifted code runs unchanged. A CDK test asserts that the
  production stack does not set it.

### 5.2 Keys

```python
def board_pk(suffix: str) -> str:
    return f"{BOARD_PK_PREFIX}{saas_tenant.board_id()}#{suffix}"
```

- `board_pk` has 104 call sites, 87 of them in `board_store`. None changes.
- `BOARD_KEY` has 52 references. Each becomes `saas_tenant.board_id()`. The
  constant leaves `contract_constants`. A test fails if the name returns.
- One literal key bypasses the function:
  `board_public_api.py` builds `BOARD#{BOARD_KEY}#publicapi#notify` by hand.
  It goes through `board_pk`.
- `chat_pk` and the calendar and DMARC key helpers already build on
  `board_pk`.
- `records_table()` returns the table of the bound board's cell.
- `event_targets_this_board` is deleted. The worker binds the board named in
  the job, or rejects the job.

### 5.3 Threads

A context variable does not cross into a thread pool unless it is copied.
`board_deadline.bind_context` already does that copy.

| Place | Today | Change |
| --- | --- | --- |
| `board_tools.py`, the per-op pool | Uses `bind_context` | None |
| `board_meeting.py`, the persona pool | Plain `ThreadPoolExecutor` | Submit through `bind_context` |
| `board_meeting_positions.py`, the positions pool | Plain | Same |
| `board_ig_publish.py`, the image pool | Plain | Same |
| `openrouter_client.py`, the read thread | Plain `threading.Thread` | Run the target through `bind_context` |

A test starts each pool with a bound tenant and asserts the worker sees it.
A lint test fails on a new `ThreadPoolExecutor` or `Thread` whose target is
not wrapped.

### 5.4 Caches

A warm Lambda serves many boards. Every module-level value that holds
tenant data is a leak. The full list:

| Module | Value | Change |
| --- | --- | --- |
| `openrouter_client` | `_api_key_cache` | Key through `saas_vault`, per board |
| `board_research` | `_key_cache` | Platform key, or per board through the vault |
| `board_places` | `_key_cache` | Same |
| `board_github` | `_token_cache`, `_token_checked` | Vault |
| `board_meta_token` | `_token_cache`, `_token_checked`, `_app_secret_cache`, `_page_token_cache`, `_linked_ig_cache` | Vault for tokens. Dictionaries keyed by board |
| `board_web` | `_sa`, `_sa_checked`, `_token` | Vault. Access token keyed by board |
| `board_stores` | Store credentials | Vault |
| `board_outreach` | `_signing_secret`, `_identity_cache`, `_health_cache` | The signing key is a platform secret and may stay. The other two are keyed by board |
| `board_mail` | `_health_cache` | Keyed by board |
| `board_catalog_import` | `_secret_fn` | Pack. Vault |
| `board_calendar_seed`, `board_inbound_ignore` | `lru_cache` of size 1 | Check what is cached. If it is file data, leave it. If it is board data, key it |
| `board_creative_kit`, `board_creative_text` | `lru_cache` | Brand assets. Pack |

`saas_cache.per_board(ttl)` is the one helper for a cache that holds board
data. A test lists module-level mutable names in every engine module and
fails on any that is not on an allow-list with a stated reason.

### 5.5 Configuration

About 60 environment variables are read by board modules today. Each lands
in one of five places:

| Destination | Examples | Where it lives |
| --- | --- | --- |
| Platform config | `ASSETS_BUCKET_NAME`, `PUBLIC_API_BASE_URL`, `NEWSLETTER_CONFIG_SET`, `MAIL_STAGING_TO`, queue URLs | Lambda environment |
| Board settings | `BOARD_CHAT_MODEL`, `BOARD_MEETING_MODEL`, `BOARD_DEEP_DIVE_MODEL`, `BOARD_MAIL_INBOUND_ADDRESS`, `OUTREACH_SENDING_DOMAIN`, `META_ADS_DAILY_CAP_USD`, `META_ADS_MONTHLY_CAP_USD` | The board's settings document, clamped by entitlements |
| Connector config | `BOARD_GITHUB_REPO`, `META_PAGE_ID`, `META_IG_USER_ID`, `META_WABA_ID`, `META_WA_PHONE_NUMBER_ID`, `META_AD_ACCOUNT_ID`, `APP_STORE_CONNECT_APP_ID`, `ASC_VENDOR_NUMBER`, `GOOGLE_PLAY_PACKAGE_NAME`, `SEARCH_CONSOLE_SITE`, `GTM_ACCOUNT_ID`, `GTM_CONTAINER_ID`, `BOARD_AWS_STACK_PREFIX`, `BOARD_AWS_LAMBDA_NAMES` | The non-secret fields of the connector row |
| Connector credentials | `GITHUB_READ_TOKEN*`, `META_BOARD_TOKEN*`, `APP_STORE_CONNECT_TOKEN`, `GOOGLE_PLAY_ACCESS_TOKEN`, `GOOGLE_ANALYTICS_SERVICE_ACCOUNT*`, `GOOGLE_PLACES_KEY*`, `SEARCH_API_KEY*`, `OPENROUTER_API_KEY*` | The encrypted part of the connector row |
| Pack config | `SIUTINDEI`, `EVOLVESPROUTS`, `SIUTINDEI_ADMIN_API_BASE_URL`, `SIUTINDEI_USER_POOL_ID`, `BOARD_CATALOG_MANAGER_ID`, `BOARD_IMPORTER_*`, `PROVIDER_SIGNUP_URL` | The pack's connector row for tenant zero |

Deploy-time switches (`BOARD_TOOLS_ENABLED` and the like) stay as platform
kill switches. They cap every board. They are the third flag layer in the
billing document.

Mechanically: each module that reads the environment today gets its value
through `saas_config.get(name)`, which looks up the destination from one
table in code. The table is the single list of what is configured where. A
test fails on a direct `os.environ` read in an engine module outside
`config` and `saas_config`.

The 11 secrets map one to one onto connector credentials:

| Secret today | Connector | Field |
| --- | --- | --- |
| OpenRouter JSON secret | `openrouter` | `apiKey` |
| `…-board-github-token` | `github` | Installation token source (K2) |
| `…-board-search-api-key` | `research` | `apiKey`, platform-supplied by default |
| `…-board-meta-token`, `…-board-meta-app-secret` | `meta` | `token`. The app secret is a platform secret |
| `…-board-app-store-connect-key` | `appstore` | `key` |
| `…-board-google-play-sa` | `googleplay` | `serviceAccount` |
| `…-board-google-analytics-sa` | `google` | Refresh token (K3). Service account for tenant zero |
| `…-board-google-places-key` | `places` | `apiKey`, platform-supplied |
| `…-board-link-signing-key` | Platform | Not per board |
| `…-board-importer-credentials` | Pack | `importer` |

### 5.6 Storage

Every object key is built through one helper that prefixes
`boards/<boardId>/`. `board/meta-media` moves under it. The asset index
partition becomes per board. Section 4.4 of the architecture document.

### 5.7 Background work and dispatch

- `board_async.invoke_async` and `try_invoke_event` forward to
  `saas_jobs.enqueue`. The inline fallback stays for local runs and tests.
- `dispatch.lambda_handler` is replaced by two entry points:
  `saas_router.handler` for HTTP and `saas_jobs.handler` for SQS. The job
  table in `saas_jobs` is the union of today's two internal maps, minus the
  non-board entries.
- The job table names a queue for each job:

| Queue | Jobs |
| --- | --- |
| `chat` | `board_chat` |
| `meetings` | `board_meeting`, `board_review_compile`, `board_review_send` |
| `staff` | `board_staff_step`, `board_staff_review`, `board_staff_tick`, `board_triage_ack` |
| `ingest` | `board_cache_refresh`, `board_intel_crawl`, `board_intel_weekly`, `board_content_plan`, `board_content_readout`, `board_meta_after_ingest`, `public_api_key_notify`, and the pack's jobs |

### 5.8 Routes

`board_routes.handle_board_route` keeps its hand-written routing. Its base
path becomes `/board`. `saas_router` owns everything above it. The partner
path uses the same handler with the key's scopes in place of a role.

## 6. Making it general

### 6.1 Time

`board_hk` is referenced 109 times from 34 modules outside class C. Almost
all of it is time: `today_hkt` 28, `to_iso` 20, `as_hkt` 15, `now_hkt` 13,
`parse_iso` 12.

- New module `board_time.py`: `now_local`, `today_local`, `as_local`,
  `parse_iso`, `to_iso`, `in_quiet_hours`, `next_hour_local`. Each reads the
  zone from the bound board.
- During the sync window `board_hk` keeps its names and forwards to
  `board_time`, so that upstream patches still import. Tenant zero's zone is
  `Asia/Hong_Kong`, so its behaviour does not change.
- At C6 the call sites are renamed and the forwards deleted.
- Settings keys that end in `Hkt` (`windowsHkt`, `quietHoursHkt`) are read
  under both names for one release, then written under the new names by a
  settings version bump.
- The 5-field cron in duties is read in the board's zone.

### 6.2 Money, language and place

- Currency: a board setting. Formatting moves to one helper. The console
  reads it from the manifest.
- Reply language: `with_reply_language` already matches the inbound
  language. It becomes general by dropping the Cantonese-specific default.
- Districts, addresses and open data are Hong Kong features and go to the
  pack.

### 6.3 Defaults that name the company

Found by a search for the company's name, its domain, and Hong Kong terms:
87 of 165 modules have at least one hit. Most are prompt text and
docstrings. The list is generated in L1 and worked through in T13. The ones
that change behaviour:

- The default market mailbox, the default repository, the site probe URL,
  the crawler's user agent, the newsletter lists.
- Persona vision, mission and mandate in `executive-board.json`.
- Tool descriptions in `board-tools.json`.
- Seat names, tools and duties in `board-staff.json`.
- Mail kit brands.

### 6.4 Personas and seats

- The contract keeps the eight roles, their order, their default models and
  the limits. Vision, mission and mandate become templates with the fields
  `{company}`, `{what_it_sells}`, `{customers}`, `{stage}`, `{market}`.
- Provisioning fills the templates from the onboarding answers and stores
  the result in the board's settings. The owner can edit each persona after
  that. **Check** in T13 whether persona text is already editable per board
  today; if it is, provisioning writes the same fields.
- Tenant zero's persona text is copied from today's contract into its
  settings during migration, so nothing it reads changes.
- The general seat list is the six operators (growth, analyst, engineer,
  trust, support, and a general operations seat in place of catalog) with
  the general duties: weekly KPI pack, weekly triage, backlog grooming,
  month-end memo. Catalog seats and duties are in the pack.

## 7. The extension seam

About 300 references run from core and connector modules into class C. They
are cut by turning each into a registration.

### 7.1 Hook points

`saas_ext.py` holds a registry. A pack registers at import. The core asks
the registry and never imports a pack module.

| Hook | Used today for |
| --- | --- |
| `tools` | The `catalog`, `finance`, `product`, `code` tools and their ops |
| `duties` | Catalog micro-batch, catalog enrich, weekly aging |
| `tick_stages` | Catalog import, catalog bulk, code handle-tick |
| `jobs` | `board_catalog_discovery`, `board_catalog_bulk`, `board_targets`, `board_receivables_mirror`, `board_dunning` |
| `schedules` | The pack's cron rows |
| `routes` | Catalog, receivables, pipeline, pictures, progress endpoints |
| `context_blocks` | Catalog and receivables facts in the context pack |
| `review_sections` | Listing and vendor progress in the daily review |
| `scoreboard_rows` | Listing and partnership numbers |
| `settings` | Pack settings, with their defaults and validators |
| `seats` | Catalog operator, provider success, prospector |
| `ui` | Section ids and labels the console shows for this pack |

### 7.2 Loading

- A pack is a directory: `ext/<pack>/` with `manifest.json` and modules.
- A board's directory row lists its packs. The entitlement `ext.<pack>`
  must also be on.
- The worker imports a pack on first use for a board that lists it. Hooks
  are consulted with the bound board's pack set, so a pack loaded in a warm
  function for tenant zero is invisible to every other board.
- The core test job runs with no pack on the path.

### 7.3 Order of the cut

By reference count, highest first, each as its own pull request with the
core tests green:

1. `board_hk` time helpers (109 references): section 6.1. Not a hook, a
   move.
2. `board_prospects` (32) and `board_sequences`, `board_targets`: routes,
   tools and the outreach connector's calls become hooks.
3. `board_catalog_import` (27) and the other catalog modules: tick stages,
   duties, routes.
4. `board_code` (22): tools, tick stage, routes. `board_code.py` is a red
   path.
5. `board_watch` (13): made general, stays in the connector class.
6. `board_phase2` (12): settings fold into `board_store` defaults.
7. Creatives and pictures (22 together): the content connector asks a
   `card_renderer` hook. With no pack, content is text and a customer image.
8. `board_product`, `board_receivables`, `board_finance` (12 together):
   tools and context blocks.

## 8. The eighteen tools

| Tool | Class | At launch | Later |
| --- | --- | --- | --- |
| `board` | Core | Yes | |
| `staff` | Core | Yes, by plan | |
| `research` | Connector | Yes, on the product's key | Bring-your-own key |
| `web` | Connector | Site probe and public fetch only | GA4 and Search Console through Google sign-in (K3) |
| `mail` | Connector | The board's product mailbox | Custom domain (K4) |
| `intel` | Connector | Yes, once `board_watch` is general | |
| `github` | Connector | No | GitHub App (K2) |
| `content` | Connector | Planning and drafts only | Publishing needs Meta (K5) |
| `newsletter` | Connector | No | With custom domain (K4) |
| `outreach` | Connector | No | With custom domain and abuse controls (K4, H9) |
| `meta` | Connector | No | App review (K5) |
| `stores` | Connector | No | K11 |
| `aws` | Connector | No | Cross-account read role (K9) |
| `security` | Connector | No | With K2 and K9 |
| `finance` | Pack | Tenant zero only | Stripe read-only (K7) |
| `product` | Pack | Tenant zero only | Metrics push API (K8) |
| `catalog` | Pack | Tenant zero only | Stays in the pack |
| `code` | Pack | Tenant zero only | Customer repository runner (K10) |

Tenant zero keeps every tool it has today, because its connectors are
migrated with their credentials in C3.

## 9. Console lift

What exists: about 161 files under `apps/admin_web/src` for the board, a
path helper file with 64 helpers on one base path, a fetch wrapper that
adds the Cognito token, a hand-written PKCE client, a mock mode with about
80 board fixtures, and 39 board test files. There is no i18n. Times and
money are formatted for Hong Kong.

Steps, in L6 and later packages:

1. Keep `apps/admin_web` whole. Delete the non-board pages and their
   routes. The shell that remains is sign-in, the board tab and settings.
2. Route: `/b/:boardId/:section`. `ExecutiveBoardTab` reads the board from
   the route. `/` redirects to the user's last board.
3. `lib/board/paths.ts`: `BOARD_API_BASE` becomes a function of the board
   id. The 64 helpers take it from a React context, not as an argument at
   each call.
4. The section list comes from `GET /manifest`: sections, entitlements,
   packs, time zone, currency, the role. Sections a pack owns appear only
   when the manifest lists them.
5. Formatting helpers read zone and currency from the manifest.
6. The query cache is keyed by board id. Switching board must not show the
   previous board's data for a frame; a test covers it.
7. Mock mode stays and gains a second fixture board, for the isolation
   check in the browser and for the public demo.
8. New areas, built in phase 4 and 5: account, organisation, members,
   billing, connectors, onboarding.

## 10. Tenant zero migration

### 10.1 Inventory

`tools/migrate_tenant_zero.py inventory` scans the source table once and
writes a manifest: item count and byte total per key prefix. The board's
rows are:

- every item whose `pk` begins `BOARD#siuTinDei#`
- asset rows (`ASSET#…`) whose object key is under `board/siuTinDei/` or
  `board/meta-media`
- model usage rows for the executive-board app
- partner key rows that carry a board scope
- the objects under those two prefixes

Anything else the inventory finds referenced from a board row is listed for
a decision, not copied silently.

### 10.2 Copy

- Items: read, rewrite only what must change, write to the board table.
  What changes: asset index keys, object key prefixes inside items, usage
  row keys. The board id does not change.
- Objects: copy to the new bucket under `boards/siuTinDei/`.
- Partner keys: copied to the control table with renamed scopes. The key
  values stay valid, because the hash is copied.
- Settings: persona text from the contract is written into settings.
  Schedule rows are created from today's schedule table in
  `executive-board.md`, in `Asia/Hong_Kong`.
- The copy is repeatable. A second run copies only items changed since the
  first, by comparing a hash of each item.

### 10.3 Verification

- Counts and byte totals per prefix match the inventory.
- A sample of 500 items compares equal after the known rewrites.
- The carried test suite passes against a staging copy.
- A scripted walk of the console against the copy matches the same walk
  against production for: Today, the last ten meetings, the last fifty
  tasks, the open approvals, settings.

### 10.4 Cutover order

C4 is run with the owner present. Each step names its undo.

1. Rehearse on a copy (C2). Fix what the rehearsal finds. Repeat until one
   rehearsal is clean.
2. Announce a window. Set the old board's global mode to off, turn staff
   off, and disable its schedules. The old board is now read-only in
   effect. Undo: turn them back on.
3. Run the delta copy. Run verification.
4. Move the connectors that point at URLs: the Meta webhook, the inbound
   mail route for the board's addresses, the partner API base URL used by
   the founder's agent. Undo: point them back.
5. Turn tenant zero on in `ai-cxo`: schedules enabled, global mode as it
   was, staff as it was.
6. Watch for one full day: one stand-up, one review, one memo, one staff
   task, one inbound mail, one approval.
7. Keep the old stack untouched and off for 14 days. Then C5.

Rollback before step 7 ends: turn tenant zero off, copy back the items
written since the cutover with the same tool in reverse, point the
connectors back, turn the old board on. The reverse copy is rehearsed in
C2.

Inbound mail needs care. The board's addresses are on the company's own
domain, received by SES in this account in `ap-southeast-1`. Either a
receipt rule there delivers to a bucket the `us-east-1` stacks read, or
the domain's mail for those addresses is forwarded to the board's
product address. The first keeps the address unchanged and is the
default. It is a red change in `lx-software`.

## 11. Removal from `lx-software`

C5, in this order, each a pull request, each needing the owner's yes for
its red paths:

1. Neutral modules for the reverse dependencies in section 3, if not done
   earlier. Yellow.
2. Console: remove the board tab and its 161 files. Replace it with a link
   to the product console. Yellow.
3. Lambda: remove the board entries from `dispatch`, then the class A and B
   modules and their tests. Yellow, with red files among them
   (`board_code.py`, the owner-only list).
4. Infrastructure: remove the board schedules, the board secrets, the board
   routes, the board environment variables, the recursion allowance if
   nothing else needs it. Red.
5. Contracts: remove the board contracts and regenerate. Red.
6. Data: export the board's rows and objects to an archive bucket, then
   delete them. Red. Not before the 14 days in section 10.4 have passed.
7. Documents: `executive-board.md` is replaced by a pointer to `ai-cxo`.
   `overview.md`, `zones.md`, the rules and the skills lose their board
   parts. Green.

The class C modules that `lx-software` still needs stay under neutral
names (section 3). Everything else in class C lives only in the pack.

## 12. Parity gates

| Gate | When | Test |
| --- | --- | --- |
| Lift parity | End of phase 1 | Every carried test passes in `ai-cxo`. The console smoke passes in mock mode and against staging |
| Tenancy parity | After each phase 2 package | The same tests pass with a tenant bound by the test base class. The core job passes with no pack |
| Isolation | End of phase 2 | Section 13 of the architecture document, as tests: two boards, interleaved jobs, planted markers, no crossing |
| Data parity | C2 and C4 | Section 10.3 |
| Behaviour parity | 30 days after C4 | The owner's own use. The daily review numbers before and after are compared for a week on each side |
