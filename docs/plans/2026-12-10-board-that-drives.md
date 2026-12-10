# Plan: A board that drives Siu Tin Dei

**Status**: Draft
**Zone**: red (the programme touches `contracts/**`; each work package states its own zone)

This is a review of the Executive Board's work so far and a plan to make it
simpler, quicker and able to set strategy. It is written so that another
agent can pick it up without the conversation that produced it.

How to read it:

- The founder can stop after section 2 and answer the decisions in section 7.
- An implementing agent reads sections 3 to 6, then takes work packages in the
  order of section 6. Each yellow package still needs its own short plan from
  [`_template.md`](_template.md). Each red package needs the founder's explicit
  yes in chat before any write. Nothing in this document is that yes.
- The as-built description stays in
  [`docs/architecture/executive-board.md`](../architecture/executive-board.md).
  Update it in the same pull request as each package.

Words used here:

- **Hop**: one hand-over before a result exists. A task passed to another
  seat, an approval, a manager review, and a question to the founder are each
  one hop.
- **Ask**: something only the founder can give. A yes, money, or his own time.
- **Founder's agent**: a Cursor cloud agent the founder starts by hand, working
  through the partner key. It is outside the board.
- **Bet**: one strategy hypothesis with a number, a date and a kill rule.
- **Memo**: the one daily message from the board to the founder.

## 1. Verdict

The board is safe, cheap and busy. It does not drive anything.

It was built as an org chart with safety rails: eight executives, fifteen
staff, eighteen tools, approvals, holds, a trust ramp. Every part works as
designed. What is missing is the loop that makes a company move: a goal with a
number, a bet on what moves it, the authority to act, a reading of the result,
and a change of course. The board has no scoreboard, no strategy of its own
and almost no authority, so it reports on itself and asks the founder what to
do next.

The strategy that exists was written outside the board. All five documents in
`docs/marketing/` were written by the founder's agents. The board cannot read
them. It receives their conclusions as prohibitions in a 10,887-character
brief. The founder's agents now also write the task briefs, sweep the queues
and draft the posts. The clever part of the system is outside the system.

Three numbers summarise it (live read, 10 December 2026, about 13:17 HKT):

- **32 sessions in the 8 days since launch**, against a target of 2,000
  visitors in 30 days. No stand-up has put this on the agenda.
- **0 organiser emails sent, ever.** The drafts were rejected twice for the
  same sentence, then expired.
- **66% of the board's proposals are rejected** (78 of 118 in 60 days).

The plan has four moves, in this order:

1. **Fix what is broken** so the board's output can be trusted (section 6,
   phase 1).
2. **Cut the hops and the noise**: three standing voices instead of eight, one
   fact sheet instead of eight sets of tool calls, one daily memo with at most
   three asks, corrections that stick (phase 2).
3. **Give it a goal, a memory and a voice**: a scoreboard at the top of every
   prompt, a strategy the board owns and revises weekly, decision rights by
   reversibility, a stronger model for the thinking calls, and prompts that
   demand a position (phase 3).
4. **Prune** what stayed switched off (phase 4).

## 2. What the founder asked for, and where it stands

| The founder said | What the evidence shows | The fix |
| --- | --- | --- |
| Too many hops | One WhatsApp post became 4 tasks, then 4 help approvals. All four were rejected because the founder's agent had already done the checks directly. | 5.5, WP C3 to C5, C8 |
| Too verbose | The latest stand-up read 1,261,594 prompt tokens to write 10,668. Eight members made the same tool calls and restated the same facts. The daily digest is about 9,000 characters of process. | 5.2 to 5.4, WP C1, C2, D4 |
| Sometimes not useful | 28 stand-ups in a row carried the same headline. "Monitor AWS costs weekly" was opened 18 times. 62% of actions come from finance, technology, information and security seats, for a product whose problem is distribution. | 5.3, 5.6, WP D1 to D3 |
| Should take decisions | Almost every write ends at the founder. 100 founder calendar items are open against 10 hours a week. | 5.5, section 7 |
| Should be bold and outspoken | The stand-up closes with three questions to the founder that the board could have answered or decided itself. | 5.7, WP D7 |
| Should come up with strategy | No strategy meeting exists. No strategy is stored. Five of eight members still run on a mandate for a booking app. | 5.6, WP D2, D3 |
| Should be more intelligent | Mid-tier models with reasoning off. Seats invent listing ids and run out of steps. 79 of 80 lessons are unconfirmed drafts, so nothing is learned. | 5.8, WP C7, D8 |

## 3. Review of the work so far

### 3.1 How the evidence was gathered

