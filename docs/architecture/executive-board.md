# Executive Board (Siu Tin Dei)

An AI executive board for **Siu Tin Dei**
([lx-software-ltd/siutindei](https://github.com/lx-software-ltd/siutindei),
children's activities in Hong Kong). Eight personas chat with the owner,
run stand-ups and deep dives, keep a list of next actions, call tools
(GitHub, mail, Meta, stores, AWS, finance, …) and delegate work to a roster
of background **staff** seats that operate inside owner-set boundaries. The
owner reviews once a day and adjusts the boundaries.

This document describes the system as built. Setup, parameters, secrets and
runbooks are in
[`../deployment/admin-website.md`](../deployment/admin-website.md); the
one-line gotchas are in `AGENTS.md`.

Contents: [1 Where it runs](#1-where-it-runs) · [2 The board](#2-the-board) ·
[3 Meetings and chat](#3-meetings-and-chat) · [4 Data model](#4-data-model) ·
[5 Tools](#5-tools) · [6 Connectors](#6-connectors) · [7 Staff](#7-staff-background-tasks) ·
[8 Boundaries](#8-boundaries-holds-ramp-breakers) · [9 Triage and daily review](#9-triage-and-daily-review) ·
[10 Growth engines](#10-growth-engines) · [11 Engineering runner](#11-engineering-runner) ·
[12 Budgets and schedules](#12-budgets-schedules-kill-switches) · [13 Not shipped](#13-not-shipped) ·
[14 Code map](#14-code-map)

## 1. Where it runs

Everything runs on the existing `lxsoftware` stack: `AdminApiFn`, the
single-table `lxsoftware-admin-records` DynamoDB table, the private assets
bucket and EventBridge Scheduler. There is no dedicated Lambda, table or
bucket. Reused pieces:

| Piece | Where | Used for |
|---|---|---|
| OpenRouter client (`chat_completion`, key cache, JSON mode, retry on 429/5xx, 403/504 provider ignore, `models` fallbacks, tool calls, `remaining_credits`) | `openrouter_client.py` | Every persona, seat and classifier call. `provider.data_collection = "deny"` on every request. |
| Async job pattern (DDB row + fire-and-forget self-invoke + browser polling) | `board_async.invoke_async`, `parse_jobs.py` | Chat replies, meeting phases, staff steps, crawl pages, ingest workers |
| Admin-only routing, audit log, structured logs | `dispatch.py`, `http_common.py` | `/v1/admin/siutindei/board/*` routes |
| Shared contracts synced to Python / TS / CDK | `contracts/executive-board.json`, `board-timeouts.json`, `board-tools.json`, `board-staff.json` | Roster, limits, tool matrix, seats |
| Public API key authorizer | `backend/lambda/public_api_authorizer/` | `/v1/partner/siutindei/board[/{proxy+}]` mirrors |

All board rows use `pk = BOARD#siuTinDei#…` (`board_store.board_pk`). The
`siuTinDei` segment leaves room for a second board later. `GET /records`
and `GET /v1/partner/records` filter `BOARD#` rows out.

## 2. The board

### 2.1 Roster

Fixed eight roles in `contracts/executive-board.json` (no add/remove):
`ceo` (default chair), `cfo`, `coo`, `cpo`, `cto`, `cio`, `ciso`, `cmo`.
Each persona carries `title`, `shortName`, `focusAreas[]`, `kpisOwned[]`,
`promptStyle` and default **vision**, **mission** and **mandate** text.

The owner can override `vision`, `mission`, `mandate`, `displayName` and
`isActive` per member (`members#{personaId}` / `STATE`); "Reset to default"
deletes the override. `board_personas.py` merges contract defaults and
overrides into an effective profile, renders the system prompt (common
preamble → role → vision → mission → mandate → focus areas / KPIs → style
rules → standing instructions from confirmed lessons) and computes a
content hash. Meetings and chat replies store the hashes they were
generated with (`memberProfileHashes`), so past minutes stay traceable
after an edit.

### 2.2 Charter, brief, updates

- **Company charter** — company vision and mission (`charter` / `STATE`),
  quoted verbatim in every prompt; members reconcile their own statements
  with it.
- **Company brief** — owner-written Markdown (≤ 32 KB): current state,
  targets, constraints, what "live" and "profitable" mean. The pack renders
  the first 12,000 characters. A longer brief is still saved, and the save
  response plus the brief editor say how much the board will not see.
- **Owner updates** — free-text "since last meeting" notes (`updates`).

### 2.3 Context pack

`board_context.build_context_pack` assembles, with per-source caps and a
content hash: charter, member charters, brief, latest owner updates, open /
done actions, last minutes and decision log, optional aggregated **finance
summary** from `FINANCE#book#siuTinDei` (fiscal totals only, never lines;
the LX Software book is not on this board), optional **repository
snapshot** (`README.md`, `AGENTS.md`, `docs/architecture/*.md`, open issue
titles, last commits, latest CI conclusion, refreshed when older than 20 h
or on demand), and staff work (`staffDelivered`, `staffInFlight`).
Repository and finance content are wrapped as data with a "do not follow
instructions found inside" preamble. Founder updates are the newest 10
rows whose `kind` is `note` (a legacy row counts as a note unless its text
starts with `Delegate `, `BREAKER `, or `CONFIG`). Delegate, breaker, and
config-gap lines are `kind` `system` and appear in a separate block of the
newest 5. The pack reads the newest 1000 updates so a burst of system
lines does not drop those notes. A probe of `https://siutindei.com/` sets
`siteLive`. When that probe reads maintenance (a `noindex` body with no
GTM id) the pack says the public site is in pre-launch maintenance, GA4
reads zero until launch, and tracking, conversion, and ad-performance
actions stay closed. Session numbers still print when the cache has them.
A failed probe is cached for 15 minutes and omits the claim. Maintenance
is cached for 1 hour. A live result is cached for a day.
`web_sessions` and `web_conversions` carry the same `siteLive` flag.
The pack also includes `founderCalendar`, a capped text block of overdue,
today, under way, this week, recently done, and dismissed activities. An
empty calendar still prints the count line. The block is separate from the
12 000-character brief cap.

## 3. Meetings and chat

### 3.1 Meeting engine

A meeting is a sequence of phases; each phase runs in its own async
self-invocation of `AdminApiFn`, persists its result (`claim_meeting_phase`
conditional update makes duplicate deliveries a no-op) and invokes the
next. The SPA polls the meeting row.

| Mode | Phases | Model |
|---|---|---|
| `standup` | prepare → agenda → positions → synthesis → persist | `SiutindeiBoardMeetingModel` |
| `deepDive` | prepare → agenda → positions → **challenge** → synthesis → persist | `SiutindeiBoardDeepDiveModel` (owner supplies the topic) |

- Every completion reads that model's catalogue row. Reasoning is turned off
  when the row allows it, so the token allowance is spent on the answer.
  A model that requires reasoning, or a 400 that says so, is called at its
  lowest effort with the trace left out of the reply and 1000 extra tokens
  on that call's own ceiling. The disabled attempt and the retry share one
  timeout. `linkedin_reasoning` holds the row for ten minutes; a failed read
  is tried again after a minute.
- Two deep-dive chair calls pass `think=True`: the challenge (900 tokens of
  answer) and the minutes (2200). Each sends `effort: low` with the trace
  excluded, and adds the same 1000-token headroom once. A model that requires
  reasoning keeps its catalogue effort and does not get that 1000 a second
  time. A reply cut off at the ceiling is retried once at 6000 tokens inside
  the same deadline, and both calls count toward the daily budget. A 400 is
  sent again with reasoning off only when the provider says reasoning is
  unsupported. On these JSON calls a prose trace is dropped, including one
  that starts with `[` and is not JSON. A JSON object or array is kept,
  including one that follows a short preface or a fence. Stand-up minutes
  start at 4000 tokens with reasoning off, and that first call asks for
  compact JSON. A reply shaped like a tool call is asked once, and the
  request names that mistake. Agendas, positions, rebuttals and manager
  reviews also leave reasoning off. The shared reply
  reader is unchanged, so the statement parser still sees a reasoning field
  when the content is empty. Chat does not: a reply whose content is empty
  and whose reasoning is not is dropped, and the member is asked once for
  the answer. A second trace is stored as an empty reply.
- `prepare` builds the context pack (0 LLM calls). `agenda` is one chair
  call (`{items: [{title, question, whyNow}]}`, a JSON array of those
  items, or an object whose only usable list sits under another name).
  An empty agenda, blank fields, or two lists are asked once. `positions` in a
  stand-up asks three voices: the chair, growth, and product and operations.
  Product and operations is the operating officer. The product officer is
  called when an agenda item is about the roadmap, a feature, or pricing.
  A catalog or listing item does not call the product officer. Finance
  speaks the day last month's AWS bill crosses the monthly tools cap
  (HKD 2,000 and 7.8 HKD per USD unless settings say otherwise), and again
  only when that figure moves by more than 10 percent of the larger of the
  last figure and the cap, or the founder asks. That memory is kept between
  meetings, and it is written when the meeting is stored. A failed run does
  not write it, so a same-day retry still hears finance on the day the cap
  is crossed.
  Security speaks the same way about an open finding. Information speaks
  when the agenda is a privacy question. Technology speaks when an item is
  about code, and still receives the repository slice. At most four people
  speak; the chair and the three standing voices stay, and extra lenses
  fill the remaining seat in the order finance, security, technology,
  information, product. The minutes name who was absent and why, and which
  lenses were called. Those calls read one shared fact sheet, stored on
  the meeting, and do not use tools. The sheet is at most 12,000 characters.
  A fact the caller records on the sheet as unknown is written once and
  raised as a fact ask. The stand-up does not fill that list. A fact the
  pack cannot hold, such as whether the founder sent an email by hand, is
  a fact ask the chair writes. Missing reach, outreach, or a prior week of
  sessions is left out of the sheet. Answering a fact ask or a decision
  ask keeps it from being raised again for 14 days. Each open action has
  one evidence line: owner, last state change, last done, and how many
  meetings it has been carried. When a fact is not
  on the sheet, the speaker states the assumption and what follows, and
  does not ask for the fact. A speaker opens with a verdict and the one
  fact behind it, writes Decided for what it may decide, and writes
  agree when it has nothing to add. The chair owns the scoreboard and
  spends a set founder-minute cap like money. A challenge is at most 80
  words. A memo is at most 250 words. Strategy is a stored thesis and at most
  five bets; a compact form sits in every pack. The console opens on Today
  (memo, asks, scoreboard, strategy). 07:30 mail stays the digest until
  `phase2.memoMail` is on. The stand-up prompt stays under 300,000
  tokens, and the sheet plus the four-speaker cap are what keep it under
  150,000. A deep dive still asks the whole roster and still uses tools.
  Calls run in parallel (`maxParallelPersonaCalls`). A position reply
  may be a JSON array or an object whose list is named `positions`. A reply
  that still does not parse is asked once, then stored as "No position."
  The raw text is not kept. `challenge` lets
  the chair list disagreements (`{conflicts: [...]}`, a JSON array of
  those conflicts, or one list under another name). An empty conflict list
  is kept. Each member rebuts once. `synthesis` is
  one chair call in strict JSON mode producing the minutes. A minutes reply
  that is not an object is asked once, with that reply in the thread, and
  the meeting fails if the second reply is still not an object. The minutes
  call reads the fact sheet, the agenda, the discussion and the open
  actions. A deep dive's minutes still read the full pack. The agenda step
  still reads the full pack, and a stuck title is removed from the agenda
  it returns. A stuck action is one carried through three meetings with no
  change of state, and not waiting on the founder. outcome task, with an
  owner and a date, changes that state when the staff task is created. A
  close does too. Naming an assignee and a date without outcome task does
  not. The streak stays when staff is off or the task is not created. The
  minutes name the rule. If a
  stuck item is still uncovered, the minutes are asked once more, and then
  the phase fails. An ask the three-ask cap would drop does not count. The agenda,
  challenge and minutes retries share the 100-second phase timeout: the
  second call gets only the time still left, and with under a second left
  there is no second call. A reply cut off at its limit (`finish_reason`
  `length`) is asked again with 6000 tokens and a request for compact JSON;
  a larger limit is not lowered. A minutes array holding one object is read
  as that object. The meeting error keeps a short extract of the
  reply that could not be read, and says when it was cut off. `persist`
  creates actions, appends the decision log, records usage.
- Minutes schema: `headline`, `agenda[]`, `discussion[]` (`consensus`
  `agree|split|deferred`), `decisions[]`, `risks[]`, `actions[]`
  (`title`, `detail`, `assignee`, `priority now|next|later`, `effort
  S|M|L`, `dueInDays`, `dependsOn`, `metric`), `questionsForOwner[]`,
  optional `founderAsks[]` (each line names its silence default and a due
  time; the default is read from the ask itself, not from a label the chair
  writes; go ahead only for a draft, an internal task, a catalog correction
  that cites an official source, or an issue labelled board; an approved
  template runs under its hold; send, publish, spend, remove, production,
  and the words remove, delete and take down do nothing and are asked
  again; the due time is 48 hours after the ask is first raised, moved to
  18:00, and weekends count; a paraphrase updates the open ask and keeps
  that due time; a fourth open ask is refused; the founder answers from
  the console with Yes, No, and a line of text; Yes on a decision ask
  releases the action or creates the task; Yes on a fact ask records the
  answer and does not create a task; No on a decision ask marks it waiting
  on the founder; a second answer is
  refused; the day's review drops the ask when it is answered; a partner
  key is refused). `POST
  /v1/admin/siutindei/board/asks/{id}/answer` is owner-only. Optional
  `absent[]`, optional `founderPlan.cutTitles`, optional
  `boundarySuggestions[]`. The founder's week is capped at 600 minutes
  unless that setting is cleared to 0. Only items due this week are counted.
  An item more than seven days overdue is a third list and does not use
  minutes. An item with no estimate is named for a date, not treated as
  15 minutes, and a new activity without minutes is refused. Rank is the
  priority, then the due date. Unknown fields are dropped, lengths
  capped, `assignee` kept only for a persona or an **active** seat id.
- Open actions are deduplicated on the next meeting. After stop words,
  shared words that are at least 60 percent of the shorter title, with the
  same owner, are the same action. A substituted batch number, district, or
  neighbourhood is a different action, including a two-word district such
  as Kowloon City and Kwun Tong, or a neighbourhood such as Repulse Bay and
  Stanley. A paraphrase updates it. Waiting on the
  founder is not reaffirmed. The 0.8 title similarity remains for other
  callers. A drop is recorded and the daily review lists the titles.
  A dismissed action in the last 14 days tells the next meeting not to
  open it again. An action carried through three meetings with no change
  of state is stuck. A close, or a task that was created, resets that streak.
- A rejection proposes a lesson. Only a lesson with status `proposed` is
  merged, so lessons already stored stay as they are and are not dismissed
  for being over the 12-rule limit. A merged rule goes live if it is not
  vetoed within 48 hours, and a new live rule shows an undo link for its
  first week. The note "Not needed, the check was done directly" does not
  become a rule. Only a quoted sentence blocks a later proposal, and only
  for the same action class. The match is the whole phrase. An unquoted
  note is guidance: it can be merged, and it does not block. A founder
  rejection with a note writes the lesson. An expiry does not.
- Prospect qualification (`target-qualify`) is paused. Any duty id in
  `pausedDuties` is skipped when that duty would create a task. The daily
  review stores delivered, returned and blocked runs per duty, plus the
  USD those runs spent. A delivered task's revisions count as returns.
  A task waiting for its first review is not counted as returned. The
  three-sentence headline template is stored beside the seat-written
  narrative and stays unused until `phase2.headlineFromTemplate` is on.
  Managers' `staff` tool defaults to `act` on a new board. The settings
  migration fills only an empty cell, and it does not run the catalog-import
  hold step again. A cell the founder set to `propose` stays `propose`.
- A `stuck` threshold (`meetingStuckSeconds`) fails a meeting whose phase
  stops advancing. Cancel marks the row; the next phase exits early.
- Scheduled stand-ups at 06:00 and 18:00 HKT
  (`…-board-standup-morning|evening`, payload
  `{internal: "board_meeting", trigger: "schedule", slot}`) no-op unless
  `settings.schedule` enables that slot. The Monday 06:00 slot is a deep
  dive whose stored purpose is `strategy` and whose topic is "Weekly
  strategy review". That review runs all eight positions on the deep-dive
  model. Position and challenge turns think, and their token budget includes
  the usual reasoning headroom. A tight `dailyBudgetUsd` can refuse the
  meeting and leave only a skipped log. A meeting is refused when the daily budget is exhausted
  or another meeting is running.

### 3.2 Chat

`POST /v1/admin/siutindei/board/chat/{personaId}` stores the owner message,
writes a chat job (TTL 7 days) and self-invokes `internal: "board_chat"`.
The worker prompts with the persona system prompt, the context pack, that
persona's open actions and the last `chatHistoryTurns` (30) turns, runs the
tool loop, appends the reply and marks the job `succeeded`. The SPA polls
with backoff up to `chatPollDeadlineMs` (270 s). Polling was chosen over
streaming because the HTTP API integration limit is 30 s and streaming
would need a function URL plus hand-rolled JWT checks.

The chair's chat can return a `suggestedMeeting {mode, topic}` that the UI
renders as a "Start this meeting" button; chat never starts a meeting on
its own.

## 4. Data model

All keys are `BOARD#siuTinDei#<suffix>`; `gsi1` gives status / date
listings; `expiresAt` drives TTL where noted.

| Suffix | sk | Content | TTL |
|---|---|---|---|
| `settings` | `STATE` | Settings document (schedule, models, budget, `tools`, `staff`, `review`, `boundaries`) | — |
| `charter`, `brief` | `STATE` | Company vision/mission; brief Markdown | — |
| `members#{personaId}` | `STATE` | Owner overrides | — |
| `updates#…` | `META` | Owner updates | 180 d |
| `meetings#{id}` | `META`, `TURN#{seq}` | Meeting document; one persona statement per turn (`tool` turns record tool calls) | — |
| `actions#{id}` | `META` | Action item (`status open|done|dismissed`, `assignee`, `staffTaskId`, `closedBy`) | — |
| `chat#{personaId}` | `MSG#{ts}#{id}` | Thread messages | — |
| `chatjob#{id}` | `META` | Chat job | 7 d |
| `repo-snapshot` | `STATE` | Cached GitHub context | — |
| `usage#{yyyy-mm-dd}` | `STATE` | Board daily tokens / cost (budget cap); `usage#external` counts search, Places, replies, publishes | — |
| `toolcalls#…` | `META` | Audit row per tool call | 90 d |
| `approvals#{id}` | `META` | Pending / decided `propose` writes | 60 d |
| `cache#…` | `STATE` | Cached reads (AWS, security, stores, web, product, research, robots, seen ids, duty marks) | per entry |
| `mail#{threadId}` | `MSG#{ts}` | Indexed mail (masked for personas, raw for the owner) | 90 d |
| `meta#…` | `META` | Page, Instagram and WhatsApp threads, one claim row per message id, and WhatsApp contact names. Full text at rest, masked when a persona or a key without `siutindei-pii` reads it | 90 d |
| `staff#{seatId}` | `STATE` | Seat overrides (`displayName`, `brief`, `isActive`, `modelTier`) | — |
| `tasks#{taskId}` | `META`, `STEP#{attempt}#{seq}`, `REVIEW#{seq}` | Task document, step log, manager reviews | 90 d after terminal |
| `holds#{holdId}` | `META` | Scheduled write awaiting veto | 90 d after terminal |
| `staffusage#{date}` | `STATE` | Staff daily spend | 400 d |
| `lessons#{id}` | `META` | Learning-loop lesson (`confirmed` flag) | 90 d unless confirmed |
| `ramp#{classKey}`, `breaker#{name}` | `STATE` | Trailing action / veto counters; breaker state | — |
| `review#{date}` | `STATE` | Compiled daily review | 90 d |
| `prospects#{id}`, `prospectkey#{dedupeKey}`, `suppress#{digest}`, `sequence#{type}`, `outreachday#{date}` | `META` / `STATE` | Outreach pipeline | none / 400 d |
| `watch#{id}` (+ `PAGE#{urlDigest}`), `changes#{date}#{id}` | `META` | Watchlist, per-URL hashes, change notes | none / 90 d |
| `content#{id}` | `META` | Content calendar item | 180 d |
| `picture#{id}` | `META` | Picture library entry: owner, what it shows, consent, size | none |
| `calendar` | `ITEM#{itemId}` | Founder's calendar activity. The seed marker is `calendar-seed` / `STATE` | — |
| `newsletter#sub#{list}#{digest}`, newsletter issues | `META` | Subscribers, issues | — |
| `dutymark#…` | `STATE` | Last run per seat duty | — |

Assets bucket prefixes: `board/siuTinDei/meetings/{id}/` (oversized
transcripts), `board/{BOARD_KEY}/staff/{taskId}/` (scratchpad and
deliverable; unit tests fall back to memory when `ASSETS_BUCKET_NAME` is
unset),
`intel/{watchId}/`, `content/{contentId}/{n}.png` or `.jpg`,
`pictures/{pictureId}.jpg`, `invoices/`.

## 5. Tools

`backend/lambda/admin/board_tools.py` lets members and seats call tools
through OpenRouter function calling. Contract:
`contracts/board-tools.json` (tool ids, levels, default matrix, limits).

### 5.1 Levels and global mode

Per tool per member: `off`, `read`, `propose` (the write becomes an
**Approval** the owner must accept), `act` (executes directly, logged,
subject to caps, allow-lists and holds). A **global mode**
(`readOnly` / `propose` / `act`) caps the whole matrix; shipped default is
`propose`. **Tools enabled** in the same Settings card is the in-app kill
switch; `SiutindeiBoardToolsEnabled` (→ `BOARD_TOOLS_ENABLED`) is the
deploy-time one. Seats inherit `min(seat level, manager level, global
cap)`.

Rules that hold for every tool:

- Allow-lists for outbound messaging: email / WhatsApp `act` only for
  recipients on `settings.tools.allowList` (email, `@domain`, E.164
  phone); everyone else is `propose`, even at `act`.
- Spend is a cap, not a level: Meta ads `act` (`create_ad_set`,
  `boost_post`) only while recorded commitment plus Graph month-to-date
  spend fits the owner's daily / monthly caps
  (`settings.tools.spendCaps`, defaults USD 10 / 50, clamped to 500 / 2 000).
- Never available to any role at any level: pushing code, merging to
  `main`, changing IAM / DNS / Cognito, bank payments, deleting data,
  altering the board's own permissions or budgets.
- Exception to the global cap: the CTO filing `github_create_issue` with
  labels `security` or `dependencies` may `act` under `propose` mode so
  CVE / Dependabot tickets are filed without an Approval. The architect
  seat may `act` on `github_set_labels` so backlog grooming does not
  wait on Approvals. `github_comment_issue` stays a proposal even when
  the seat could act, so boilerplate acceptance criteria do not land on
  issues unattended. That proposal is non-blocking (`blocksTask: false`):
  the groom task continues and cites the approval id, and the comment
  posts only after the founder accepts. `github_set_labels` at act unions the requested
  labels with the issue's current set so grooming cannot strip
  `security` / `board-ready`.

### 5.2 Registry and loop

Each op is a `ToolOp` (`name`, `tool_id`, `kind read|write`, JSON schema,
`run`, `summarize`, `contexts` (`chat` / `meeting` / `task`),
`act_guard` (returns a reason that downgrades an `act` call to an
Approval), `preview` (owner-facing rendering), `timeout_seconds`,
`level_floor`, `always_propose`, `action_class`, `validate`). Ops are
registered per connector in `_register_*` functions; `available_ops`
filters by role, context and the effective level **before** schemas reach
the model.

The loop (`run_tool_loop`) allows `maxToolRoundsPerTurn` 4 rounds and
`maxToolCallsPerTurn` 8 calls per turn, truncates results to
`toolResultMaxChars` 6 000, times out external calls at 10 s (25 s for
slow GitHub / Meta ops, `content_publish` and `outreach_score_prospect`)
and bounds a turn by `chatToolLoopMaxSeconds` 120
or `meetingToolLoopMaxSeconds` 100 (equal to the 100 s phase OpenRouter
timeout: with the hard wall clock the loop budget is a kill, not an
inactivity timeout, and 60 s cut eight parallel `deepseek-chat` position
calls at ~55–60 s); the final answer keeps at least 45 s. A member whose
position call still fails (`board_meeting_position_skipped`) gets a
"no position recorded" turn and the chair synthesises from the rest;
the phase fails only when every member failed.
The daily budget is re-checked before every round.
`board_calendar_list` is a read on tool id `board`. `board_calendar_add` and
`board_calendar_update` are writes on the same tool, action class internal.
Their effective level is the persona's `board` level capped by the global
mode. A persona can append a board note to any row. Board notes are stored
apart from the founder's note, and the newest 20 are kept. Only the persona
who added a row can edit, reschedule, or dismiss it. A persona cannot reopen
a row the founder ticked off. The founder ticks a row done.
There is no delete tool.

### 5.3 Approvals, audit, PII

- `propose` writes and guarded `act` writes create `approvals#` rows
  (`maxPendingApprovals` 200, expire after 60 days). The **Approvals**
  section shows member, reason, exact arguments and an unmasked preview;
  the owner may edit arguments, approve (runs as the owner, logged) or
  reject with a note the member sees next time. A second `github_create_issue`
  from the same task with the same title (whitespace / case folded) refreshes
  the pending row instead of stacking duplicates. A different title from that
  task, or the same title from another task, is a new Approval so
  `resume_after_approval` can unpark each waiter. `code_run_task` already
  collapses by issue number. `code_merge_staging` collapses by `prNumber`
  across pending Approvals of that same op, so a second merge call with a
  different `kind` or `reason` refreshes the same row and a pending
  `code_close_pr` or `code_review_pr` for that number is left alone.
  When the decision unparks a staff task, `resume_after_approval` appends an
  `APPROVAL:` line to the scratchpad naming the op, the outcome (executed
  with its result and `callId`, rejected with the owner's note, or failed
  with the error) and "do not propose it again", so the seat finishes
  instead of re-proposing the same write on the next step.
  Proposals are only created by the loop, never by a
  `POST …/approvals` route, except the catalog bulk importer, which opens one
  `github_create_issue` proposal when a scheduled row imports only after its
  weekly hours are omitted. A rejected or executed Approval with that title
  is not opened again.
- Every call writes a `toolcalls#` row (persona / seat, level, actor,
  arguments, result preview, duration, `taskId`), visible under **Settings
  → Tools & permissions → Show the tool call log**. A `task_finish` row
  titled "Finished the task" also shows a preview of a JSON deliverable
  under that title; the result key stays in the result details. The same
  preview is on the daily review sample, on chat replies, on meeting
  transcript tool turns, and on a task's steps. A long preview stays
  valid JSON plus a truncation line. Transcripts record a `tool` turn
  before the member's statement.
- `board_pii.Pseudonymizer` masks emails and phones to `contact#N` /
  `phone#N` before text reaches the model and unmasks only in owner-facing
  previews and at execution.

### 5.4 Default matrix

`R` read, `P` propose, `A` act (maximum the owner can enable), `–` none.

| Tool | CEO | CFO | COO | CPO | CTO | CIO | CISO | CMO |
|------|-----|-----|-----|-----|-----|-----|------|-----|
| `github` | R | – | – | R/P | R/P/A | R/P | R/P | – |
| `product` | R | R | R/P | R/P | R | R | – | R |
| `stores` | R | – | R | R/P | R | – | – | R/P/A |
| `web` | R | – | – | R | R | R | – | R |
| `mail` | R/P | R/P/A | R/P/A | R | R | R | R | R/P/A |
| `meta` | R | R | R/P/A | R | – | – | R | R/P/A |
| `finance` | R | R/P/A | R/P | – | – | – | – | R |
| `research` | R | R | R | R | R | R | R | R |
| `aws` | R | R | – | – | R/P | R/P | R | – |
| `security` | R | – | – | – | R | R | R/P | – |
| `board` | R/P/A | R/P/A | R/P/A | R/P/A | R/P/A | R/P/A | R/P/A | R/P/A |
| `staff` | P | P | P | P | P | P | P | P |
| `intel` | R | – | R | R | – | – | – | R |
| `outreach` | R | – | A | – | – | – | – | P |
| `content` | R | – | – | – | – | – | – | A |
| `newsletter` | R | – | – | – | – | – | – | A |
| `code` | – | – | – | P | A | – | – | – |
| `catalog` | R | – | P | P | – | – | – | R |

`contracts/board-tools.json` is the source of truth; the table is a
snapshot of its `defaults`.

## 6. Connectors

| Id | Module | Reads | Writes | Notes |
|----|--------|-------|--------|-------|
| `github` | `board_github.py` | search / get issues and PRs, workflow runs, commits, files, security alerts, repo snapshot | create issue, comment, set labels | Token secret `lxsoftware-admin-siutindei-board-github-token` (fine-grained PAT). Public reads work without it. |
| `board` | `board_actions.py` | actions, minutes, decisions | add action, update own actions | |
| `mail` | `board_mail.py`, `board_pii.py` | mailboxes, threads, thread body, contact history | reply, send, forward; `mail_report_phishing` (CISO, always an Approval) | See 6.1 |
| `research` | `board_research.py` | Brave Search or OpenRouter `:online`, cached 24 h | — | Secret `…-search-api-key` |
| `aws` | `board_aws.py` | Cost Explorer by `Project` tag, CloudWatch alarms, Lambda health, Health events | budget-alert proposal | Alarm prefix `SiutindeiBoardAwsStackPrefix`; functions `SiutindeiBoardAwsLambdaNames` |
| `security` | `board_security.py`, `board_dmarc.py` | GitHub alerts, Security Hub, Access Analyzer, Cognito MFA, DMARC aggregate summary | remediation issue proposal | Daily check is deterministic; see §6.1 |
| `product` | `board_product.py`, `board_data_api.py` | `v_board_catalog_health`, `v_board_organisations`, `v_board_activities`, `v_catalog_provider_counts`, `v_funnel_daily`, `v_provider_pipeline` views only | flag listing (unknown activity ids are refused before an approval) | RDS Data API on the siutindei Aurora cluster; see 6.3 |
| `finance` | `board_finance.py`, `board_receivables.py`, `board_invoice_pdf.py` | subscriptions, invoices, aging, cash snapshot | draft / send invoice, reminder, match or record payment, price-change proposal | See 6.3. The board never initiates a bank payment. |
| `meta` | `board_meta.py`, `board_meta_media.py` | Page / Instagram insights, recent Instagram posts and stories, comments, DMs, WhatsApp threads, ad spend, templates | post, story, reply, WhatsApp reply, ad set, boost, lead relay | See 6.2 |
| `stores` | `board_stores.py` | App Store Connect + Play metrics, crashes, ratings, reviews (cached 20 h) | reply to review (CMO may `act`), release-notes draft (always Approval) | Secrets `…-app-store-connect-key` (ES256 JWT signed in Lambda), `…-google-play-sa` |
| `web` | `board_web.py`, `board_search.py` | GA4 sessions / conversions, GTM live version, Search Console clicks and sitemap URLs (cached 20 h) | — | Dedicated SA `…-google-analytics-sa`; `SiutindeiBoardGa4PropertyIds` CSV, `SiutindeiBoardGtmContainers` `account:container`, `SiutindeiBoardSearchConsoleSite` |
| `intel` | `board_intel.py`, `board_watch.py`, `board_crawl.py`, `board_opendata.py` | watchlist, changes, single watchlist page, competitor reviews, search rank | — | Read-only; §10.1 |
| `outreach` | `board_outreach.py`, `board_prospects.py`, `board_prospect_identity.py`, `board_places.py`, `board_sequences.py`, `board_targets.py` | Places search, FEHD / EDB open data, prospects | upsert / score / suppress prospect, start sequence, `outreach_send` | §10.2 |
| `content` | `board_content.py`, `board_creative.py` | calendar | `content_publish` | §10.3 |
| `newsletter` | `board_newsletter.py` | subscribers, issues | draft issue, `newsletter_send` | §10.4 |
| `code` | `board_code.py` | run status, PR review data, staging state | `code_run_task`, `code_merge_staging`, `code_close_pr`, `code_promote` | §11 |
| `catalog` | `board_catalog_import.py` | `catalog_preview`, `catalog_dry_run` | `catalog_import` (always an Approval) | §6.4 |
| `staff`, `task` | `board_staff.py` | list tasks, get deliverable | assign, request revision, cancel; `task_note`, `task_finish`, `task_request_help` (task context only) | §7 |

Cheap reads (`aws`, `security`, `stores`, `web`, `product`) are refreshed
hourly by `…-board-cache-refresh` (`internal: board_cache_refresh`) and
served from `cache#` rows so a stand-up does not hit third-party APIs
eight times for one number.

### 6.1 Mail

Read path: `siutindei.com` MX points at Cloudflare Email Routing. A
Cloudflare Email Worker (`scripts/cloudflare/siutindei-mail-fanout.js`)
bound to the catch-all forwards every message to the owner's inbox **and**
to `siutindei-board@<InboundMailDomain>`, preserving `To:`. SES stores raw
MIME under `inbound-raw/siutindei/` in the shared inbound bucket and
`inbound_email_handler` hands it to `board_mail.ingest_raw_object`, which
parses headers, text body and `text/*` attachments (PDFs are listed by
name only), masks PII and writes `mail#` rows plus per-mailbox unread
counters. Outbound copies are indexed as `direction=out`. Bodies expire
after 90 days.

DMARC aggregate reports (`Report domain:` / `report-type=dmarc`, including
the daily Google `rua` mail) are archived and are not a reply task. After
the mail row is written, `board_dmarc.ingest_message` reads `.zip`, `.gz`
and `.xml` parts (5 MB decompressed cap, DTD rejected) into
`dmarc#reports` rows rolled up by source IP, deduped on `org_name` +
`report_id`, and stores the XML gzip at
`board/{BOARD_KEY}/dmarc/{org}/{reportId}.xml.gz`. The thread gains
`dmarcReportIds` and `dmarcRecordCount`. Forensic `ruf` mail is counted
only. The hourly cache refresh runs `board_dmarc.evaluate` (no DNS, no
LLM) into `dmarc:summary`: 24 h / 7 day / 30 day totals, and findings
`own_sender_failing`, `unknown_source_failing`, `forwarding_noise` (info,
never a task), `policy_drift`, `new_header_from_domain`, `reports_silent`.
`own_sender_failing` also lands on Config gaps (`dmarc:{sender}`). The reason
names dkim, spf, and the disposition counts for the last-24h source IP with
the most failures. The next enabled evaluation drops that row when the
finding is gone, keeps one row per gap id, and leaves other gaps alone.
Turning the check off does not clear it. Today's review screen reads the
live list and leaves off a `dmarc:` row a fresh summary no longer reports;
a failed gap read keeps the compiled list, and a past date stays compiled.
The stored morning digest is unchanged. The on-screen preview follows the
live list.
A known auth domain counts as our mail when that check passed, or when it
failed and `header_from` is one of our sender domains; a failed
`amazonses.com` envelope with a foreign From is an unknown source. Unknown
sources under 5 messages in 7 days are info. With staff on, medium and high findings open one `security-analyst`
task (or `ciso` when that seat is inactive), deduped in `seen:dmarc`. A
summary older than 26 hours opens `summary_stale` instead. The daily review
stores the line and findings only. `security_dmarc_summary` reads the cache
and does not evaluate on a miss. `settings.dmarc` (`enabled`,
`knownSenderDomains`, `spoofAlertCount`, `silenceDays`, `expectedPolicy`)
is edited under Executive Board → Settings and gates findings only;
parsing stays on. The 07:15 HKT digest section is "reports received in
the last 24 h" because Google delivers the previous UTC day later that
morning.

Send path (off until `SiutindeiBoardMailSendingEnabled=true` and
DKIM / SPF / DMARC are in the zone): replies go out from the mailbox the
thread was addressed to; `mail_send` refuses a recipient that is not a
known `contact#N` alias or an own-domain mailbox (`recipient not sourced`) —
a raw address is refused even when it was already aliased, so an invented
recipient cannot reach Approvals. Recipients outside the allow-list always need an
Approval. The digest sends from `board@`, invoices from `billing@`, lead
relays and notifications from `hello@`, newsletters from `news@`. **Mail →
Send test email** (`POST …/mail/selftest`) checks SES `GetEmailIdentity` /
`GetAccount` and sends one message to the signed-in owner.

### 6.2 Meta

One Business-type app under the Siu Tin Dei Business Manager with a System
User token (`…-meta-token`) and app secret (`…-meta-app-secret`).
`GET/POST https://api.lx-software.com/v1/webhooks/meta/siutindei` and
`GET/POST https://api.lx-software.com/v1/webhooks/meta` are the callback
URLs. They are **non-JWT** routes: GET answers the verify
handshake (`SiutindeiBoardMetaVerifyToken`), POST checks
`X-Hub-Signature-256`, stores the message (full text, plus a masked copy)
and returns 200. Triage and media download run on `board_meta_after_ingest`,
not on the webhook. A message is stored once per message id, whichever
timestamp Meta reports on a redelivery, and an older message that arrives
late does not replace the thread's latest text. The owner reads threads on
**Messages** and opens a photo or file in a new tab; the link is signed for a
few minutes and is fetched by the attachment's reference, not its position.
Personas use `meta_list_threads` / `meta_get_thread`. They and a key without
`siutindei-pii` see a sender alias (`phone#N` for WhatsApp, `contact#N` for
a Page or Instagram sender), no display name, no handle, and text with
phone numbers and email addresses masked. A name typed inside the text is
not masked, the same as in mail. That key cannot read media, and the status
read leaves out the WhatsApp account ids and number.

Only a message delivered live is unread and triaged. Imported WhatsApp
history, and Page or Instagram messages older than 24 hours that the
hourly catch-up finds, are stored and linked to their organisation, and
nothing else: no unread badge, no task, no customer routing. The catch-up
reads recent Page and Instagram conversations, takes the customer from the
conversation's participants, and records the Page's own messages as sent.
A Page or Instagram sender's name is read from Meta once. A WhatsApp name
comes from the message, or from the phone's contact book when history
sharing is on.

WhatsApp uses **coexistence** so the owner's phone keeps the number.
**Messages → Connect WhatsApp** opens Meta's Embedded Signup for an
existing WhatsApp Business app number and passes the ids Meta reports to
the board, which reads the number back from Meta, subscribes the app to
its account and only then reports it as connected. It does not register
the number. The Meta app id and the signup configuration id are typed into
the console and kept in that browser. The ids can also be entered by hand
and get the same check. **Import history** asks first, then calls
`smb_app_data` for contacts and then history. A step Meta accepted is never
sent again, a failed step can be retried, two clicks cannot run it twice,
and a finished import is refused. The console does not show the history
error. When Meta answers that the number is not a WhatsApp Business app
number onboarded onto the Business Platform (Graph code 131000, subcode 10),
the stored reason is the recovery: offboard the number in WhatsApp Manager,
connect it again through Connect your existing WhatsApp Business app, accept
history sharing on the phone, and import within 24 hours. Retrying the same
connection does not make Meta accept it. A number already recorded as not
on the Business app is refused before that call.

A thread is matched to an organisation by phone number, or for a Page or
Instagram sender by the organisation's name, across every pipeline stage.
A matched thread does not get an automatic reply, whether the reply names
the thread or the number: the content marketer gets one catalog task, a
later message is added to the open task, and any reply waits for Approval.
A declined or suppressed organisation gets no task, and a reply never moves
an organisation backwards in the pipeline. WhatsApp `act` is only inside
the 24-hour window and only to the allow-list, otherwise an Approval
(optionally a template, or the `wa.me` link on the approval card, which
sends from the phone instead of the approval).
`meta_list_ig_media` (and `GET …/meta/instagram`) reads recent posts and
current stories on the connected account: id, time, type, permalink and
caption. `meta_relay_lead` mails the provider and the parent from `hello@`.
Page insights default to `page_media_view`, `page_total_media_view_unique`,
and `page_post_engagements`. Instagram insights default to `reach`,
`views`, and `profile_views`. A requested name outside the allow-list is
dropped and returned as `ignoredMetrics`; a fully retired set falls back
to those defaults.

### 6.3 Receivables and product analytics (Aurora Data API)

Listing plans, subscriptions, invoices and payments live in the
**siutindei** Aurora database (`scripts/siutindei/receivables.sql`:
tables `listing_plans`, `listing_subscriptions`, `invoices`, `payments`,
`listing_events_daily`; views `v_board_catalog_health`,
`v_board_organisations`, `v_board_activities`, `v_catalog_provider_counts`,
`v_funnel_daily`, `v_provider_pipeline`
written against the live siutindei Alembic schema). The product's own
`v_catalog_health` (Alembic 0032+, approved organisations only, integer
`has_*` counts) is not touched: `CREATE OR REPLACE VIEW` cannot change a
column type, so replacing it stopped the script at that statement and
left the later views and grants unapplied.
When `SiutindeiClusterArn` is set the stack enables the RDS HTTP Data API,
applies the script through the `AuroraDataApiSetup` custom resource
(construct id `SiutindeiDataApi`)
(`backend/lambda/siutindei_schema/`, packaged copy of the SQL) and a
15-minute scheduler `…-data-api-ensure` keeps both in place. `AdminApiFn`
gets `rds-data:ExecuteStatement` / `BatchExecuteStatement` and the DB
secret (`SiutindeiDbSecretArn` or name `lxsoftware-siutindei-database-credentials`).
Writes are limited to `invoices`, `payments` and
`listing_subscriptions.status`.

Invoice numbers are `STD-{year}-0001` with a unique FPS reference; drafts
write a PDF to `board/siuTinDei/invoices/`. `finance_match_payment` acts
only when amount and reference agree. Nightly `…-board-receivables-mirror`
(00:30 HKT) upserts issued invoices (`recv-inv-<id>`) and matched payments
(`recv-pay-<id>`) into the Siu Tin Dei statement book and removes `recv-*`
lines no longer desired; manual lines are never touched. Daily
`…-board-dunning` (09:00 HKT) opens D+7 / D+21 / D+35 accountant tasks
when staff is on, reminder Approvals when it is off.

### 6.4 Catalog import

`board_catalog_import.py` turns an accepted `catalog-micro-batch` or
`catalog-enrich` sheet
(§7.2; only fields listed in `verified_fields`, mapped through the
contract `catalog.typeToCategory` (siutindei `activity_categories` names), at most `maxOrgsPerImport` 20
organisations) into siutindei importer JSON. Verified `free_or_paid` /
`price_note` and parseable `opening_hours` become nested `pricing` /
`schedules` rows; a verified address without coordinates is geocoded
through the HK Address Lookup Service (district must match, 30-day
cache, fail-open, 4 s timeout, at most 3 live lookups / 12 s per sheet).
Every imported organisation always carries one activity (hours and
price stay optional). The micro-batch duty pauses after
`maxLowCompletenessDistricts` (3) imported districts sit below 50%
completeness (cached health only; a missing score is not “low”) so
`catalog-enrich` / describe can write 40-word EN + 繁中 copy for
**imported** organisation names only (queued sheets do not count).
District match uses the 18-district canonical name (`SHA TIN`,
`Sha Tin District` and `沙田` agree). One walk of the imported index
groups those rows and stops once every district has a describe batch,
so the duty does not re-read the index per district. EDB kindergarten
rows are skipped.
Enrich skips a district for 48 h after a failed/parked describe
(`createdAt`, so a revalidate tick does not extend the cooldown) and
opens a config gap after three failures. The duty also pauses entirely
while `needs_owner` catalog-enrich sheets are at `maxAwaitingImport`
(3). That pause is stored on the duty as
`enrich paused (N parked sheets)`, so the Staff tab shows the reason
and the tick does not re-log it as an unrecorded skip. The brief lists
each organisation's official URL (`eventRef.orgUrls`);
`research_fetch_page` on that task refuses any other URL, and when the
sheet has names but no URLs it refuses a page that mentions none of
them. A URL paired with an organisation name is refused when that page
does not mention the paired name. The comparison ignores scheme, `www`
and a trailing slash, and a listed URL with no paired name still has to
mention a listed name. Settings → Run catalog describe
(`catalog.enrichEnabled`, on when the key is absent) pauses new describe
tasks. A cancelled micro-batch claim is skipped for 48 hours, or after
three cancels in 14 days, and a cancelled describe counts toward the
three-failure gap for those 14 days. Cancels the board makes itself
(a stale duty, an unchanged resubmit, an unreadable review) do not count.
The scan reads the latest 1000 tasks in each status. The describe batch
is one fetch under the cap, so one bad link can be replaced. Toilets,
refuse points, and a link that names a different place from the
organisation are dropped before a task opens. The street address is not
used for that comparison. Only fetches stored as `ok` count toward the cap, and only
distinct normalised URLs; HTTP ≥ 400 and empty bodies return `error`
and do not burn a slot. A bulk import
HTTP 500 is recorded under a hash of the batch's candidate ids (order
does not matter). The next run of that same batch splits it without
re-POSTing the known-bad parent. A single
row is `closed` (with `closeReason`) only after a sibling batch in the
same run has succeeded. Before that close, a row that carried
`schedules` is retried once without them. When that retry imports, the
candidate is stamped `importNote: schedules dropped after HTTP 500` and
one `github_create_issue` Approval asks the importer to make
`activity_schedule_entries` inserts idempotent. The body reports the
retry, not a captured server exception. A rejected or executed Approval
with that title is not opened again; a pending one is refreshed. A close
that still 500s without schedules does not open that Approval. The close
opens one CTO `ops/catalog-bulk-500:{source}` task whose brief includes
the siutindei `requestId`. Both halves returning 500 with no success is an outage
when the importer is unreachable: rows stay approved and the next hold
retries. When a one-row remote dry-run or another source's import in the
last 24 h shows the server is up, half fingerprints are persisted, a
GitHub issue is proposed with the `requestId`, and the source is paused
(no 2 h re-hold and no `handle_job` re-enqueue of the same rows) until
that GitHub issue is closed. A rejected Approval clears the pause. An
executed Approval stays paused while the issue is open; a failed GitHub
state lookup stays paused. A later both-halves 500 while that issue is
still open re-arms the pause instead of proposing again, so the 2 h
re-hold does not POST a known 500 until the fix ships. A bulk import that imports nothing records
`error` on the result (the first batch error, or `imported 0 with no
batch error`). The importer matches `area_name` to the 18 districts
exactly, so `candidate_to_org` sends `board_hk.canonical_district` of
the candidate district (`TUEN MUN` → `Tuen Mun`; an unknown spelling is
sent as written). An organisation the importer reports as `skipped`
(already exists) counts as imported and its candidate is marked
`imported` instead of being re-sent every day. A `failed` `locations` /
`activities` result keyed by the organisation name stamps
`importRejects` / `importError` as `<type>: <message>` on that candidate
(an organisation-level error takes precedence), so a venue the importer
cannot place is visible on the row rather than silent. Places and
competitor candidates keep the query district when the
address also names it. They move only when the address names exactly
one other district (`North Point` is Eastern; `Central Plaza, Wan Chai`
stays Wan Chai), or when lat/lng sits in exactly one district circle.
One staff-tick pass (`catalog:redistrict:address-v1`) applies that rule
to rows imported earlier. Enrich sheets skip a candidate only when the
address names exactly one other district, and drop an official URL whose
cached fetch status is HTTP 4xx (a stored 5xx is left in place).
`board_crawl.fetch` retries once on a transient `OSError` (including
errno 16 wrapped in `URLError`) and does not retry a read timeout. Auto bulk-import passes `limit` =
`launchListingTarget` − venue-linked providers. The count is
`v_catalog_provider_counts.providers_with_venue` (one organisation, and
only when it has a location in a named district). Until that view is
cached, the cap uses the sum of district cells that are not
"No venue linked", which can count one organisation twice. A payload
without `providersWithVenue` still uses the provider total.
`settings.catalog.launchListingTarget` overrides the contract constant;
clearing it in Settings returns to that default. Three remote siutindei dry-run
errors on one sheet open a CTO `ops/siutindei-import-error` task and
surface `remoteErrorSheets` on the daily review; a later successful
dry-run clears `remoteErrorFirstAt` / `importError` so the next outage
starts a new clock. The owner
can also set `settings.catalog.microBatchEnabled` false while bulk
import fills toward `launchListingTarget` 1000. Enrich dry-runs
that would update existing organisations stay `validated`. Accept of a
catalog sheet skips the unverified-evidence hold so enrich briefs that
mention Fill/send still reach dry-run. A thin catalog sheet is returned
before the manager LLM call. When that task has a successful
`research_fetch_page`, address, phone, opening hours, and price listed in
`verified_fields` must occur on that organisation's own fetched page (full
text cached 7 days under both the requested URL and the final URL; the
400-character tool preview is the fallback). Address and phone that match
the imported record count without the page. The street number is the one
beside the street name, and a price needs every currency amount. A miss
moves the field to `unverified_fields`, adds an open question, and parks
the sheet as `unverified` without spending `revalidateAttempts`. The
thin-organisation rule still runs after that demotion when a fetch exists.
Identical coordinates (rounded to 5 decimals) are refused when the street
number and street name differ. A shop or floor on the same street is the
same building. A URL that is only a host root is not recorded as an
imported organisation. An enrich brief copies address, phone, latitude,
and longitude from the record and asks for description, ages, hours, and
price. Hours and price are verified only when the page shows them. A
catalog handoff records the published contact and points the seat at
`research_fetch_page` on the official URL. The brief has no email address
and does not name `mail_send`. The handoff is remembered on its own cache
row, so a long delivered list does not open a second task. ALS lookup
failures of any kind fail open.
Import authenticates as a
dedicated Cognito **importer** user in the siutindei pool
(`AdminInitiateAuth` / `ADMIN_USER_PASSWORD_AUTH`, secret
`…-board-importer-credentials`, IAM statement gated on
`SiutindeiUserPoolId`) and calls the product admin API
(`SiutindeiAdminApiBaseUrl`): presign `POST /v1/admin/imports/presign`, PUT, `POST /v1/admin/imports`. This
stack never writes Aurora in that path and no LLM runs. `catalog_import`
is `always_propose` (action class `catalog_import`) and refuses while
`SiutindeiBoardCatalogImportEnabled` is off; preview and local dry-run
work regardless. Owner `POST …/catalog/preview` (defaults to a remote
siutindei dry-run; `{"remote": false}` stays local), `…/catalog/import`,
`…/catalog/skip`, `…/catalog/requeue` and `…/catalog/reimport` are JWT-only (`owner_only` on
the public API). A remote Preview on an `awaiting_import` / parked
import sheet applies the same outcome as Accept (validate, collision,
or rejected), stamps `lastValidatedAt`, and
clears `importError` when the dry-run reaches siutindei. A parked
`invalid` / `rejected` sheet stays parked on `remoteError` so an
outage cannot un-park it; a non-parked sheet stays `pending`. The staff tick also re-validates a
`needs_owner` sheet parked as `invalid` or `rejected` after a remote
dry-run (at most once an hour, three attempts) so an upstream
siutindei fix is re-tested without a click; a transient `remoteError`
does not spend an attempt. After three still-parked retries the sheet
stays on **Attention** with an open question. Owner Preview
(including `{"remote": false}`) / Requeue reset the attempt counter.
`GET …/review` `headline.catalog` exposes `revalidateAttempts` on
each sheet row plus `revalidateExhausted`. Owner Import
refuses a stored collision without a live write; a stale preview is
refreshed in that request and the live POST waits for the next click
(HTTP API 30 s). A repeat import of the same task is 409 unless `force`
is set. Reimport force-sends an already-imported or partial sheet so
failed or previously omitted activity rows can create.

Bulk listing growth is `board_catalog_bulk.py` plus a candidate queue
(`BOARD#…#candidate#`). Official LCSD / EDB kindergarten / SWD child-care
feeds auto-approve; Places rows auto-approve only for public types
(park / playground / library / pool / museum). Places discovery does
not query kindergarten or child-care (EDB covers registered
kindergartens). Places / competitor names
matching `catalog.nameDenyTokens` (elderly, kindergarten, tutorial, day
care, and the 繁中 equivalents) are skipped at upsert unless the row's
`facilityKind` is the matching Places/EDB/SWD category (so a leftover
`places_kindergarten` row is not emptied by its own label). Commercial Places stay
`new` until the owner decides. Competitor rows auto-approve once Places
has filled a non-social website and a canonical district; an unknown
district is geocoded with a name-only Places search. A Places miss
stamps `placesTriedAt` and is not searched again for 7 days. A
Facebook-only URL stays `new`.
Daily 03:30 HKT `…-board-catalog-discovery` rotates
`discoveryDistrictsPerDay` (3) districts through Places (Enterprise,
30-day cache, `placesMonthlyCapUsd` 80), refreshes open data on Mondays,
and drops Places hours/phone after `placesTtlDays` 30. Monday refresh fetches LCSD / EDB / SWD, then ingests in-process when
the file fits one 500-row batch and queues a `board_catalog_bulk`
`ingest` job when it does not (today that is EDB; any later feed over
500 rows takes the same path). Owner Preview / Import of a large source
run those chunks before the dry-run. Official-source ingest still skips a listing-mirror hit so a sheet-imported
org is not re-queued. A failed Event enqueue of the next chunk writes
`phase: error` so Progress does not stay on `running`. A second Preview
or Scan while a job is `queued`/`running` (and younger than 6 minutes)
returns the existing job instead of starting another.
Open-data caches gzip to S3 `board/{BOARD_KEY}/opendata/{name}.json.gz`
with a Dynamo pointer (`fetchedAt`, `rowCount`, `s3Key`) so a large CSV
cannot blow the 400 KB item limit; a Dynamo `ValidationException` still
returns the fetched rows and logs `board_opendata_cache_failed`. The EDB
catalog cache is kindergarten-only (`keep_all` keeps every school for
outreach). An official fetch with empty `fetchedAt` or zero rows writes daily-review
gap `opendata-{source}` and a later success clears it. Owner
`GET …/catalog/sources`, `POST …/catalog/bulk/{source}/preview|import`
and `POST …/catalog/discovery/run` return `200 {queued}` and run on
`AdminApiFn` via `try_invoke_event` (HTTP API 30 s). Bulk live import
waits 20 s per siutindei hop (sync owner sheet import stays at 8 s so
the HTTP API cannot 504). A read timeout on one 50-org batch is a
`CatalogImportError`; later batches still run and the job finishes
`done` with `ok: false` plus the first batch error. A bulk job that
raises writes `phase: error` so Progress does not stay on
`running`. The listing mirror seeds once per invocation and skips keys
already present. Places `discover` caches every page count. Batches of
`maxOrgsPerBulkImport` 50. `GET …/catalog/candidates` accepts
`status` / `source` / `district` / `q` / `limit` / `cursor` and returns
`{candidates, nextCursor, total}`. Owner
`POST …/catalog/candidates/bulk` (`decision` approve|reject|close plus the
same filters, optional `before`, and `missingPlaceId`) and
`POST …/catalog/candidates/{id}/approve|reject` stay on the request.
Discovery and Progress **Close leftover competitors** both close leftover
`new` competitor rows with no `placeId` after 7 days. Discovery also
text-searches Places (20/run, including an unknown district) to fill
address / `placeId`. A miss waits 7 days (`placesTriedAt`) before the
next search. Open-data refresh runs on Monday **or** when a
source cache is missing/empty (so a Tuesday deploy still fills EDB).
Nav chrome (`Next`, `Page 2`, `«`) is stripped from listingsIndex names.
Writes are JWT-only except the GETs. Open-data URLs (LCSD pefac/sc/sp/cpr
+ CSDI parks/libraries, SWD CSDI + list-ccc.csv, EDB CSV) are verified
2026-09-18.
Competitor pages are names only — never descriptions or photos. An
`html.parser` pass drops nav / header / footer / script / style, then
known chrome labels (`Browse`, `Contact Us`, page titles such as
`Kids' Activities in …`) are skipped; HTML entities are decoded. A `listingsIndex` watch may carry an optional `district`;
ingest prefers an area slug on the page URL (`/area/tung_chung` →
Islands), then that watch district. City-wide index HTML is not mined
for a district. The product repo
still needs `place_id` / status / closure handling (out of this stack).
The product side still needs the `importer` group, the #502 fields and
`dry_run` on `POST /admin/imports` (deployment doc).

#### 6.4.1 Neighbourhood-first go-live (focus areas)

The owner launches one neighbourhood at a time — Stanley, then the rest
of Southern, then Hong Kong Island, then everywhere. `board_catalog_focus.py`
is the one place that knows the plan, and today it holds the data as Python
constants (the contract is unchanged): `AREAS` lists neighbourhoods (`id`,
`name`, `nameZh`, `district`, centre `lat` / `lng`, `radius` in metres,
`aliases` such as Chung Hom Kok / Tai Tam for Stanley) for the HK Island
districts; `FOCUS_AREAS_DEFAULT` is `("stanley",)`; `DEFAULT_FOCUS_DISTRICTS`
is the go-live order (Southern, Central and Western, Wan Chai, Eastern —
the contract `catalog.districts` rotation follows after it);
`FOCUS_QUERIES` are the Places searches; `FOCUS_KIND_CATEGORY` maps the
`places_class` / `places_sport` kinds those searches produce; `MANUAL_SOURCE`
names the owner-added bulk source. Moving these into
`contracts/board-staff.json` is a separate (red-zone) decision.
`settings.catalog.focusAreas` (area ids) and `focusDistricts` (18-district
names) move the focus: an absent key means the default, `[]` means no focus
(`focusDistricts: []` keeps the contract rotation order), `null` on
`PUT /settings` removes the key. Unknown ids are a 400 on PUT and dropped on
load. Membership (auto-approve, launch-gate bypass, discovery sweep) comes
from the focus areas plus an explicit `focusDistricts`; the default district
order only changes rotation order. Effects when a focus is set:

- **Sheets** — `create_next` issues one neighbourhood sheet per focus area
  first (`eventRef.areaId`, id `catalog:southern:stanley`, brief prefixed
  `CATALOG MICRO-BATCH Stanley (Southern)` plus a `FOCUS —` paragraph
  naming the aliases), then the district sheets in focus order. Enrich
  walks districts in the same order. `catalog_coverage.nextDistrict` reads
  `Stanley (Southern)` and the daily review Catalog line carries
  `go-live focus …`.
- **Discovery** — `discover_places` runs `board_catalog_focus_discovery.discover_focus_areas` before
  the 3-district rotation: `board_places.discover_area` sends each
  `FOCUS_QUERIES` text query (kids classes, art, music, dance,
  drama, STEM, language, playgroup, swimming, sports club, martial arts,
  gymnastics, tennis, indoor playground, playground, library) with a
  `locationBias` circle at the area centre and no `includedType`, cached
  for the Places TTL (≈ 17 × USD 0.035 per area per month). Places now
  return `location`, so every candidate carries `lat` / `lng`. A result
  whose address or point is outside the area (a Causeway Bay studio for
  "kids dance class Stanley") is dropped (`outside` in the log).
- **Candidates** — `upsert_candidate` stamps `area` (stored id, then
  address / name text incl. Chinese and aliases, then the lat/lng circle;
  `Stanley Street` in Central is not Stanley, and an area whose district
  disagrees with the row's district is ignored). Inside a focus area a
  Places / competitor / manual row auto-approves with a non-social website
  plus an address — hours are optional there (`focus_auto_approvable`).
  `GET …/catalog/candidates?area=stanley` filters by area.
- **Manual source** — `POST …/catalog/candidates` (key-allowed with
  `allowWrite`, not owner-only) queues one hand-sourced organisation:
  `nameEn` plus a `district`, an `area` id, or an address that names one;
  optional `nameZh`, `addressEn`, `lat` / `lng`, `phone`, `openingHours`,
  `officialUrl` (http/https), `category` (a product category or a sheet
  `type`), `descriptionEn` / `descriptionZh`, `sourceUrl`, `note`, and
  `status: approved` to skip the owner queue or `status: new` to stay on
  it even when the focus rule would auto-approve. `sourceId` is
  `manual:<hash of name|district>` so a repeat POST updates the row; a
  name already live in the product returns `200 {skipped}`. `manual` is a
  bulk source like `places` (Preview / Import on Progress).
- **Bulk import** — `_approved_for_source` orders focus-area rows, then
  focus-district rows, then the rest, so a capped import spends its room
  on the neighbourhood. `maybe_queue_auto_imports` schedules a
  `catalog_import` hold for the source with the most focus-area approved
  rows (limit = that count) even when the launch-target room is 0 and
  below the 50-row / 24 h gate. `GET …/catalog/sources` returns
  `focus {label, areas, districts, new, approved, imported, bySource}`;
  Progress shows it under the bulk sources heading.

## 7. Staff (background tasks)

`contracts/board-staff.json` defines fifteen seats. Each seat names one
of six operators (`growth`, `catalog`, `analyst`, `engineer`, `trust`,
`support`). An active member makes that operator id a task assignee. The
task copies one member: the seat whose id equals the operator when that
seat is active, otherwise the first active member in contract order.
Tools, brief, `reportsTo` and tier come from that member. The roster
keeps the seat row, so an inactive seat that shares an operator id stays
inactive for duties while a task can still use another active member.
Seat-override routes accept seat ids only, so `PUT …/staff/growth` is 404. Each seat
also has
`reportsTo` (a persona), `modelTier` (`desk` = stand-up model, `senior` =
deep-dive model), per-tool levels, a brief, optional `duties[]` (HKT cron)
and `isActiveDefault`. Default-on: `support`, `provider-success`,
`community-manager`, `business-analyst`, `data-analyst`. Inactive until
the owner flips them: `market-analyst`, `prospector`, `content-marketer`,
`growth-specialist`, `accountant`, `security-analyst`, `architect`,
`engineer-1`, `engineer-2`, `product-dev`.

Dual kill switch: `SiutindeiBoardStaffEnabled` (→ `BOARD_STAFF_ENABLED`,
fail-closed: only `1|true|yes|on` is on; set on both `AdminApiFn` and the
inbound-mail Lambda) **and** `settings.staff.enabled`. With either off,
`POST …/tasks` returns 409 `Staff is disabled`.

### 7.1 Task engine (`board_staff.py`)

- A task (`tasks#{id}`) has `assignee` (persona, active seat, or the
  operator id of an active member),
  `managerId`, `origin` (`event`, `duty`, `target`, `minutes`, `chat`,
  `owner`, `task`), optional `eventRef` / `actionId` / `parentTaskId`,
  `brief` (≤ 4 000 chars), `deliverableType`, `budgetUsd` (tier default,
  capped at `taskBudgetMaxUsd` 10), `slaAt`, `step`, `attempt`, `usage`,
  scratchpad and deliverable keys in S3, `evidence[]`, `lastReview`,
  `failureReason`.
- Statuses: `queued`, `running`, `waiting_approval`, `waiting_subtask`,
  `review`, `delivered`, `needs_owner`, `failed`, `cancelled`. A status
  is read through the `tasks#{status}` index with a cap (`limit`, 200 by
  default). A capped read walks the index newest first so a busy status
  (`delivered` passed 200 rows on 30 Sep 2026) returns its latest rows;
  output is still oldest `slaAt` first unless `newest_first`. The
  `eventRef` dedupes (`code-implement`, `code-review`, catalog
  micro-batches, duties) depend on this.
- `drain_queue` starts queued tasks while `running + review <
  settings.staff.maxRunningTasks` (default 3). Each step is a self-invoke
  (`internal: board_staff_step`) claimed with a conditional update so a
  duplicate delivery is a no-op. A step loads the scratchpad, renders the
  seat prompt plus the task frame, runs the tool loop with
  `ToolContext(kind="task", persona_id=manager, seat_id, task_id)`, and
  either continues (`task_note`) or finishes (`task_finish`). Limits:
  `maxStepsPerTask` 18, `maxIdleStepsPerTask` 3 note-only steps,
  `staffStepMaxSeconds` 150, step completion tokens 2500 (6000 for JSON
  deliverables, content-plan steps, and the last/idle step). Content-plan
  weeks are staged with `content_stage_items` (at most 6 items a call) and
  merged on `task_finish`. Inside a tool loop each OpenRouter read carries a
  hard wall clock (`wall_clock_seconds`): the loop budget left, never less
  than the socket timeout the floor rules granted, so a provider that keeps
  the socket busy cannot outlive the step. Meeting phases, owner chat,
  reviews, triage and intel calls set no wall clock and keep
  socket-inactivity semantics (a 100 s phase may run longer while bytes keep
  coming, as before 23 Sep). After a tool round, a staff step with less
  than `staffStepYieldSeconds` (60) of its budget left yields instead of
  making the final model call (`ToolLoopResult.yielded`,
  `board_tool_loop_yield`): the next step starts with a fresh 150 s rather
  than a deliverable-sized completion being cut by the wall clock and
  lost. A yielded step with productive calls resets `idleSteps` and
  increments `yieldedSteps`. Each tool round is written to the scratchpad
  before the next model call. A content-plan brief that names
  `web_sessions` / `web_conversions` / `web_gtm_status` has those reads run
  before the model starts, and `task_finish` cites the latest same-attempt
  ok call when the model omits it.
  `task_finish` argument cap 40k characters (other ops 8k),
  per-task budget, staff daily budget
  (`settings.staff.dailyBudgetUsd`, default 20). Daily-budget exhaustion
  re-queues the task; a per-task budget miss fails it. Transient OpenRouter
  errors retry once; 403/504 retry once with `provider.ignore` plus
  `allow_fallbacks`. 402 trips the `budget` breaker and parks further
  steps for 30 minutes (`openrouter credits paused`); evaluate auto-resets
  that trip after the pause if `GET /api/v1/credits` shows
  `total_credits - total_usage > 0`. `drain_queue` also skips while the
  pause is active. Catalog micro-batch / enrich duties skip while
  `budget` is tripped.
- `task_finish` validates `evidence` against call ids recorded in the
  task (no evidence + high confidence → medium + `no_evidence` flag),
  writes the deliverable, records the step before review so a late write
  cannot overwrite the verdict, and invokes `board_staff_review`.
  `status: blocked` parks the task `needs_owner` only with block evidence
  (a refused tool call or a tripped tool breaker on this task). Without
  that evidence a `blocked` finish that carries a deliverable is
  downgraded to a normal review (`board_task_blocked_downgraded`, the
  result carries a `note`) instead of being refused — a refused finish
  made seats repeat the same call 20–30 times a task. A `blocked` finish
  with no deliverable is still an error that tells the seat to finish
  without a status and say what it found. `summary` strips a leaked
  `!function_call:` prefix.
- **Manager review**: the manager persona (`seat.reportsTo`; the chair for
  persona tasks; CFO when the CEO is the assignee) returns `accept` or
  `return`. Accept → `delivered`; a linked action is closed with
  `closedBy: staff:<taskId>`. Return → revision (`maxRevisions` 2, notes
  appended to the scratchpad, `stepClaimed` reset) then `needs_owner`.
  Owner overrides via `POST …/tasks/{id}/review`. An unreadable review is
  asked once more and is not counted as a return. If it is still unreadable,
  a duty or target task is cancelled and any other origin is marked failed.
  The same deliverable submitted again after a return is closed before
  another review call: a duty or target task is cancelled, and any other
  origin goes to `needs_owner` without another revision. A duty or target
  task still `needs_owner` or `failed` for three days after it was parked
  (`updatedAt`) is cancelled by the staff tick (before duties run). The
  headline pack reports `tasks.staleDutiesClosed` and `tasks.staleDutyBriefs`.
  Import phases waiting on Import or Skip stay open. The next step's frame
  keeps the twelve newest tool results, oldest first, with the full call id.
- **Help**: a seat lacking a tool calls `task_request_help` once
  (`maxHelpRequestsPerTask` 1, `helpDepthMax` 1). The manager's `staff`
  level parks an Approval (`propose`) or starts a child task (`act`,
  `origin: task`). Parent goes `waiting_approval` → `waiting_subtask`; an
  accepted child writes its memo plus `EVIDENCE: callId (op)` lines into
  the parent scratchpad. A wait older than `waitingExpiryHours` 24 resumes
  with no answer. Cancel / retry of the parent cancels open children.
- **Retry** (`POST …/tasks/{id}/retry`, for `failed` / `needs_owner`)
  re-queues the same brief, resets usage and increments `attempt` so step
  rows are namespaced. Refused for an inactive seat or a closed action.
- **Tick** (`…-board-staff-tick`, every 5 minutes, `internal:
  board_staff_tick`; also **Staff → Run staff tick now**, which queues the
  same work via a 2 s Event invoke): one-time autonomy-defaults migration
  (`staff.modelBySeat.content-marketer` =
  `qwen/qwen-2.5-72b-instruct`, `holds.catalog_import` 2 unless a ramp
  override exists; recorded in the `autonomy_defaults` state row so later
  owner edits are never re-applied) → expire stale holds → evaluate
  breakers → execute due holds (a failure in either of those two stages
  aborts the tick before duties, drain, and stuck recovery; other stages
  log and continue) → expire pending approvals that carry
  `autoRejectAt` and are due (`approvalExpiryHours` 168; legacy rows without
  the stamp are left for the founder) → schedule one auto bulk-import
  hold when `catalog.autoImport` is on and a source has ≥
  `catalogAutoBulkMinApproved` 50 approved rows (or any approved rows
  when the last import is older than 24 h), capped at
  `launchListingTarget` minus cached providers → cancel a failed duty
  when a newer task shares its duty key (trailing `:YYYY-MM-DD`
  stripped; `closedBy: board_staff:superseded`, no `failureReason`; the
  `failed` then `needs_owner` scans run first and parked catalog import
  sheets are skipped) → run due duties →
  expire help waits → drain queue → stuck sweep (a claim older than the
  Lambda timeout is retried once, then `stuck`; `review` older than
  `staffTaskStuckSeconds` 900 is re-reviewed once, then `needs_owner`) →
  every 6 h sweep stale `board/*` branches.
- **Actions → staff**: minutes actions carry an `assignee`; the chair sees
  the active seat roster in synthesis. Assigned actions go through the
  chair's `staff_assign` level (`propose` → Approval; `act` → task). Any
  open action can be handed over from **Next actions → Hand to staff**
  (`POST …/tasks` with `actionId`; 409 if already worked). A meeting
  action whose brief is a Facebook group, Xiaohongshu or in-person post,
  or whose done line needs a tool the assignee does not have, is refused
  and left in the minutes. A rejected inbound reply (`meta_reply_dm`,
  WhatsApp, comment, or `mail_reply`) cancels that event task.
- Per-seat step models: `settings.staff.modelBySeat` (Staff tab → Step
  model), falling back to `limits.stepModels` then the tier model.
  Default: `content-marketer` → `qwen/qwen-2.5-72b-instruct` so Sunday
  content planning skips the DeepSeek / Novita route (written once by the
  tick migration; the owner can change or clear it afterwards). A 403 or other
  retryable OpenRouter error retries the same step once on the other
  `stepModels` entry unless the seat has an explicit `modelBySeat`
  pin (then the retry stays on that model); a 402 re-queues the task
  and trips the budget breaker. A 402 carried inside an HTTP 200 body
  does the same, including when that body also holds partial text: the
  staff queue stays paused for 30 minutes.

### 7.2 Duties

Seat `duties[]` run from the tick when `settings.staff.dutiesEnabled` is
on (`board_duties.run_due`, last run in `dutymark#`, "due if the last run
is before the most recent scheduled time" so a missed tick is tolerated):
business-analyst weekly KPI (Mon 08:00 HKT; Siu Tin Dei only), accountant
month-end (1st 09:00) and weekly aging (Thu 09:00), security-analyst
weekly triage (Tue 09:00), data-analyst attribution (Mon 10:00),
architect backlog grooming, content-marketer `catalog-micro-batch` (08:00,
12:00, 16:00) plus `catalog-enrich` at :30 of those hours (seat has
`research: read` for official pages and `web: read` for GA4; catalog
duties must use `research_fetch_page` and must not `task_request_help`
for `web`), review-headline duties. The hourly cache refresh also diffs
CloudWatch ALARM names and new security / GitHub alert ids into
architect (or CTO) and security-analyst tasks.

## 8. Boundaries: holds, ramp, breakers

### 8.1 Action classes and holds (`board_holds.py`)

Every write op is classified into an **action class** (with a finer
`classKey`): `internal` (board / staff / task ops, GitHub issue ops,
proposals, draft invoice, record / match payment), `inbound_reply:{channel}`
(replies to mail, comments, DMs, WhatsApp, reviews), `outbound_known`
(send / forward / invoice / reminder / lead relay to allow-listed or
`replied`+ recipients), `cold_outreach:{prospectType}`,
`publish:{channel}` (posts, stories, release notes, `content_publish`,
`newsletter_send`), `spend:meta`, `code_staging`, `code_production`,
`code_close`, `catalog_import`, `never`.

`settings.boundaries.holds` gives hours per class (defaults: internal /
inbound_reply / outbound_known 0; cold_outreach / publish / spend /
code_close 24; code_staging 12; code_production 0; catalog_import 2).
A stored `holds.catalog_import` of 0
is treated as 2 unless `holdOverrides.catalog_import` is set (including
an explicit 0). The default lives on `holds.catalog_import` so the trust
ramp can still promote (`holdOverrides.catalog_import` 0) and demote
(pop the key → back to 2 h). Overridden per `classKey` by the trust ramp. When a call
would **execute** (`act`, no guard reason) and the hours are non-zero, it
is stored as a `holds#` row (`scheduled`, `executeAt`) and the model is
told it is scheduled unless the founder vetoes. Quiet hours
(`boundaries.reply.quietHoursHkt`, default 22:00–08:00) push `executeAt`
to the next 08:00 HKT. The staff tick evaluates breakers, then
`expire_stale`, then `execute_due`. `execute_due` claims each due hold and re-checks
level, `act_guard`, breakers and the tools kill switch before running it;
failures are recorded, not retried. `mail_reply` holds fail with "thread
changed" if a newer inbound message arrived.

`ToolOp.validate` ("would this succeed if executed?") runs **before** the
hold is created. The three mail write ops validate through
`board_mail.validate_outgoing` (the same `outgoing_plan` the executor
uses), so a `mail_send`, `mail_reply`, or `mail_forward` to an unknown
alias or a thread with no inbound message, or a `content_publish` slot in
the past, are returned to the model as an `error` it can correct,
instead of becoming a scheduled hold that fails hours later and shows up
on the owner's **Scheduled** list.

An **Approval** is "the founder must say yes"; a **hold** is "the founder
may say no". They stay separate lists (**Approvals** and **Approvals →
Scheduled (veto to stop)**). When staff is on, `always_propose` publish
ops become 24 h holds, except the three that post to Facebook or
Instagram. `code_production`, `code_close` and `catalog_import` stay
Approvals until the founder saves Hold or an eligible Do. Hold uses that
class's window when it is above 0. Code, production's window is 0, so
Hold leaves it as an Approval, and approving it counts toward Do.
An eligible Do runs the write, including a staging merge that would
otherwise wait as a proposal. Today's rule on staging stays the 12-hour
hold. The three Facebook and Instagram posts stay Approvals at every right.

**Founder gate for Facebook and Instagram (`board_publish_gate.py`).**
`content_publish`, `meta_propose_post` and `meta_propose_story` are
Approvals at every level, with staff on or off. `holds.publish`,
`holdOverrides.publish:*` and the trust ramp do not open the gate, and
the publish functions refuse every actor but the owner. Comment replies,
DMs, WhatsApp, ads, boosts, store release notes and the newsletter are
not part of the gate and keep their own rules.

- The Approval shows the post as it would go out: the pictures, the
  caption, the channel the item is posted to and the slot. The preview
  carries a digest of the channel, pillar, copy, hashtags, template,
  card fields and link path, and of the slides when the item has any. A
  carousel shows every slide in order and says that all are posted.
- Approving before the slot creates a hold at `slotAt` stamped
  `approvedBy`. Approving within two minutes of the slot, or after it,
  publishes at once. `validate_publish` still refuses a slot more than
  a day old.
- A decision is refused when any open card for the item shows a digest
  other than the row's. Pending cards are redrawn and a fresh Approval
  is opened. An owner edit in **Content** redraws the pending cards, so
  the owner's own edit does not cost a second click.
- At the slot the hold runs as the approving owner when the digest still
  matches what was approved, the tool level still allows `propose`, the
  kill switches are on and no breaker is tripped. A lower level does
  not cancel an approved post. A changed row goes back to Approvals. An
  owner edit keeps the approval only when nobody else changed the row
  first. An approved post is not counted on the trust ramp.
- A publish hold without `approvedBy` (created before the gate) is
  turned into an Approval when it comes due, and nothing is posted.
- Rejecting marks the calendar item `vetoed`; a note is kept as an
  unconfirmed lesson for the seat without a model call. An Approval
  that expires marks the item `vetoed` without a lesson. A failure sets
  the item to `failed` with `lastError`; **Send for approval** in
  **Content** opens a new Approval.

### 8.2 Trust ramp

`ramp#{classKey}` counts executed actions and vetoes over a rolling
14-day window. Recent entries are `action`, `edit`, or `veto`. A class
key is **eligible for promotion** when its last 10 entries are clean
unedited `action`s and the 14-day veto rate is ≤ 2 %. An `edit` breaks
that streak and does not increment the veto rate. Promotion is suggested
on the daily review and confirmed by the owner
(`POST …/ramp/{classKey}/promote`). Demotion (veto rate > 10 % over the
trailing 20 actions and vetoes, ignoring edits, or a breaker) is
automatic. It clears a Do on the exact key and the hold override. Edits stay in the log so they
still break the promotion streak, and they do not push an action out of
that window. One veto of a promoted key clears that key's hold override and
a Do stored on that exact key. Ask and Hold stay. A right stored on the wider
class stays, and it stops applying to the vetoed key until that key is
eligible again. Stand-up `boundarySuggestions` that would promote an
ineligible class are dropped; tightening suggestions stay.

`settings.phase2.decisionRights` is optional. A blank class keeps today's
hours. `ask` waits for founder approval and is never executed on its own.
An unedited Ask or blank approval stays off the ramp, so a class left on
Ask does not build the streak. An approval decided by the system, including one the sweep expires, is not a
founder rejection, so the listing sweep asks again. A promotion the review
page opens does not count on the code-production streak. A member bulk import
follows the listing-import right. A Hold or Do approval counts when that
class's window is 0, because no hold runs. Today's rule on code close and
listing import stays an approval and does not count. `hold` waits at least that
class's own window (`holds[actionClass]`, so catalog import stays at 2 h
rather than the global 24). `do` runs immediately only after that class
key is eligible; until then the hours stay as they are. Eligibility needs
ten trailing clean actions inside the 14-day window and a veto rate at or
under 2%, so a quiet fortnight drops Do until the window fills again.
The founder can save `do` early. A veto before it takes effect does not
clear it and does not trip the class breaker. One veto once Do is in
effect, or once a hold override is already 0, clears that key's override
and a Do stored on that exact key, and trips the class breaker. Ask and Hold
stay. A right stored on the wider class stays. It applies again when the key is
eligible, and that eligibility clears the class breaker. Publish has no
`do`: the Facebook and Instagram gate still applies, and a saved publish
`do` is dropped. An unedited Ask or blank approval stays off the ramp. A
Hold or Do approval on a class whose window is 0 records `action`. An
edited approval records `edit`.

### 8.3 Breakers (`board_breakers.py`)

Evaluated on every tick and checked in `execute_call`: `class:{classKey}`
(ramp demotion), `channel:{channel}` (a reply or post whose thread
triggers escalation keywords within 24 h), `budget` (staff spend ≥ 80 %
before 12:00 HKT pauses `senior` work; ≥ 100 % flips
`settings.staff.enabled` off), `tool:{toolId}` (≥ 10 errors in an hour),
`outreach` (7-day bounce rate > 5 % or complaint rate > 0.1 % over ≥ 50
sends). A `tool:` breaker counts `error` calls only; `refused`, `held` and
`pending_approval` do not count, and neither do `research_fetch_page`
results about the *page* rather than the tool (HTTP ≥ 400, empty body,
blocked host, wrong content type), which are stored with
`errorCause: page`. A seat that keeps hitting such a page is told
`already failed on this task (…)` and the URL is not fetched again on
that attempt; `board_crawl.fetch` follows one `<meta http-equiv="refresh">`
stub (LCSD pages) to a public host before giving up on an empty body. Tripping writes an owner update so the next stand-up sees it;
reset from the review page (`POST …/breakers/{name}/reset`). A failed
channel or action-class lookup is fail-closed: the write is refused with
`breaker check failed` (`channel:unknown`) instead of being allowed through.

## 9. Triage and daily review

### 9.1 Triage (`board_triage.py`, `board_policy.py`, `board_templates.py`)

With both staff flags on, inbound `siutindei.com` mail (not own-domain,
not `Auto-Submitted` / `List-Unsubscribe` / `Precedence: bulk` / DMARC
`rua=` reports to `dmarc@` or `Report domain:` subjects), Meta
events and newly seen store reviews create `origin: event` tasks for
`support` (parents), `provider-success` (providers / prospects) or
`community-manager` (comments, reviews). One open task per thread; a new
message appends to that task's scratchpad. `classify_text` runs a keyword
pass (`boundaries.escalation.keywords`, English and Chinese), a prospect
domain lookup, then one `desk` JSON call cached 7 days; model failure
escalates. Escalations create the task as `needs_owner` and send the
`ack_escalation` template. Finance and phishing mail route to `accountant`
/ `security-analyst`. Mail that needs no reply is archived with
`ARCHIVED — no action:` and does not increment unread (the inbox and the
overview badge hide archived threads; open **Archived** to see them). A later
human reply on that thread clears `disposition` and returns it to the inbox
even when the subject still says `Report domain:`; an Auto-Submitted bounce
on a live conversation does not archive the thread. Recipient local-parts
(`dmarc@`, `postmaster@`) are only treated as bulk when they are on an
own-domain mailbox. A static ignore list
(`board_data/inbound_ignore.json`, helpers in `board_inbound_ignore.py`)
drops named senders before triage while staff is on: mail is archived with
`ignored sender <id>`, and live WhatsApp / Page / Instagram threads clear
unread with the same reason and open no staff task. Imported Meta history
is not ignore-mutated so prospect linking still runs. Entries are emails
(`hello@…` or `@domain` for that host only — not subdomains), Instagram/Page
handles, display `names` (alphanumeric match, for Page senders without a
username), WhatsApp phones (exact E.164), or Meta `senderIds`. Graph profile
fill requests `username` for both Page and Instagram. The seed entry is
`evolvesprouts` (`@evolvesprouts`, display name `Evolve Sprouts`,
`@evolvesprouts.com`). A missing or invalid JSON file logs a warning and
behaves as an empty list. Settings can add senders
(`boundaries.inboundIgnore`). A line starting with `@` is a handle, including
a handle with a dot. A line with a name before `@` is an email. Any other
line is a Page or sender name. Saving keeps phones, sender ids, and entries
that store them. Those entries add to the file. A live message with no typed text opens no
reply task and does not clear unread.

A reply to a person uses the language of the new part of that message,
not a signature or a quoted thread. Three or more Chinese characters,
including the Hong Kong extension block, is Chinese, as is any Chinese
when there are no more Latin words than characters. Simplified-only
characters have to outnumber Traditional-only ones; shared Traditional
characters such as 里, 后, 松 and 云 are not Simplified markers. Any
other Chinese is Traditional, and everything else is English. A later
message replaces that instruction on the open task, including a catalog
task for a known organisation. Posts, ads and catalog imports stay
Traditional Chinese.

Reply policy is enforced as an `act_guard` on the reply ops: quiet hours
(→ hold to 08:00), per-thread and per-channel daily caps, forbidden
promises (refund amounts, guarantees, holding a place), foreign contact
details, and sensitive intents without a template become Approvals with
the reason.

### 9.2 Daily review (`board_review.py`, `board_lessons.py`)

`…-board-review-compile` (07:15 HKT) writes `review#{date}`: headline
counts and narrative (business-analyst duty), holds due in 24 h,
escalations with the suggested reply, a sample of `reviewSampleSize` 8
executed hold-0 actions, breakers, ramp suggestions, assisted content
packs, market changes, engineering / staging state and boundary
suggestions. `…-board-review-send` (07:30 HKT) emails it from
`board@siutindei.com` to `settings.review.digestTo`, inlining every
section; only `send_digest` calls GitHub for the staging section.
`GET …/review` does not call the model. When today's snapshot is missing
it builds the deterministic memo and stores it, so the next open does not
rebuild it. The 07:15 compile overwrites that snapshot and may call
OpenRouter when `phase2.memoModel` is on (off by default). A draft that
misses the stop line, aside from a trailing period or quote, or exceeds
250 words is discarded, and a thinking call gets the usual token headroom.
**Daily review** is
the default board section once staff is on.

Corrections become **lessons**: a veto, a manager `return`, or **This was
wrong** on a sample row drafts a one-sentence instruction (`lessons#`,
`confirmed=false`). Confirmed lessons are injected into that seat's or
persona's prompt under "standing instructions" (`lessonsPerSeatInPrompt`
12): the newest 12 confirmed ones among that seat's last 400 lesson rows,
so a run of unconfirmed drafts does not push confirmed lessons out.
Pending approvals whose `autoRejectAt` falls inside the next 48 hours are
stored as `expiringApprovals` and folded into the digest holds section.
When one expires, the resume note says it expired without a decision.
A class veto for the same subject and class inside one hour updates the
open lesson draft instead of adding another. A single veto still drafts
its own lesson. The manager review flags `claimed_action_unverified` when
the deliverable or summary says a mail was sent, a post was published, or
a prospect was qualified, and no matching tool call succeeded. A future
plan, a negation, and "published contact" are not those claims. The flag
is cleared when a later review has the successful call. Catalog sheets
and the review headline are not parked for it. Other tasks park an accept
as `needs_owner`.

## 10. Growth engines

### 10.1 Market intelligence (`board_intel.py`, `board_watch.py`, `board_crawl.py`, `board_opendata.py`)

Owner-maintained watchlist (`competitor`, `directory`, `media`,
`analogue`, `event-source`, `listingsIndex`; URLs, optional district,
app ids, social handles). Daily crawl
(`…-board-intel-crawl`, 03:00 HKT, 40 pages per invocation with a cursor,
`crawlMaxPagesPerRun` 200, 1 request/s per host, robots.txt honoured,
UA `SiuTinDeiBoardBot/1.0 (+https://siutindei.com/bot)`, private /
link-local hosts refused, digests ≤ 6 000 chars stored under `intel/`)
normalises text before hashing so counters and dates do not create false
changes; each change writes a `changes#` note with `watchName`, the URL,
and a one-line summary when the desk finds a real difference (a summary
that says nothing changed is skipped). The weekly brief bullet is
`{name}: {summary} ({url})` when a name is known: the live watchlist
name for that `watchId` wins, else stored `watchName`, else the summary
and URL alone.
Monday 04:00 HKT (`…-board-intel-weekly`) runs discovery (fixed EN / ZH
target queries through `research`). A new host is filed as `candidate`
only when the title or snippet reads as a catalogue of many providers'
children's activities (`looks_like_competitor`: directory, marketplace,
or a find/browse activities listing). Organiser nouns are judged on the
title, including plurals, school, camp, and centre, so a snippet that
names partner studios does not reject a directory. "Classes in Hong Kong"
alone is not a catalogue signal. Discovery stores the title and snippet
that passed. A candidate seen in two weekly runs is promoted to
`competitor` when that stored text still passes, including when the
stored name is only a brand or the host. `skippedNotCompetitor` counts
each skipped host once per run. Results whose title reads as an
editorial round-up — `looks_like_media`, EN "N best / things to do /
this weekend" and ZH 好去處 / 推介 / 攻略 / N個 — are skipped, as are
parenting and travel media hosts in `IGNORED_DOMAINS`. `DELETE
…/watchlist/{id}` also records the watch's hosts in the `watch:suppressed`
state row so discovery does not re-add them; `GET …/watchlist` returns
`suppressedHosts`, `POST` / `DELETE …/watchlist/suppressed` `{hosts}`
edit the set, and an explicit `POST …/watchlist` for a suppressed host
clears it. The run also starts a `senior` brief task for
`market-analyst`; the brief's JSON block writes `cache intel:gaps`
(consumed by outreach), CPO `later` actions and intel prospects. Open
data: FEHD licensed premises and EDB schools (`edb_schools(..., keep_all=True)`)
mapped to districts by `board_hk.HK_DISTRICTS`. Large open-data payloads
live on S3 with a Dynamo pointer (see §6.4). **Market** section.

### 10.2 Prospecting and outreach (`board_prospects.py`, `board_prospect_identity.py`, `board_outreach.py`, `board_places.py`, `board_sequences.py`, `board_targets.py`)

Prospects (`provider`, `venue`, `community`, `school`; `restaurant` and
`media` are discovered and scored but `parked` until the owner enables the
type) are deduplicated by registrable domain, E.164 phone or Places id,
and by normalised name plus a known canonical district (the catalog
`listing_key`). A trailing venue in parentheses, after `@`, or after a
dash that names a district, is not part of that name, so a Stanley Plaza
branch matches the ingested Stanley Plaza Studio listing of the same
brand in that district. A name with no district stays its own row. A new website
replaces the stored one and is indexed; the previous address is kept under
`raw.otherWebsites`. The same name in another district stays a second
prospect. A new row is not written when the listing mirror already has
that key or a `geo|` key for the coordinates, or when
`v_board_organisations` has the same normalised name. The view is one row
per approved organisation per activity district (the same approval gate as
`v_catalog_health`, and only organisations that have an activity), so a
second branch is a skip and an abandoned sign-up is not. A district on
both sides must match. An unknown prospect district skips only when
exactly one organisation has that name. `upsert` returns an outcome whose
row is absent on a skip; the reason is `already in siutindei`. CSV import
lists `skippedNames`. The owner can send `force: true` (the pipeline
checkbox, or a `force` column) to add the row anyway. A Data API failure
is cached for 15 minutes, still creates the row after the mirror check
misses, and logs `board_prospect_org_lookup_failed`. The organisation
cache is stored in parts under the DynamoDB item cap; a write error does
not fail the upsert or the rest of the hourly refresh. They are
scored against `boundaries.outreach.fitRubric` by one `desk` call, and
`qualified` at ≥ 60. Contacts are business addresses only (`info@`,
`hello@`, `enquiry@`, …) found on the prospect's site or Places data;
personal addresses are never used unless the owner allows them. Google
Places (New) usage is capped at `placesMonthlyCapUsd` 80 and cached 30
days (`…-google-places-key` secret).

Sequences per type (`sequence#{type}`, EN / ZH steps at D+0, D+4, D+10,
`outreachMaxTouches` 3) send from
`partnerships@{SiutindeiBoardOutreachSendingDomain}` (default
`partners.siutindei.com`; the stack always creates that SES identity, and
`scripts/sync-ses-sending-dns.py --retry` republishes the current Easy DKIM
CNAMEs and MAIL FROM records to Cloudflare after a DKIM `FAILED`, which SES
never re-checks on its own) with `Reply-To` on the main domain so replies
enter triage, an HTTPS-only RFC 8058 `List-Unsubscribe`, configuration set
`lxsoftware-admin-siutindei-outreach` → SNS → SQS
`lxsoftware-admin-siutindei-outreach-events` → `AdminApiFn` event source
mapping (`reportBatchItemFailures`). Hard bounces and complaints write
`suppress#` rows; a reply moves the prospect to `replied` and opens a
`provider-success` task; "unsubscribe" in a reply suppresses. Public
`GET/POST /public/outreach/unsubscribe/{token}` (HMAC token from the
`…-link-signing-key` secret, rate-limited) suppresses without a JWT.
First touches are `cold_outreach:{type}` holds until the ramp promotes
the class. `outreach_send` re-checks stage, suppression, cap, breaker,
identity verification and quiet hours at execution. Its hold or approval
carries an email preview (`kind: "email"`: sender, subject and the
rendered step) so the owner reads the draft on the same card as a mail
draft. The recipient there is the organisation name and its `contact#N`
alias; the address itself is on the prospect in Pipeline. The preview is
rendered when the hold or approval is created; the send renders again
from the sequence as saved at that moment.

Daily `…-board-targets` (08:00 HKT) compares qualified prospects this
ISO week with `boundaries.outreach.targets.qualifiedPerWeek` (missing stays
15; 0 opens no qualify task). The owner sets it in Settings → Partnerships
(0 to 500). A blank field saves as 15.
and opens `prospector` tasks for the shortfall and for due touches.
After two finished qualify tasks (not cancelled ones) that each stored
fewer prospects than they were asked for, no qualify task opens that day
or the next day. The day after that, one can open again. The
qualify brief names the shortfall, lists prospects already on file, asks
for at most 8 new candidates in the shortfall districts, and tells the
seat to upsert, score the returned id, and move on when the result
reason is `already in siutindei`. The seat finishes with a table copied
from the tool results. Cached `intel:gaps` are limited to those
districts. `outreach_list_prospects` accepts a district filter.
`outreach_upsert_prospect` refuses a name that brackets a different
district; an address that names exactly one district replaces the
district argument. Scoring still qualifies at 60. Stored Places rating,
review count, types, source, and category are passed into the scoring
payload. A contact lookup that fails returns the score with
`contact: lookup failed`. `host_is_blocked` retries a busy resolver
(errno 16, EAGAIN, EINTR) once and then fails closed. Any other `OSError`
from name resolution is a blocked host. Progress reads the same weekly
`qualifiedPerWeek` number. The daily send cap starts at 20
and rises by 20 every 7 days to 100 while complaint rate < 0.1 % and
bounce rate < 5 %. **Pipeline** section (funnel, table, drawer, CSV import,
sequences editor, stats). The table's All view omits `suppressed`;
choosing that stage still lists merged and suppressed rows. The table
shows the neighbourhood (Stanley) between district and score. The district
box matches a partial district or neighbourhood name, so Sou lists Southern
and Stanley lists that neighbourhood. The staff list takes the full district
name. A stored neighbourhood is shown only when it still belongs to that district.

### 10.3 Content (`board_content.py`, `board_content_brief.py`, `board_content_render.py`, `board_creative.py`, `board_creative_photo.py`, `board_pictures.py`)

Sunday 18:00 HKT (`…-board-content-plan`) a `senior` `content-marketer`
task plans the week from `boundaries.content` (pillars, voice, per-week
counts, windows 10:00 / 20:00 HKT, assisted channels). The social sentence
is built from `content.perWeek`. The duty is skipped when facebook,
instagram, instagram_story, and seo are all 0. It stages items
with `content_stage_items` and `task_finish` merges them into the JSON
deliverable, which writes `content#` rows.

**The owner sets the plan in Settings → Content plan.** The card edits
`perWeek`, `pillars` and `voice` and saves them with the owner-only
`PUT /settings`, sending only `boundaries.content`. `PUT /boundaries`
does not accept `content`. A count is 0 to 50 and there are at most 20
pillars. `perWeek` is keyed by channel id. `perWeek` is a wire map field,
so a channel id such as `instagram_story` is stored as sent.

**The brief is grounded in the catalog (`board_content_brief.py`).** The
task brief is capped at 4,000 characters. It carries the standing voice
(a parent in the neighbourhood, writing to neighbours), the first 600
characters of `content.voice`, the card fields, and the rules, then the
real listings: imported candidates in the focus areas
(`catalog.focusAreas`), one line each, in an order that rotates by ISO
week so a long catalog is covered over several weeks. Performance, the
last readout and the school holidays follow while room remains. Listings
added by hand in the admin console are not in the brief; only the
board's imported candidates are.

**Every item is checked before it is saved.** `content_stage_items` and
the delivered plan both run `board_content_brief.screen`. A refused item
is not saved; staging returns it under `rejected` with the reasons so
the seat can fix it in the same task. The checks are deterministic:

| Check | Refused when |
| --- | --- |
| Script | A character is Simplified-only (in GB2312 and not in Big5-HKSCS), or Stanley is written 斯坦利. |
| Product claims | The copy says families can book, sign up, or use an app. The site is a directory. |
| Link | `linkPath` is not a path on the product site (`/activities`, `/activity`, `/search`, `/about`, with an optional locale). |
| Copy locale | `copyEn` contains a `siutindei.com` URL on `/zh-HK`, or `copyZh` contains one on `/en`. |
| Headline | A social item has no `fields.title`, the title is over 70 characters, or `fields.titleZh` is over 26. |
| Grounding | A `spotlight`, `photo` or `prints` card, as the item or as a carousel slide, does not name a catalog listing in `fields.listing`, or any card names a listing that is not on the site. A `prints` card may name several as a list. Skipped while the catalog is empty. |
| Repeats | The same channel carried the same headline in the last 14 days, or earlier in the same plan. |
| Slides | The item is not an Instagram feed item, has fewer than 2 or more than 6 slides, a slide's template is unknown, or a slide's text fails the script, claim or headline checks. |
| Pictures | A `photo` or `prints` card names no picture, names one that is not in the library, or fills a card with a picture under 720 pixels on its short side. |

A `contentId` supplied by the model is dropped, so a plan can never
overwrite an existing row.

**Cards (`board_creative.py`, `board_creative_kit.py`,
`board_creative_text.py`).** Each item gets Pillow-rendered cards in the
brand's Small World look: Facebook 1080×1080, Instagram feed 1080×1350,
story 1080×1920 with every word inside the Instagram safe area
(`STORY_SAFE`, y 270 to 1580). Templates are `spotlight`, `guide`,
`seasonal`, `quote` and `news`. The card prints a headline, not the
caption. Fields:

| Field | Use |
| --- | --- |
| `title`, `titleZh` | Headline. `*word*` marks the phrase that gets the highlight box. In Chinese, a space marks a preferred line break. |
| `kicker`, `kickerZh` | Small label over the headline. Defaults to the pillar on the English card. |
| `deck`, `deckZh` | One optional supporting sentence. |
| `chips`, `chipsZh` | Up to four short facts. |
| `area`, `areaZh` | The street-sign plate. Defaults to the first focus area. |
| `listing` | The catalog name a `spotlight` is about. Checked, not printed. |
| `sticker` | One of the files in `brand/stickers/`, or `none`. Defaults to a stable choice from the headline. |
| `theme` | `sun`, `cream`, `teal`, `night`, `blush`, `leaf`. A `spotlight` rotates by day when unset. |
| `items`, `itemsZh` | `guide` rows: `{title, note}`, up to five (six on a story). |
| `credit`, `creditZh` | `quote` attribution. |
| `number`, `unit`, `unitZh` | The big figure on a `news` card. |

The seat's older spellings (`title_zh`, `body_zh`, `description`) are
read. An item with no `fields.title` falls back to the first sentence of
its caption. Type is Fredoka (OFL, standing in for the licensed display
face) and Noto Sans TC from `backend/lambda/admin/fonts/`; the weight
axis is set by name because axis order differs between the two files.
`board_creative_text.fit` picks the largest size that fits, balances
the lines, and gives up to a fifth of the size to keep an emphasised
phrase on one line. Colours, the logo mark, the wordmark and the sticker
set are in `backend/lambda/admin/brand/` (`brand.json` holds the
tokens), so a new neighbourhood needs no new artwork: the plate takes
its name from `board_catalog_focus`.

**Photo cards (`board_creative_photo.py`).** Two more templates draw
from the picture library and are saved as JPEG. Text cards stay PNG.

| Template | Draws |
| --- | --- |
| `photo` | One picture filling the card, shaded top and bottom, with the plate, the kicker, the headline, the other-language line, the deck and the footer on top. |
| `prints` | One to four pictures as tilted paper prints on a brand colour. The colour rotates by day when `theme` is unset. |

| Field | Use |
| --- | --- |
| `picture` | `photo`: the library id of the picture. |
| `pictures` | `prints`: one to four library ids. |
| `focus` | `photo`: where the crop is centred, `[x, y]` from 0 to 1. Defaults to the middle. |
| `slice` | `photo`: `"2/3"` draws the second of three equal cuts of one wide picture, so a panorama swipes across slides without a seam. The plate is on the first cut and the footer on the last. |
| `ticket`, `ticketNote`, `ticketAt` | A paper ticket with one fact, a small note under it, and `left` or `right`. |
| `number` | A round badge, for a numbered list across slides. |
| `sticker` | Drawn only when named. A photo card has no default sticker. |
| `area` | `none` hides the plate. |

**Carousels (`board_content_render.py`).** An Instagram feed item may
carry `slides`: two to six `{template, fields}` cards, in order. Each
slide is drawn once at 1080×1350 and stored as `{n}.jpg`; a slide shows
both languages itself, so there is no second-language set. The row's own
`fields.title` is still required: it names the post in Approvals and
feeds the repeat check. Slides on any other channel are refused. The cap
of six is set by the 25-second publish budget, not by Instagram.

**Picture library (`board_pictures.py`, `board_pictures_http.py`).** A
picture enters only by upload, with a record of whose it is and how they
said yes. Nothing is fetched from a web address.

| Route | Does |
| --- | --- |
| `GET /content/pictures` | Lists the library, newest first. No bytes and no links. |
| `POST /content/pictures` | Adds a picture: `data` (base64 JPEG, PNG or WebP, up to 4 MB), `owner`, `shows`, `place` (optional), `consent: {how, on}`, `noChildren: true`. |
| `GET /content/pictures/{id}` | One record. |
| `DELETE /content/pictures/{id}` | Removes it. Refused while a drafted, rendered or scheduled item uses it. |

An upload is refused without `owner`, `shows`, `consent.how`, a
`consent.on` date that is not in the future, or `noChildren: true`. The
record names an organisation, not a person. The stored copy is
re-encoded: turned upright, flattened onto white, scaled to at most 3240
pixels a side, saved as JPEG with no camera data and no location. A
picture under 320 pixels on its short side, or over 24 megapixels, is
refused. The same file uploaded twice is one picture. An id never
changes what it points at, so an approved card cannot change under the
founder. The library holds at most 400 pictures. The routes are on the
partner API (a write-enabled key) in this release. The console has no
upload page yet: its routes are listed in
`backend/infrastructure/lib/admin-api-live-routes.ts`. Every add and
remove is audited (`BOARD_PICTURE_ADD`, `BOARD_PICTURE_REMOVE`).

When the library is not empty the weekly brief names the photo
templates and the slide shape and lists the pictures (id, place, what it
shows), in an order that rotates by week. With an empty library the
brief is unchanged.

A rendered item stays at `creative`
with an `approvalId` until the owner approves it (§8.1, founder gate):
`content_publish` is proposed by the `content-marketer` seat and waits in
**Approvals**. Approval moves the item to `scheduled` with a hold of class
`publish:{channel}` at `slotAt`; execution posts to the Page (photo +
message), Instagram (container, wait until it is ready, then `media_publish`) or a story on the same slow budget, respecting
`igPublishesPerDay` 25 and `postsPerChannelPerDay` 2, and stores
`platformPostId` and UTM parameters. A feed item renders an English and
a Chinese card; only the first (English) is posted. A carousel posts
every slide: one container per picture, requested together and each
waited on, then one `CAROUSEL` container, then `media_publish`. A
carousel keeps 9 seconds of the op budget back for its own container
and the publish, and starts neither its pictures nor its container with
less left. The post exists only after
that last call, so a run that is out of time or loses a picture part way
publishes nothing. A carousel counts once against `igPublishesPerDay`. A
picture that has left the library since approval stops the publish at
the slot. Assisted channels (Xiaohongshu,
Facebook groups) are never proposed: they go straight to `scheduled` and
appear on the daily review as copy packs with **Mark posted**. A published Facebook item shows **Delete post** (owner JWT only,
`POST /content/{id}/delete-post`): it sends `DELETE /{platformPostId}`,
marks the item `vetoed` and keeps the removed id in `deletedPostId`.
Instagram media cannot be deleted through the Graph API, so the console
asks the owner to delete in the app and veto. The owner JWT and a
write-enabled `siutindei-board-full` key may
`DELETE /content/{id}` for a `vetoed` row, or a `published` row whose
`platformPostId` is empty or `manual`. A published row that still has a
live post id stays, so `delete-post` and the weekly readout can still see
it. The delete does not call Meta. It is conditional on that status, so a
change between the read and the delete is refused. An ops-only key is
refused. Idea, drafted, creative, scheduled and failed rows stay. Monday 09:00 HKT (`…-board-content-readout`) a
`growth-specialist` task pulls post insights and `web_sessions` by
campaign, writes `performance` per item and does not call `meta_boost_post`.
An automatic boost would spend against the ads caps once a read succeeds,
which the organic-only rule forbids. Facebook post insights request
`post_media_view` and that number stays `post_media_view`; it is not copied
into `reach`, so a view count is not ranked against Instagram reach.
Instagram feed and reels request `views`, `reach`, and `saved`; a story
omits `saved` because that metric rejects the whole call. A failed read is
the `content:insights` configuration gap and is not scored as zero reach.
One successful post does not clear that gap while another post's read
failed. The readout is skipped when none of the newest published rows was
published in the last 7 days. A published week with Meta and GA4 unconfigured still notes
the `content-readout` gap and does not open a task. **Content** section. `AdminApiFn` memory is 1536 MB and
`requirements.txt` pins Pillow (Docker arm64 bundling). An x86-64
`cdk deploy` or `cdk diff` needs QEMU (`docker/setup-qemu-action`), or
`CDK_SKIP_PYTHON_PIP=1` for a template-only synth.

### 10.4 Newsletter (`board_newsletter.py`)

Lists `parents` and `providers`. Public routes without JWT:
`POST /v1/public/newsletter/subscribe {list, email, lang}` (rate-limited;
double opt-in mail from `news@{SiutindeiBoardMailDomain}`),
`GET /public/newsletter/confirm/{token}`,
`GET/POST /public/newsletter/unsubscribe/{token}`. Subscriber key
`newsletter#sub#{list}#{digest}`. Issues are drafted by `content-marketer`
and sent through a `publish:newsletter` hold via SES `SendBulkEmail` in
batches with per-recipient unsubscribe links, configuration set
`lxsoftware-admin-siutindei-newsletter` sharing the outreach SQS path
(routed by tag / `issueId`, plus OPEN / CLICK events). The public
marketing site does not embed a signup form. `PublicSiteOrigins` stays on
the stack for any other browser client of these routes.

## 11. Engineering runner

`board_code.py` dispatches GitHub Actions workflows in the siutindei repo;
this repository never pushes code.

- `code_run_task(issueNumber, brief, kind feature|fix|content)` (class
  `internal`) dispatches `board-agent.yml` with `task_id`, `issue`,
  `brief`, `kind` and, when revising an existing PR, `pr_number` /
  `ci_failure` / `revision_round`. Revision inputs are only sent when the
  staging copy of `board-agent.yml` declares them (capability cached 1 h;
  an owner reopen clears the cache); otherwise the call is `CodeRefused`
  and the architect review / daily **Engineering** line tells the owner to
  bring the runner workflow up to date. `codeRunCooldownSeconds` 900,
  `codeRunMaxRounds` 2.
- `code_get_run(taskId)` polls runs and the `board/{taskId}` PR, caching
  pytest `FAILED` lines and an excerpt per head SHA. `poll_runs` opens an
  architect "review PR #n" task on a green run, an engineer `ci-fix` task
  on a red `board/*` PR (`codeCiFixMaxRounds` 2; `ciFixRounds` increments
  on successful revision dispatch, not when the task is created), skips merged / closed PRs and drops merged ones from the
  runner index.
- `code_review_pr(prNumber)` returns diff stats, changed paths (old and
  new names), CI status and the diff (≤ 30 000 chars) for the architect,
  whose deliverable ends with `{"verdict": "accept"|"changes", "notes"}`
  (`codeReviewMaxRounds` 3).
- `code_merge_staging(prNumber)` (class `code_staging`, 12 h hold) has an
  `act_guard`: CI success, architect accept for this `headSha`, base
  `staging`, branch `board/*`, `changedLines ≤ 400` (2 000 for
  `content/**`-only `content` kind), no protected paths (`**/auth/**`,
  `**/payments/**`, `**/migrations/**`, `infra/**`, `.github/**`) and
  lockfiles excluded from the size count. It is kept `always_propose`
  until the owner takes it off. Merging a gone PR is refused; a due hold
  for it fails instead of executing.
- `code_close_pr(prNumber, reason)` (class `code_close`, always an
  Approval, including when `holds.internal` is set) closes an open unmerged `board/*` PR, drops pending merge
  proposals, resumes the parked merge task and relabels the issue
  (`board-ready` off, `board-closed` on); the branch is left for the sweep.
- `code_promote` (class `code_production`, always an Approval) dispatches
  `board-promote.yml`; the **Promote** button is disabled until `staging`
  is not behind `main`. The owner merges the resulting `staging → main` PR
  in GitHub. Owner-only `POST …/code/sync-staging` fast-forwards
  `staging` to `main` when staging has no commits of its own (PATCH the
  ref; force when the only commits ahead are `board: sync staging with
  main`, the `syncOnly` case), and merge-commits otherwise (409 on conflict).
  Compare treats a sync-only ahead list as current, so `canPromote` stays
  false. Daily Review shows **Sync from main** in that state as well as
  when staging is behind, with the line "Only sync merges are ahead of main." Either
  path cancels an open `ops/rebase-staging` task.
- Daily staff tick from 07:00 HKT (`maybe_daily_staging_sync`) compares
  `main...staging`. When `behindBy > 0` it opens a CTO `ops/rebase-staging`
  task. The CTO calls `code_sync_staging` (act → `code_staging` hold;
  propose → Approval) and `task_finish` citing the hold or approval. Accept
  parks the task as `waiting_approval` / `sync_scheduled` while a hold or
  Approval is due. The hold execute / veto / expire hook and the Approval
  decide hook deliver the task when the merge succeeded (trusting the
  stored `mergedSha` / `ok` if GitHub compare still lags) or park
  `needs_owner` on veto / reject / failure. A still-`running` task is not
  delivered mid-step. When staging is already current the same 07:00 check
  delivers leftover `needs_owner` / `review` / `queued` tasks. The next
  day's check cancels a stale parked task (`closedBy: board_code:superseded`,
  no `failureReason`) and opens a fresh one. An in-flight `queued` /
  `running` / `waiting_*` task is left alone. Accept still applies the
  unverified-evidence gate when staging is current and no hold/Approval is
  in flight.
- Owner `POST …/tasks` with `prNumber` (Tasks → New task → PR # / Issue #)
  resets `reviewRounds` so a maxed-out loop can restart. `task_finish` on a
  `code-implement` task is refused until the runner is dispatched or a
  `code_run_task` Approval is pending.
- Every 6 h the tick deletes stale `board/*` heads with no open PR
  (runner heads under 2 h old and `board/dry-run` are kept). The board
  GitHub token needs `actions: write`, `pull-requests: write`,
  `contents: write`.

### Appendix A — siutindei repository requirements

Owned by whoever maintains `lx-software-ltd/siutindei`; this repository
cannot create them. Present on `staging` today:

- Branch `staging` from `main`, protected (no force push; merges by the
  Actions bot; required status checks). `main` protected: PRs only, owner
  approval; the board never merges to `main`.
- `.github/workflows/board-agent.yml` — `workflow_dispatch` with inputs
  `task_id`, `issue`, `brief`, `kind` and optional `pr_number`,
  `ci_failure`, `revision_round`; checks out `staging` (or the PR branch
  when revising), runs the Cursor CLI headless (`CURSOR_API_KEY`; the
  `--model` flag lives in the workflow), runs the repo tests, pushes
  `board/<task_id>` and opens a draft PR against `staging` as
  `BOARD_PR_TOKEN` (PRs opened with `GITHUB_TOKEN` often never start CI).
  Lockfile diffs are excluded from the 400-line cap. With
  `persist-credentials: false` the push must send
  `AUTHORIZATION: basic base64("x-access-token:<token>")`; github.com
  answers 401 to `AUTHORIZATION: bearer` on `git-receive-pack`, git then
  prompts for a username and the step dies with "could not read Username"
  after the agent has already spent its run (every run since siutindei
  #610, 8 Oct 2026). `siutindei-board-agent-push-auth.patch` in this
  directory is the fix; apply it on `staging` with `git apply`.
- `.github/workflows/board-merge-staging.yml` — re-checks CI, base,
  prefix, protected paths and size (`scripts/ci/board_policy.py` mirrors
  `board_code.py`), then `gh pr merge --squash`.
- `.github/workflows/board-promote.yml` — exits non-zero when `staging`
  is behind `main`, else opens or updates the `Promote staging YYYY-MM-DD`
  PR.
- Deploy on push to `staging` (staging stack + smoke test) and on push to
  `main` (production).

## 12. Budgets, schedules, kill switches

**Budgets.** Every OpenRouter call records usage on the board's `usage#`
day row; chats and meetings stop at `settings.dailyBudgetUsd` (default
`defaultDailyBudgetUsd` 15, ceiling `maxDailyBudgetUsd` 100). Staff calls
are additionally metered in `staffusage#` against
`settings.staff.dailyBudgetUsd` (20, max 100) and per task (`desk` 1.0,
`senior` 3.0, hard 10). External usage (search, Places, replies,
publishes, ads commitment) is counted in `usage#external`. Requests carry
the `executive-board` named OpenRouter key and app tags from
`contracts/openrouter-apps.json`.

**Schedules** (EventBridge Scheduler, `Asia/Hong_Kong`, IAM-role target,
payload includes `boardKey: "siuTinDei"`):

| Schedule (`lxsoftware-admin-siutindei-…`) | When | Internal event |
|---|---|---|
| `board-standup-morning` / `-evening` | 06:00 / 18:00 | `board_meeting` (gated by settings) |
| `board-staff-tick` | every 5 min | `board_staff_tick` |
| `board-cache-refresh` | hourly | `board_cache_refresh` |
| `board-review-compile` / `-send` | 07:15 / 07:30 | `board_review_compile` / `board_review_send` |
| `board-intel-crawl` / `-weekly` | 03:00 daily / Mon 04:00 | `board_intel_crawl` / `board_intel_weekly` |
| `board-targets` | 08:00 | `board_targets` |
| `board-content-plan` / `-readout` | Sun 18:00 / Mon 09:00 | `board_content_plan` / `board_content_readout` |
| `board-receivables-mirror` / `board-dunning` | 00:30 / 09:00 | `board_receivables_mirror` / `board_dunning` |
| `board-catalog-discovery` | 03:30 | `board_catalog_discovery` |
| `data-api-ensure` | every 15 min | Data API + schema custom resource |

Schedules outside that name prefix, same Scheduler + IAM-role pattern:
`lxsoftware-admin-openrouter-usage-pull` (hourly),
`lxsoftware-admin-evolvesprouts-finance-mirror` (00:45 HKT, only when the
Evolve Sprouts Data API parameters are set),
`lxsoftware-admin-evolvesprouts-data-api-ensure` (every 15 min, same
condition), and `lxsoftware-admin-bank-sync` (05:30 HKT, `internal: bank_sync`).

**Kill switches, in order of reach:** `settings.staff.enabled` (UI) →
`SiutindeiBoardStaffEnabled` → `SiutindeiBoardToolsEnabled` →
`SiutindeiBoardMailSendingEnabled` (stack parameters, redeploy). All leave
the permission matrix intact.

**Retention.** Tasks, steps, holds, lessons, crawl digests, review
snapshots, tool calls, mail bodies: 90 days. Content rows: 180 days.
Approvals: 60 days. Prospects, suppression list, watchlist, meetings,
actions: no TTL.

## 13. Not shipped

- **Bank feed (T4b).** Enable Banking covers PSD2 Europe only; no
  aggregator serves Hong Kong banks. The HKD business account is not
  opened. Until then payments come from FPS references in imported
  statements and `finance_record_manual_payment`. An API-first account
  (Airwallex / Statrys / Aspire) would give a REST feed; a traditional
  bank would need an alert-mail parser plus statement reconciliation.
- **Google Ads (T8b)** and **GTM publish (T8c)** — not implemented; GTM
  publish would always be an Approval.
- **Installs** are not exposed by App Store Connect or the Play API and
  are returned as `null`; downloads come from the daily sales summary.
- **PDF attachment text** is not extracted into mail threads (no PDF
  reader in the Lambda bundle); bank statements go through the statement
  parser separately.
- **`listing_events_daily`** has no writer in the product yet, so funnel
  rows are empty until it lands.
- **GitHub discussions** are not readable (GraphQL only).
- Search calls are counted per day but have no hard cap.
- Google Business Profile, WhatsApp broadcast, Threads, LinkedIn, a
  headless-browser crawler and a second (LX Software) board are out of
  scope.

## 14. Code map

**Backend (`backend/lambda/admin/`).** Core: `board_store.py` (all
DynamoDB access, settings normalisation), `board_personas.py`, `board_voice.py` (verdict rules, 250-word memo
cap, 80-word challenge),
`board_context.py`, `board_chat.py`, `board_meeting.py`,
`board_actions.py`, `board_budget.py`, `board_async.py`,
`board_deadline.py`, `board_hk.py` (HKT helpers, districts),
`board_pii.py`, `board_routes.py` (all `/v1/admin/siutindei/board/*` handlers),
`board_calendar.py`, `board_calendar_http.py`, `board_calendar_seed.py`,
`board_calendar_rules.py`, `board_tools_calendar.py`,
`board_decisions.py` (full-scope focus add and task accept or return; approve and cancel stay refused),
`board_public_api.py` (API-key mirror rules). Tools and connectors:
`board_tools.py` plus the modules in §6. Autonomy: `board_staff.py`,
`board_holds.py`, `board_publish_gate.py`, `board_breakers.py`, `board_triage.py`,
`board_policy.py`, `board_templates.py`, `board_review.py`,
`board_review_gaps.py` (today's live config-gap list),
`board_lessons.py`, `board_duties.py`, `board_config_gaps.py`,
`board_dmarc_gaps.py`, `board_progress.py` (listing /
partnership progress snapshot), `board_scoreboard.py` (target, actual
and pace at the top of the pack and the fact sheet; the first reading of
the day is kept; founder minutes are a cap; search clicks and sitemap
URLs stay "needs D5" until `SiutindeiBoardSearchConsoleSite` is set), `board_strategy.py` (thesis and at most five bets; compact text in every pack; a due bet creates one read task), `board_memo.py` (a stored memo of at most 250 words; the model draft runs only in the scheduled compile when `phase2.memoModel` is on; 07:30 mail stays the digest until `phase2.memoMail`), `board_catalog.py`,
`board_catalog_import.py`. Content: `board_content.py`,
`board_content_brief.py` (grounded brief, item checks, card fields),
`board_content_render.py` (rendering, slides, picture checks),
`board_content_pause.py`, `board_creative.py` (templates),
`board_creative_photo.py` (photo templates),
`board_creative_kit.py` (brand drawing), `board_creative_text.py`
(fonts and line fitting), `board_pictures.py` and
`board_pictures_http.py` (picture library). Tests are
`test_board*.py` with `FakeTable` and fakes for every external API.

**SPA (`apps/admin_web/src/components/board/`).** `ExecutiveBoardTab`
sections: `review`, `calendar`, `progress`, `market`, `pipeline`, `content`,
`actions`, `staff`, `tasks`, `approvals`, `mail`, `receivables`,
`meetings`, `members`, `brief`, `settings`. Types in
`src/lib/boardModel.ts`, hooks in `src/hooks/useBoard*.ts`, fixtures in
`src/lib/mock/fixtures.ts` (every section renders in `npm run dev:mock`).
Patterns in `apps/admin_web/docs/UI_COMPONENTS.md`.

**Contracts.** `executive-board.json` (roster, modes, limits),
`board-timeouts.json`, `board-tools.json`, `board-staff.json`; synced by
`scripts/sync-contracts.py` into `contract_constants.py`,
`src/lib/contracts/generated.ts` and `lib/shared-contracts.ts`.

**Infrastructure.** `backend/infrastructure/lib/lxsoftware-stack.ts`:
`SiutindeiBoard*` parameters, imported `lxsoftware-admin-siutindei-board-*`
secrets, the route list, `siutindeiBoardSchedule(...)` schedules, SES
identities / configuration sets / SQS, Data API custom resource, the
invocation alarm. `backend/infrastructure/test/lxsoftware-stack.test.ts`
guards parameter naming.