Read-only GETs on the partner API with the full-board key, on 10 December
2026 at about 13:17 HKT, plus the code on `main`. No write was made. To pull
it again, use the GET routes in `backend/lambda/admin/board_routes.py`
(`overview`, `meetings`, `meetings/{id}`, `actions`, `tasks`, `approvals`,
`review`, `staff`, `holds`, `ramp`, `lessons`, `progress`, `updates`,
`content`, `calendar`, `chat/{persona}`, `tools/calls`). Each use of the key
mails the founder a notice.

### 3.2 What works

- **Nothing harmful went out.** Holds, breakers, the publish gate, budgets and
  the audit trail all did their job. Keep every one of them.
- **It is cheap.** About USD 1 to 5 a day against a budget of USD 35.
- **The catalog exists.** 1,567 activities, 1,408 providers. The launch grid
  of 10 posts went out on 5 December.
- **The members can be sharp when asked properly.** On 5 December the chair
  was given checked facts, a 180-word limit and a direct question about a
  community gathering. It answered "no-go unless the tests pass", named five
  tests, the biggest risk, and what to stop. The capability is there. The
  daily loop never asks for it.

### 3.3 What the numbers say

**Meetings** (last 40, 23 November to 10 December)

- 28 stand-ups in a row, 23 November to 3 December, with one headline in
  different words: approve Stanley outreach, hold Meta ads until analytics is
  verified.
- 8 scheduled stand-ups and 1 deep dive failed between 3 and 5 December after
  a model change ("Model response is not a JSON object").
- Since 7 December the headline is a request to the founder: approve a post,
  confirm whether emails were sent, clarify a budget.
- Tokens per stand-up rose from about 265,000 to between 1.0 and 1.3 million.
- In the latest stand-up 7 of 8 positions failed to parse. The transcript
  shows raw JSON under agenda item 1 and the proposed actions were lost
  (bug B1).

**Approvals** (118 in 60 days)

- 78 rejected, 34 executed, 3 failed, 3 pending. Median time to a decision
  about 11 hours; the slowest tenth took more than 136 hours.
- Rejected by kind: GitHub issue 19, help request 14, outreach send 10,
  content publish 9, GitHub comment 6, security remediation 6, listing flag 5.
- 6 outreach sends expired after 168 hours with no decision. 4 were rejected
  on 2 December and again on 3 December for the same sentence.
- Some listing flags named ids that do not exist.
- 20 approvals exist only because a manager's `staff` level is `propose`, so
  a seat asking another seat for help needs the founder.

**Tasks**

- More than 200 delivered and more than 200 cancelled.
- The daily prospect-qualify task uses all 18 steps and qualifies about 1 of
  8, at about USD 0.35 a run.
- Many briefs now start "FOUNDER DIRECTIVE … Finish in one reply. No tools."
  They are written by the founder's agent to stop the seat wandering.

**Actions** (197)

- 133 done, 52 dismissed, 12 open. Every open "now" action waits on the
  founder.
- By sponsor: technology 46, finance 32, operations 25, information 23,
  marketing 22, security 22, chair 14, product 13.

**Learning**

- 80 lessons, 1 confirmed. Only confirmed lessons reach a prompt.
- Trust ramp, lifetime: Facebook 20 vetoes in 44 actions, Instagram 20 in 31,
  stories 19 in 25. The promotion rule (30 actions, veto rate at most 2%)
  cannot be met by a class that is still learning.

**The business**

- 32 sessions in 8 days. No content performance is recorded because the Meta
  insights calls fail (bug B2).
- AWS costs USD 441.81 a month, about HKD 3,446, against a tools cap of
  HKD 2,000. Two lines, the database and the private network, are USD 387 of
  it. Cut proposals were rejected and the question stays open.
- 960 of 1,567 activities are kindergartens. Stanley has 127 activities at
  66% completeness.

**The founder's use of it**

- 11 messages to the chair since September. The last two were written by the
  founder's agent.
- In the product repository, 41 of the last 60 pull requests were merged
  from the founder's cloud agents. 2 came from the board.

**Size**

- 137 `board_*.py` modules, 55,557 lines. 71 test files. 67 console
  components. 16 console sections.

### 3.4 Three stories about hops

1. **One WhatsApp post.** The stand-up opened four tasks for four seats: link
   check, hours check, privacy check, tracking check. Each seat lacked a tool
   and asked for help. That made four approvals. The founder's agent did the
   four checks in one pass and rejected all four.
2. **One playground's opening hours.** Action, then a prospect task of 17
   steps that ended "no catalog-write tool is offered to this seat", then a
   help approval, then a second seat's task of 10 steps, then a dry-run sheet.
   It was still open at the next stand-up.
3. **One stale GitHub issue.** A security task, a help approval, a product
   task, a label approval, and a comment approval that is still pending.

In each case one operator with the right tools and the right to act would
have finished in one step.

## 4. Diagnosis

1. **No goal the board can see.** Targets live as prose in the brief. Nothing
   reads the actuals next to them. The digest still quotes a 1,000-listing
   target and "50 partnerships a week" that the brief has dropped.
2. **No strategy of its own.** There is no place to keep a bet, no meeting
   that weighs one, and no read-back of results. Strategy arrives from outside
   as rules.
3. **A stale thesis.** `PRODUCT_ONE_LINER` and the contract mandates describe
   an app that takes bookings. The brief says a free directory with no
   booking and no app. Finance, product, technology, information and security
   still run on the old text.
4. **Work is cut by org chart, not by outcome.** Tool rights follow the seat.
   Any job that crosses two seats needs a hand-over, and every hand-over is an
   approval.
5. **The founder is the router.** Approvals, questions, calendar items and
   rejected drafts all end with him. He has 10 hours a week. When he does not
   answer, the work expires silently.
6. **Corrections do not stick.** A rejection note becomes a draft lesson that
   needs a second confirmation. So the same mistake returns, the founder
   rejects more, and tightens the rules. Autonomy shrinks because quality does
   not improve.
7. **Eight voices, one context.** Every member receives the same 69,000
   characters and is asked for a position on every item. They agree at
   length. The loop runs twice a day whether or not anything changed.
8. **Thin thinking.** Reasoning is off on every call except two deep-dive
   phases. A seat sees only its last three notes. Steps run out before the
   job ends.

Causes 1 to 3 explain "not useful" and "no strategy". Causes 4 and 5 explain
"too many hops". Cause 6 explains "not independent". Causes 7 and 8 explain
"too verbose" and "not intelligent".

## 5. Target design

### 5.1 Principles

1. **Outcome first.** Every prompt, memo and meeting opens with the
   scoreboard. Work that does not move a number on it needs a reason.
2. **Decide at the lowest level that can undo it.** If it can be undone in a
   day and nobody outside sees it, the board does it. If outsiders see it, the
   board does it after a hold. If it costs money, the founder's name, or
   cannot be undone, the board asks.
3. **Approve the playbook, not the play.** The founder approves a template, a
   format, or a rule once. Instances then run under a hold.
4. **Silence has a stated outcome.** Every ask says what happens if there is
   no answer, and by when.
5. **One correction, applied everywhere.** A rejection changes the next draft
   of the same kind without a second click.
6. **Say it once.** A fact is read once per cycle and stated once. A member
   who agrees says "agree".
7. **Spend thinking where it pays.** The strongest model writes the strategy
   and the memo. Cheap models extract and format.
8. **Keep every safety rail.** Holds, breakers, budgets, the audit trail, the
   owner-only list and the publish gate stay unless the founder changes one
   in section 7.

### 5.2 Who is in the room

Three standing voices. The other five become lenses the chair calls when an
agenda item is theirs.

| Voice | Owns | Was |
| --- | --- | --- |
| Chair | The scoreboard, the strategy, the memo, the asks | Chief executive |
| Growth | Reach, organisers, content, newsletter | Chief marketing officer |
| Product and operations | Catalog quality, the website, support, engineering | Chief operating, product and technology officers |

Finance, security and information become scheduled checks that speak only
when a threshold is crossed: cost over the cap, a security finding, a
privacy question. They do not attend daily.

This needs no contract change at first. Work package C2 adds a list of
attendees per meeting kind. The eight personas stay in the contract and in
chat. Phase 4 decides later whether to remove any.

Staff go from fifteen seats to five operators, each with the tools to finish
a job alone: growth, catalog, analyst, engineer, trust and support. That is a
contract change and waits for phase 4 and the founder's yes. Until then, S2
and C4 remove the approvals between seats.

### 5.3 The operating loop

**Daily, one cycle** (replaces two stand-ups and the digest)

1. *Fact sheet*, no model. One deterministic pass reads the scoreboard,
   overnight mail, approvals, holds, task results, cost and site status, once.
2. *Draft*, chair, strongest model, reasoning on. The chair writes the memo
   from the fact sheet and the strategy.
3. *Challenge*, growth and product-operations, in parallel. Each answers three
   things in at most 80 words: what is wrong in the draft, what is missing,
   what to stop. "Agree" is a complete answer.
4. *Final*, chair. The memo is saved as the minutes and sent at 07:30 HKT.

Four model calls, instead of eight members each running a tool loop. Target:
under 150,000 prompt tokens a cycle, from 1.26 million.

The evening stand-up goes. A second cycle runs only when an event calls for
it: a reply from an organiser, a tripped breaker, a metric that moves more
than a set amount, or the founder asking.

**Weekly, strategy review** (Monday, before the weekly report)

1. Read the scoreboard and each bet's result.
2. Verdict on every bet: double, continue or kill, with the number.
3. Generate at least three new options. One must break a current rule and say
   which.
4. Red team: one voice argues the strongest case against the chair's choice.
5. Choose. Write the strategy, the week's plan, and the asks.

**On demand, deep dive**: unchanged, with the fact sheet and the scoreboard.

### 5.4 The memo

One screen. At most 250 words. Fixed order:

1. **Verdict.** One sentence on whether we are on course.
2. **Scoreboard.** Target, actual, pace, for at most eight numbers.
3. **Done.** What the board finished since the last memo.
4. **Decided.** What the board decided inside its rights.
5. **Needs you.** At most three asks. Each is a yes or no, with the board's
   recommendation, the minutes it costs the founder, and what happens on
   silence.
6. **Stop.** One thing the board recommends stopping.

Process detail (tasks, holds, tool calls, DMARC, engineering) moves behind a
link. Appendix A is an example.

### 5.5 Decision rights

Three levels: **do** (act and log), **hold** (act after a veto window),
**ask** (wait for a yes).

| Action | Today | Proposed |
| --- | --- | --- |
| Read, analyse, draft | do | do |
| Hand work between seats | ask, when the manager's `staff` level is `propose` | do |
| Correct a catalog fact with an official source cited | ask | do, sampled in the memo |
| Catalog bulk import | hold 2 h | hold |
| Issue, label or comment in the product repository | ask | do, labelled `board`, at most 5 open |
| Code on staging | hold 2 h | hold |
| Promote to production | founder only | ask |
| Organiser email | ask, for every email | ask once per template, then hold 24 h, capped per day |
| Routine reply to an organiser or parent | check the mail level | hold |
| Reply to a complaint, the press, or a legal matter | ask | ask |
| Facebook or Instagram post | ask, for every post | ask once a week as a batch; hold per format after 10 unedited in a row |
| Newsletter issue | check the hold class | hold after the first approved issue |
| Anything in the founder's own name or person | founder | ask, counted in the founder budget |
| Spend money | not allowed | ask |
| Change its own settings, tools or boundaries | founder only | founder only |

Rows that loosen a rule are founder decisions (section 7). Rows marked
"check" need the implementing agent to confirm today's level in Settings.

Three rules go with the table:

- **Founder budget.** The board gets 600 founder-minutes a week. Every ask
  and calendar item carries an estimate. The week's plan must fit. What does
  not fit is cut by the board and listed, not queued. Today 100 items are
  queued.
- **Group and fix once.** Approvals of one kind are shown as a group. An edit
  or a note on one is offered to the rest.
- **No silent expiry.** When an ask runs out, the board applies the stated
  default and reports it in the next memo. It never queues the same draft
  again.

### 5.6 Scoreboard and strategy memory

**Scoreboard.** Targets move from prose to `settings.goals`: a metric id, a
target, a due date and a source. A daily snapshot is stored. The table is the
first block of every context pack and of the memo. Sources that exist today:
GA4 sessions and conversions, catalog counts and completeness, outreach
counts, newsletter subscribers, content counts. Missing: search clicks and
indexed pages (work package D5, red).

Start with the eight numbers of the Monday report in the brief: pages
indexed, search clicks, listing views, contact taps, newsletter subscribers,
waitlist sign-ups, organisers contacted, organisers replied.

**Strategy memory.** One stored document the board owns:

- *Thesis*: one paragraph on how Siu Tin Dei wins.
- *Bets*: at most five. Each has a hypothesis, a metric, a target, a read
  date, a kill rule, an owner, and the next step.
- *Stopped*: what was killed and why.
- *Learned*: facts established by a result.

Only the weekly review rewrites it. The daily cycle may append evidence. The
founder can edit or veto any line in the console. A compact form, at most
1,500 characters, goes in every prompt.

The brief shrinks to standing rules, at most 4,000 characters. The marketing
documents become history. The first strategy review seeds the memory from
`docs/marketing/2026-12-hong-kong-visibility-plan.md`, which is the current
plan of record, and from the starter bets in appendix C.

### 5.7 Voice

The prompts change from "be concrete, candid and brief" to rules that can be
checked. Draft text is in appendix B. In short:

- Lead with a verdict. Then the one fact behind it.
- Say what to stop.
- "Decided", not "proposed", for anything inside the decision rights.
- Never ask the founder what a tool call or a decision would answer.
- When a founder rule costs the target, say so once, with the number and the
  smallest change to the rule. Then follow the rule until it changes.
- Do not repeat a fact already stated. "Agree" is an answer.
- No hedging. No praise. No restating the question.

### 5.8 Model policy

| Call | Model | Reasoning |
| --- | --- | --- |
| Strategy review, memo draft and final | The strongest reasoning model on the allowlist | On |
| Challenge, manager review, lesson check | Mid tier | Low |
| Chat | Mid tier | Off, answer first |
| Extraction, formatting, staff steps | Cheap tier, as today | Off |

`settings.models` gains `strategy` and `memo`. The cycle is four calls on
about a tenth of today's tokens, so it should fit inside the USD 15 board
budget; check the chosen model's price before S5. This reverses one
non-goal of `2026-12-07-deep-dive-thinking.md` ("no thinking on stand-ups")
for the new memo calls only; say so in the package's plan.

## 6. Work packages

Take them in this order. Phases 0 and 1 are independent of the founder's
decisions. Each package lists zone, files, the change, tests and done-when.
Paths are under `backend/lambda/admin/` unless stated. Run Python tests with
`python3 -m unittest discover -p 'test_*.py' -v` in that directory, and the
`verify-change` skill's checks before a pull request.

### Phase 0. Settings the founder can change today (no code)

These are owner-only writes. The partner key cannot make them.

| Id | Where | Change | Why |
| --- | --- | --- | --- |
| S1 | Settings, schedule | Turn the evening stand-up off | Halves meeting cost. Nothing a second stand-up fixes. |
| S2 | Settings, tools | Set `staff` to `act` for the managers | Seat-to-seat help stops needing an approval. Budgets and the cap of 8 running tasks still apply. |
| S3 | Settings, boundaries and catalog | Set `outreach.targets.qualifiedPerWeek` and `catalog.launchListingTarget` to the plan of record | The digest stops quoting dropped targets. |
| S4 | Members | Override the finance, product, technology, information and security mandates with the directory thesis | Five members stop arguing for a booking app. |
| S5 | Settings, models | After B1, choose the strongest allowed model for stand-up and deep dive | Better synthesis at once. |

### Phase 1. Fix what is broken (yellow)

**B1. Positions that fail to parse.**
Files: `board_meeting.py` (`_phase_positions`, `normalize_positions`).
`parse_json_object_text` in `openrouter_message.py` raises when the reply is
a JSON array, and the fallback stores the raw text as the position for item
1. Accept a top-level array and `{"positions": [...]}`. If parsing still
fails, ask once more with the error, then record "no position". Never store
raw JSON as prose. Do not change `parse_json_object_text` for other callers.
Tests: `test_board.py` meeting tests with an array reply and a broken reply.
Done when: a stand-up with array replies keeps every proposed action.

**B2. Content performance.**
Files: `board_content.py` near lines 687 to 700. The Graph calls ask for
`post_impressions` and `impressions`, which Meta has retired, so every
read-back fails with HTTP 400. Replace them with metrics the current Graph
version supports; check the Meta documentation before choosing. Record a
failed read-back as a configuration gap, not as zero.
Tests: the content tests, with the fake returning 400 for a retired metric.
Done when: a published post shows reach within a day.

**B3. Digest formatting.**
Files: `board_review.py` (`_headline_lines`, `_preview_blob`,
`_escalation_line`). Round money to two places. Remove raw JSON previews. Cut
text at a sentence. D4 replaces the digest later; this makes it readable
until then.

**B4. The brief is cut without warning.**
Files: `board_context.py` (`MAX_BRIEF_CHARS = 12000`), the brief route in
`board_routes.py`, the brief editor in `apps/admin_web/src`. The contract
lets 32,768 characters be saved and the pack renders the first 12,000. New
directives are added at the end, so the newest are the ones dropped. Warn on
save when the brief is longer than the pack renders, and show how much the
board will see.

**B5. Reasoning shown as the answer in chat.**
Files: `board_chat.py`, `board_budget.py`. On 3 December two chat replies of
11,565 and 8,301 characters were the model's own deliberation.
`extract_message_text` returns the reasoning field when the content is empty.
Check whether the 7 December reasoning policy closed this. If not, chat drops
a prose trace and asks again once.

**B6. Listing ids that do not exist.**
Files: `board_tools_product.py`, `board_product.py` (`ToolOp.validate`). A flag for an unknown
listing id is refused before an approval is created.

**B7. The same action, again.**
Files: `board_meeting.py` (`_phase_persist`), `board_actions.py`. Drop a new
action whose normalised title matches an open action, or one closed or
dismissed in the last 14 days. A dismissed action tells the next agenda it
was dismissed.

**B8. The stale one-line product description.**
Files: `board_personas.py` (`PRODUCT_ONE_LINER`). Replace with the directory
thesis from the brief. The contract mandates are red and are package E1; S4
covers them meanwhile.

### Phase 2. Fewer hops, less noise (yellow)

**C1. Fact sheet.**
Files: new `board_factsheet.py`, `board_meeting.py` (`_phase_prepare`),
`board_context.py`. One deterministic pass gathers the standard reads and
stores them on the meeting. In a stand-up, positions run without the tool
loop. A deep dive keeps tools. This also removes the mail listing that times
out at 10 seconds twice per member.
Done when: a stand-up makes no read tool call and stays under 300,000 prompt
tokens before C2.

**C2. Attendees and a pack per role.**
Files: `board_meeting.py`, `board_context.py` (`render_context_pack` takes a
persona id), `board_store.py` (`default_settings`), the settings page.
`settings.meetings.attendees` lists who speaks in each kind of meeting;
default all eight, so nothing changes until the founder sets it. The
repository snapshot, 24,000 characters, goes only to the technology lens.
Done when: a three-voice stand-up runs and the minutes name who was absent.

**C3. Founder asks.**
Files: `board_meeting.py` (`_phase_synthesis`, `normalize_minutes`), the
minutes view. `questionsForOwner` becomes `founderAsks`: at most three, each
with the ask, the recommendation, the default on silence, a due time and the
minutes it costs. An action for the founder is never created as a staff
task; this turns the chair rule of 5 December into code.

**C4. Help without an approval.**
Files: `board_tools.py` (`execute_call`), `board_staff_help.py`,
`board_tools_task.py`. When the helper seat already holds the tool at `act`, a help request
starts the child task directly. One manager review at the end covers both.
Skip this package if S2 is in place and enough.

**C5. The daily headline without a model.**
Files: `board_review.py` (`maybe_create_headline_duty`). Three sentences from
JSON do not need a seat, a manager review and two returns. Build them from a
template.

**C6. Duties by yield.**
Files: `board_duties.py`, `board_store.py` (today one switch,
`dutiesEnabled`), the settings page. Add a switch per duty and record, per
duty, how many runs ended delivered, returned or blocked. Pause the
prospect-qualify duty until its brief carries the inputs it now spends 18
steps finding.

**C7. Corrections that stick.**
Files: `board_lessons.py`, `board_personas.py`, `board_tools.py`
(`create_approval`). A rejection, a veto or a returned task writes an
*active* lesson at once. The memo lists new lessons with an undo. Before a
proposal of the same kind becomes an approval, a cheap check compares it with
the active lessons and sends it back to the seat if it breaks one. Once a
week a model merges each seat's lessons into at most 12 rules.
Done when: a draft rejected for a sentence cannot be proposed again with
that sentence.

**C8. Group and fix once.**
Files: `board_tools.py` (`decide_approval` already takes edited arguments),
`apps/admin_web/src/components/board/BoardApprovalsList.tsx`. Show approvals
of one kind as a group. Offer an edit or a note on one to the others.

**C9. Founder budget.**
Files: `board_calendar.py`, `board_calendar_rules.py`, `board_store.py`.
Calendar items and asks carry minutes. `settings.founder.minutesPerWeek`
defaults to 600. The weekly plan lists what fits and what was cut.

### Phase 3. Drive (yellow, one red)

**D1. Goals and scoreboard.**
Files: new `board_scoreboard.py`, `board_store.py`, `board_context.py`,
`board_progress.py`, `board_targets.py`, the settings page.
`settings.goals`, a daily snapshot, and a rendered table at the top of every
pack. Remove target numbers from code paths that read constants.
Done when: the pack opens with target, actual and pace for each goal.

**D2. Strategy memory.**
Files: new `board_strategy.py`, `board_store.py`, `board_routes.py`,
`board_tools.py` (read and update operations under the existing `board` tool
id), a console section. Shape as in 5.6. The update operation is limited to
the weekly review and the chair.
Done when: the strategy shows in the console and in every prompt.

**D3. Weekly strategy review.**
Files: `board_meeting.py`. Run it as a deep dive with a `purpose` of
`strategy`, the phases of 5.3 and its own minutes schema. Adding a meeting
mode would change the contract; a purpose does not. Use the Monday morning
slot of the existing schedule, so no new schedule rule is needed.
Done when: Monday's minutes carry a verdict on every bet and rewrite the
strategy.

**D4. Daily memo.**
Files: `board_meeting.py`, `board_review.py` (`send_digest`), the review
section. The cycle of 5.3 and the memo of 5.4. The old digest sections stay
reachable from a link.
Done when: the 07:30 HKT mail is the memo, at most 250 words, at most three
asks.

**D5. Search Console read tool.** Red.
A read-only tool for clicks, impressions and indexed pages. It needs a
parameter, a credential and a contract entry. It is capability B8 in the
visibility plan. Follow the `add-board-tool` and `cdk-parameter` skills after
the founder's yes.

**D6. Decision rights in settings.**
Files: `board_tools.py` (`execute_call`), `board_holds.py`, `board_store.py`
(`default_boundaries`), the settings page. A table from action class to do,
hold or ask. Defaults equal today's behaviour. A template or format the
founder has approved is a class of its own. Any change to
`board_publish_gate.py` needs the founder's explicit yes whatever its zone.
Ramp: 10 unedited approvals in a row promote a class to hold; one veto sends
it back.

**D7. Voice.**
Files: `board_personas.py` (`common_preamble`, `render_system_prompt`,
`render_seat_prompt`), `board_meeting.py` (`MEETING_ROLE_MEMBER`,
`MEETING_ROLE_CHAIR`), `board_chat.py`. Text from appendix B. Add word
limits to the schemas.
Tests: the prompt tests, plus one that fails when a memo exceeds its limits.

**D8. Model policy.**
Files: `board_budget.py` (`model_for`), `board_store.py`, the settings page.
`strategy` and `memo` model kinds, with `think=True` and enough tokens.

**D9. Read the result of every bet.**
Files: `board_strategy.py`, `board_duties.py`. A bet's read date creates one
duty that reads the metric and writes the result into the strategy.

### Phase 4. Prune (after two weeks of data)

**E1. Contract mandates.** Red. Rewrite the persona defaults in
`contracts/executive-board.json` for a directory, then sync.

**E2. Five operators.** Red. Merge the fifteen seats in
`contracts/board-staff.json` into growth, catalog, analyst, engineer, trust
and support, each with the tools to finish a job.

**E3. One landing screen.** Yellow. The console opens on Today: memo, asks,
scoreboard. The other fifteen sections sit behind it.

**E4. Delete what stayed off.** Yellow. Remove code for anything switched
off for two weeks without loss, one pull request per area.

### How to tell it worked

Measure two weeks after phase 2 and again after phase 3.

| Measure | Now | Target |
| --- | --- | --- |
| Asks to the founder per day | Unbounded | At most 3 |
| Approval rejection rate | 66% | Under 20% |
| Approvals that expire with no decision | 6 in 60 days | 0 |
| Prompt tokens per stand-up or cycle | 1.26 million | Under 150,000 |
| Memo length | About 9,000 characters | At most 250 words |
| Repeated actions | 18 copies of one | 0 |
| Active lessons | 1 | Every correction |
| Bets killed or doubled per week | None exist | At least 1 |
| Organiser emails sent | 0 | Per the plan of record |

The last test is the scoreboard itself.

## 7. Decisions for the founder

Each has a recommendation. None is assumed.

| Id | Decision | Recommendation |
| --- | --- | --- |
| F1 | Who sends organiser emails | Approve one template and one list rule. Then 5 a day under a 24-hour hold, from the product mailbox. A complaint trips the breaker. Zero were sent under the current rule. |
| F2 | Facebook and Instagram | Keep the gate. Approve the week as one batch. Move a format to hold after 10 unedited posts. |
| F3 | Issues in the product repository | Allow issues labelled `board`, at most 5 open. No production promotion. |
| F4 | AWS cost against the cap | Decide once. Ask for one costed proposal on the two largest lines within a week, then either cut or raise the cap. Close the weekly monitoring actions. |
| F5 | Three standing voices | Yes, by setting, reversible. |
| F6 | A stronger model for thinking calls | Yes, inside the existing USD 15 board budget. |
| F7 | Contract edits (E1, E2, D5) | Yes to E1 and D5 now; D5 is the only way to read search results. E2 after phase 3 shows results. |
| F8 | The 2,000-visitor target | Bring it to the first strategy review. At 32 sessions in 8 days the plan or the target has to change. |
| F9 | Who owns the strategy | The board's strategy memory becomes the plan of record. Cloud agents build code, not strategy. |

## Goal

The board runs a visible loop of goal, bet, action, result and change, takes
the reversible decisions itself, and costs the founder at most three yes-or-no
answers a day.

## Non-goals

- Removing a safety rail. Holds, breakers, budgets, the audit trail, the
  owner-only list and the publish gate stay.
- Paid acquisition. The brief's organic-only rule stands unless the founder
  changes it.
- New infrastructure, a new schedule rule, or a new store. D5 is the one
  exception and is red.
- Rewriting the engines for catalog import, outreach, content or code.
- Deleting personas or seats before phase 4.

## Files

Listed per work package in section 6.

## Invariants this change preserves

- No model call on an HTTP request path. Long work goes through `board_async`.
- Model calls go through `openrouter_client.py` and are recorded against the
  daily budget.
- The partner key cannot approve, change settings, tools or boundaries, or
  promote code.
- Facebook and Instagram posts need the founder's approval until he changes
  F2.
- Every write by a persona or seat has an audit row.
- Defaults of every new setting equal today's behaviour.

## Done when

The measures in "How to tell it worked" hold for two weeks, and
`docs/architecture/executive-board.md` describes the loop as built.

## Rollback

Every package ships behind a setting whose default is today's behaviour, or
is a revert of one commit. Phase 0 is undone in Settings.

## Open questions

- Does the 7 December reasoning policy already close B5?
- Which Graph metrics replace the retired ones in B2?
- Which model on the allowlist is strongest for the strategy and memo calls,
  and does it return valid JSON with reasoning on?
- Can the routine reply and newsletter rows in 5.5 move to hold under the
  current mail and newsletter levels, or do they need D6?
- Should the founder be able to answer an ask by replying to the memo mail?
  It removes a hop. It needs proof that the reply is his, so it would cover
  hold-level decisions only.

## Appendix A. Example memo

Illustration only. The scoreboard figures are from 10 December and from the
visibility plan's baseline. The Done and Decided lines are invented.

> **Thursday 10 December. Day 8 of 30.**
>
> **Off course.** 32 sessions in 8 days; the pace needs 533. More posts will
> not close that. No organiser in Stanley has heard from us.
>
> | | Target | Actual | Pace |
> | --- | --- | --- | --- |
> | Visitors, 30 days | 2,000 | 32 | Behind |
> | Listing views a week | 600 | 68 | Behind |
> | Contact taps a week | 30 | 0 | Behind |
> | Organisers contacted | 60 | 0 | Not started |
>
> **Done.** Opening hours corrected on 3 Stanley playground pages from the
> official pages. 2 stale issues closed.
>
> **Decided.** Daily posts drop to two a week until results can be read. The
> weekly AWS check is closed; one costed cut arrives Friday.
>
> **Needs you (2).**
> 1. Approve the organiser note. Your sentence is removed. *Yes*: 5 a day
>    from Monday under a 24-hour hold. *Silence by Friday 18:00*: nothing is
>    sent and I ask once more on Monday. 3 minutes.
> 2. AWS is HKD 3,446 a month against a cap of HKD 2,000. *Yes*: the engineer
>    costs the two largest lines this week. *Silence*: the cap is treated as
>    HKD 3,500 until January. 1 minute.
>
> **Stop.** The daily prospect-qualify run. It qualifies 1 in 8.

## Appendix B. Draft prompt text

For D7. Replace the general tone lines with these.

All members:

> Open with your verdict in one sentence. Follow with the one fact that most
> supports it. Stop there unless asked for more.
>
> The scoreboard is the test. Tie every proposal to a number on it and say
> how much you expect it to move, by when.
>
> If something is inside your decision rights, decide it and write
> "Decided". Do not propose what you may decide.
>
> Never ask the founder a question that a tool call or your own decision can
> answer. An ask is yes or no, carries your recommendation, the minutes it
> costs him, and what you will do if he does not answer by a stated time.
>
> If a founder rule is costing the target, say so once: the rule, the number
> it costs, the smallest change that would help. Then follow the rule until
> he changes it.
>
> Say what to stop. Every memo names one thing.
>
> Do not repeat a fact already on the fact sheet or said by someone else. If
> you agree, write "agree" and nothing more.
>
> No hedging, no praise, no restating the question, no description of your
> own process.

Chair, in addition:

> You own the scoreboard and the strategy. If the pace is behind, say so in
> the first line and say what changes this week.
>
> You have 600 founder-minutes a week. Spend them like money. Cut what does
> not fit and list what you cut.

Challenger, in addition:

> Find what is wrong, what is missing, and what to stop. At most 80 words.
> If the draft is right, write "agree".

Red team, in the weekly review:

> Argue the strongest case against the chair's choice. Use the numbers. Name
> the bet you would make instead.

## Appendix C. Starter bets for the first strategy review

These are hypotheses for the board to weigh, not decisions. They show the
form a bet takes. Each needs a number, a read date and a kill rule from the
board before it is adopted. They respect the organic-only rule.

1. **Organisers are the channel.** Every organiser already listed gets a
   short note: your free page is live, here is the link, correct anything in
   one reply. Each reply is a link, a share or a correction. *Metric*:
   replies and referral sessions per 10 notes. *Kill*: under 1 reply in 20
   after two template versions. It is blocked today on F1.
2. **Answer pages for the questions parents type.** Pages built from catalog
   facts for one question each: a rainy afternoon with a three-year-old in
   Stanley, free playgrounds in Southern District, Saturday swimming near
   Repulse Bay. *Metric*: search clicks per page after four weeks. *Kill*:
   under 5 clicks a page. It needs D5 to be measured.
3. **Holiday camps, early.** Parents search for camps in a short window
   before each school holiday. One finder page per holiday and district,
   published five weeks ahead, with the Lunar New Year break first. *Metric*:
   listing views in the window. *Kill*: no lift over a normal week.
4. **Kindergartens as an asset.** 960 of the 1,567 activities are
   kindergartens, and they look like padding. Turn them into "after-school
   activities near this kindergarten" pages, timed to the admission season.
   *Metric*: search clicks and contact taps from those pages. *Kill*: decide
   then whether kindergartens leave the public count.
5. **One data story a month.** What exists for children in one district,
   what it costs, and what is missing, from the catalog. Sent to parenting
   and community outlets. *Metric*: links earned. *Kill*: none after two
   stories.
6. **Posts twice a week, not daily.** 59 vetoes in 100 social actions and no
   read-back. Cut to two a week until B2 lands, then let results set the
   cadence. *Metric*: reach per post against founder minutes per post.
