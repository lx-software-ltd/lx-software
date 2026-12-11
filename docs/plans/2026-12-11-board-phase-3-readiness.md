# Plan: Board after phase 2, and the gate into phase 3

**Status**: Draft
**Zone**: green for this document. Each work package names its own zone.

Phase 2 made the daily stand-up cheap. It did not make it useful. This document says what phase 2 delivered, what is still wrong, what to fix before phase 3 starts, and how to tell that the fixes worked. It is written so that an agent with no earlier context can pick up any package.

The plan of record is [`2026-12-10-board-that-drives.md`](2026-12-10-board-that-drives.md). Its package ids (C1 to C9, D1 to D9, E1 to E4, F1 to F9) are used here unchanged. New packages in this document are G1 to G9. New founder decisions are P1 to P10.

## 1. Verdict

Do not start phase 3 yet. Four faults sit under everything phase 3 builds on:

1. The three daily speakers are given almost no facts, so they say they cannot confirm things.
2. The chair's minutes often fail or are cut short on the first reply. Half of the meetings on 10 December failed, and this morning's first attempt failed.
3. The founder has no way to answer an ask, so the same asks come back every day.
4. Most rejections teach the board nothing, and the one path that does teach can block the corrected proposal.

Phase 3 adds a daily memo, a scoreboard and a weekly strategy review. A memo written from speakers with no facts, by a chair whose reply is cut short, carrying asks that cannot be answered, would be the same stand-up with a new name.

The fixes are small. Packages G1 to G4 close the four faults. Section 7 is the checklist that says when phase 3 can start.

## 2. How this was checked

- Code: `main` at `e342c4fd`, which contains pull requests 811, 813, 815, 816, 817 and 818. The admin backend has 148 `board_*.py` modules and 2,516 passing tests.
- Live data: read-only calls to the partner API on 11 December 2026 between about 08:50 and 09:40 HKT. All times in this document are Hong Kong time.
- Probes: 11 short scripts run against the merged code to confirm a behaviour that reading alone left uncertain. They were not committed. Where a finding rests on a probe, the text says so.
- One figure is an inference and is marked as one.

## 3. What phase 2 delivered

| Package | State on `main` | What works | What does not |
| --- | --- | --- | --- |
| C1 fact sheet | Merged | One sheet is built and stored on every meeting | It renders flags, the AWS line and titles only. Web traffic, staff work, finance, Meta and the founder calendar are stored but not shown to speakers (A1) |
| C2 three voices | Merged | Chief executive, marketing and operations speak. Absent members are named in the minutes | Finance attends every day. The word "listing" adds a fifth speaker (B2) |
| C3 founder asks | Merged | At most three asks per meeting, each with a default on silence | No way to answer. Paraphrases pile up. "Go ahead" does nothing (A3) |
| C4 help without approval | Deferred | — | Five managers still hold `staff` at `propose`, so their help requests still need approval (S3) |
| C5 template headline | Merged, off | Three sentences from the review data | Not turned on yet. No fault found |
| C6 duties by yield | Merged | Per-duty counts. Prospect qualification is paused | A delivered task that was returned three times counts as zero returns (B4) |
| C7 lessons | Merged | 48-hour veto, 12 rules per subject, undo for 7 days | Only one kind of rejection writes a lesson. A note without quotes blocks by loose word match (A4) |
| C8 grouped approvals | Deferred | — | — |
| C9 founder week | Merged | 600-minute cap. The cut list shows on the calendar and in the minutes | Keeps overdue items and cuts go-to-market items (B1) |

What to keep as it is: the stand-up without tools, the single automatic retry of a failed scheduled stand-up, the record of who was absent, the paused duty, the exact-title duplicate drop, and the autonomy migration that leaves stored choices alone.

## 4. Findings

### 4.1 Faults that block phase 3

**A1. Speakers have no facts.**
This morning's stand-up gave four speakers 908 tokens of fact sheet between them, about 227 each. Each position prompt was 1,740 to 1,928 tokens. Each speaker then wrote 1,000 to 1,270 tokens, and three of the four wrote that they "cannot confirm" a point "from the fact sheet". The chair alone read the full pack: 73,746 characters, 22,077 prompt tokens.

Cause: `board_factsheet.render()` prints the flags line, the AWS line, up to 8 open-action titles, up to 5 approval titles, a count of high findings, a count of mail sections and the catalog summary. The sheet stores `web`, `staffDelivered`, `staffInFlight`, `finance`, `meta` and `founderCalendar` in `_KEYS` and prints none of them. `speaker_pack()` gives a stand-up speaker the sheet text only.

Effect: six stand-ups in a row since 8 December carry the same three items (a WhatsApp post, the first batch of Stanley emails, the AWS cap). This morning's meeting reaffirmed 6 actions and created none. All three asks were questions of fact that the founder had to answer from memory.

**A2. The chair's minutes do not land on the first reply.**
- The 06:00 stand-up failed. The chair returned a made-up list of tool calls (`mail_list_threads`), was asked once more, and returned the same shape. The built-in retry run then succeeded.
- In the retry run, the minutes step used 56,013 prompt tokens and 4,023 completion tokens. That is two calls. The first reply was probably cut at the 2,200-token budget (`board_meeting.py`, `tokens=2200`) and the second came back at 1,823 tokens as compact JSON. This is an inference from 2,200 + 1,823 = 4,023.
- The minutes step took 64 seconds of the 100-second phase timeout, with reasoning off. The agenda took 7 seconds and the positions 20.
- On 10 December, 3 of 6 meetings failed.
- A failed phase appends no turn, so its tokens and cost are not on the meeting record.

Causes: nothing in the chair's or members' prompt says the stand-up has no tools (`board_personas.render_system_prompt`). The first minutes call is given 2,200 tokens for a reply that needs about that many. The chair is sent the whole pack again for the minutes, about 28,000 prompt tokens per call.

Why it blocks phase 3: D3 and D4 run the strongest model with reasoning on inside the same 100 seconds. A step that takes 64 seconds without reasoning will not fit.

**A3. Asks cannot be answered.**
- No route and no console control records an answer. `types.ts` in the admin console has `founderAsks`, and no component renders an answer control.
- `board_founder.remember()` keys an ask by its exact text. Probe: two wordings of one question became two open asks, and both were asked again after 15 days.
- `apply_due()` on "go ahead" or "hold" sets `applied` and writes one line in the decision log. It creates no task and releases nothing (probe).
- The deadline is always the next Friday at 18:00 (`next_friday_1800`). An ask raised on Friday morning is due in 12 hours. An ask raised on Friday evening waits seven days.
- `silence_for()` ignores the `kind`, `source` and `labels` the chair is still asked to supply and decides by words in the sentence. "Remove the draft listing for a provider that asked to be taken down?" matches "draft" and gets "go ahead".
- This morning each ask read "Silence by Friday 18:00: nothing is sent." For a question of fact that default has no meaning.

**A4. Lessons: most rejections teach nothing, and one path blocks too much.**
- `create_from_rejection` has one caller: `board_publish_gate.py`, on a rejected content publish with a note. `board_routes._approval_decide` calls `board_tools.decide_approval`, which writes no lesson.
- Of 119 approvals, 79 were rejected: 24 content publishes, 22 GitHub issues, 20 help requests and 13 outreach sends. Only the first kind can produce a lesson, so 55 of the 79 rejections could teach nothing.
- `blocked_sentence()` falls back to the whole note when the note has no quoted text and is 8 to 180 characters long. `_hits()` then matches when every word longer than three letters appears anywhere in the new proposal. Probe: the note "Use the /en/ link in the English block" blocked the corrected proposal, and also blocked an unrelated one ("Blocked a spam sender. The link in the email was English.").
- `breaks_rule()` applies a blocked sentence as soon as the lesson exists, before the 48-hour veto.
- `create_from_veto`, `create_from_correction` and `create_from_return` set no status, so `tick()` never merges them (probe).
- Live: 80 lessons. 39 pending, 1 confirmed, 40 dismissed. None proposed and none merged since phase 2.

### 4.2 Faults that are contained

**B1. The founder week keeps the wrong things.**
The calendar has 100 open items, 10 overdue and 72 without an estimate. `fit()` ranks by due date, then title, and counts a missing estimate as 15 minutes. A replay on today's data used all 600 minutes, kept 18 items and cut 6. Kept: a two-hour visit due on 5 December. Cut: the pitch to two parenting sites, the approval of outreach batch two, the first nine Instagram squares, a visit to a centre about its 18 listings, the launch-week deep dive and the sticker print quotes. Overdue items win because they sort first.

**B2. Attendance.**
Finance speaks every day because last month's AWS bill (USD 441.81, about HKD 3,446) is over a cap that is hard-coded in `board_factsheet.py` (`TOOLS_CAP_HKD = 2000.0`, `USD_TO_HKD = 7.8`). The signal is a level, so it stays true until the founder decides F4. `_PRODUCT` in `board_meeting_room.py` matches `catalog`, `product`, `listing` and `roadmap`. Listings are the business, so the word is on most agendas. Probe: one agenda with "listing" on a cost-over-cap day gives five speakers. The `privacy` signal is always `False`.

**B3. Near-duplicate actions.**
`board_actions.py` compares word sets with a Jaccard score and a threshold of 0.8. Probe: three paraphrases of an open action scored 0.29, 0.17 and 0.50, so all three would be created. Recorded drops go to the `action-drops` cache, and `recent_drops()` has no caller outside the module, so nobody can read them.

**B4. Duty counts.**
`recount()` counts a return only for tasks still queued, running or in review. Probe: a delivered task with 3 revisions counts as delivered with 0 returns. There is no measure of what a duty costs.

**B5. Stuck items.**
Nothing removes an item that has been carried for days. Reaffirming an open action is free, so the stand-up does it. This is the mechanism behind "six stand-ups, the same three items".

**B6. Dead prompt fields.**
The minutes schema still asks the chair for `kind`, `source` and `labels` on each ask, which no code reads, and for `questionsForOwner` beside `founderAsks`.

### 4.3 Settings and operations the founder can fix from the console today

| Id | What | Why it matters | Suggested action |
| --- | --- | --- | --- |
| S1 | Breaker `tool:mail` has been tripped since 22:53 on 10 December ("15 errors in the last hour") | The errors were `mail_list_threads timed out after 10s` in the old stand-ups that used tools. The stand-up no longer calls tools. While the breaker is tripped, staff tasks cannot use the mail tool. A tool breaker resets itself once only (`_TOOL_AUTO_RESET_LIMIT = 1`) after 30 quiet minutes. This one was still tripped ten hours later, which suggests that reset was already used | Reset it under "Tripped breakers" on the Review page. Watch for a second trip |
| S2 | Four class breakers from November (catalog import, Facebook, Instagram, Instagram story) read "ramp demote — hold restored" | These are deliberate holds. They are listed so nobody resets them by mistake | Leave them. D6 replaces this rule |
| S3 | Five managers still hold `staff` at `propose`: finance, product, technology, information, security | The migration fills only empty cells, so a stored `propose` stays. Help requests from these five still need approval. A help approval expired at 06:06 today | Set the five cells to `act` (P9). This is what C4 would otherwise have to solve |
| S4 | The operations officer's mandate still describes a booking app ("fulfilment (bookings)… can we actually deliver what we sell") | Operations is now one of three daily voices and speaks to a mandate that does not fit a directory | Rewrite the mandate in Settings. E1 does this for the contract defaults later |
| S5 | `qualified_per_week` is 50 while prospect qualification is paused. The digest shows 5 / 50 | A target the board cannot work towards teaches it to ignore targets | Set it to 10 until F1 is decided (P10) |
| S6 | 13 tasks wait in `needs_owner` | Each one is a hop that stops with the founder | Answer or cancel each one |
| S7 | 3 approvals pending: a WhatsApp reply from 10 December, and a GitHub issue and a comment on issue 491 from 9 December | Old approvals expire and count against the board | Decide them. Write a note on any rejection |
| S8 | An Instagram publish on 9 December failed with "MetaBoardToken is not configured." 11 posts are published and none shows reach. The 5 December posts still carry the old Graph errors. The 10 December Facebook post has no figures yet | Reach is an input to the scoreboard (D1) | Set the token in the deployment parameters (red, owner only). Check the 10 December post again after 48 hours. If it is still empty, that is a bug to fix before D1 |
| S9 | Nothing is scheduled for the next 7 days. 3 channels are empty | The marketing voice has nothing to report | Approve next week as one batch (F2) |
| S10 | 10 calendar items are overdue | They take the founder's week ahead of current work (B1) | Give each a new date or drop it |

## 5. Measures against the targets in the plan of record

| Measure | Before phase 2 | 11 December | Target | Read |
| --- | --- | --- | --- | --- |
| Prompt tokens per stand-up | 1.0 to 1.3 million | 85,456 | Under 150,000 | Met |
| Cost per stand-up | USD 0.59 to 0.77 | USD 0.09 | — | Met |
| Asks per day | Unbounded | 3 | At most 3 | Met in number. None can be answered, and all three were questions of fact |
| Meetings that succeed first time | — | 3 of 6 on 10 December. The first attempt failed on 11 December | All | Not met |
| Approval rejection rate | 66% (79 of 119) | No new approval since 15:01 on 10 December | Under 20% | Cannot be read yet |
| Approvals that expire | 6 in 60 days | 1 on 11 December | 0 | Not met |
| Open repeated actions | 18 copies of one title | 10 open actions, 6 reaffirmed, 0 created. Drops cannot be read | 0, with drops recorded | Cannot be read |
| Active lessons | 1 | 1 | Every correction | Not met |
| Memo length | About 9,000 characters | Unchanged | At most 250 words | Phase 3 (D4) |
| Bets killed or doubled per week | None exist | None exist | At least 1 | Phase 3 (D2, D3) |
| Organiser emails sent | 0 | 0 | Per F1 | Waits on F1 |

## 6. Work before phase 3

Every package below follows the yellow rule: tests first, then the change. A package that touches a red path says so and stops there until the founder says yes in chat. Each package updates `docs/architecture/executive-board.md` for the behaviour it changes.

Build order: G2, G1, G3, G4, then G5 to G9 in any order. G5 to G9 can run beside D1.

### G1. A fact sheet that carries the facts

Zone: yellow. Files: `board_factsheet.py`, `board_meeting_positions.py`, `test_board_factsheet.py`.

1. Render what the sheet already stores. One short block each for: web sessions and conversions for the last 7 days against the 7 days before; staff work delivered since the last meeting, by title; staff work in flight; content published and its reach; outreach sent and replied; pending approvals with their age in hours; the founder's kept items for this week; mail threads waiting on a reply.
2. For each open action, add one line of evidence: who owns it, when it last changed state, and what was last done.
3. Add a closing block, "Unknown to the board". It lists facts the pack cannot hold, such as whether the founder sent an email by hand. Each unknown is raised as an ask of kind `fact` (G3). The founder's answer is stored and shown on the sheet for 14 days, so it is asked once.
4. Raise the cap from 4,000 to 12,000 characters. Three speakers at about 3,000 tokens each is 9,000 tokens. The stand-up stays under 150,000.
5. Add one sentence to the speaker instruction: when a fact is not on the sheet, state the assumption and what follows from it. Do not ask for the fact.

Tests: each block appears when its data exists and is absent when it does not; a speaker prompt contains the evidence line for every agenda item; the sheet never exceeds the cap; the technology speaker still gets the repository slice.

Done when: in five scheduled stand-ups in a row, no speaker writes that it cannot confirm a fact that was in the pack.

### G2. Minutes that land on the first reply

Zone: yellow. Files: `board_meeting.py` (`_phase_synthesis`, `_call`), `board_meeting_json.py`, `board_personas.py`, their tests.

1. Add one sentence to the meeting system message for chair and members: this meeting has no tools, and the reply is the JSON object and nothing else.
2. When a reply has the shape of tool calls, the second request names the mistake instead of repeating the schema.
3. Give the first minutes call 4,000 tokens and ask for compact JSON on that first call. Today's second reply was about 1,823 tokens (the inference in A2).
4. For the minutes, send the chair the fact sheet, the agenda, the discussion and the open actions. Do not send the full pack again. The agenda step keeps the full pack. This takes the minutes prompt from about 28,000 tokens to about 8,000.
5. Remove `kind`, `source`, `labels` and `questionsForOwner` from the minutes schema, except the ask fields G3 defines.
6. Record the usage of a failed phase on the meeting, and record seconds per phase on the meeting record.

Tests: a tool-call-shaped reply gets the specific second request; the first minutes call carries the new budget; the minutes prompt does not contain the full pack; a failed phase adds its usage to the meeting totals; phase seconds are stored.

Done when: five scheduled mornings in a row succeed without the retry run, the minutes step is one call, and it finishes in under 45 seconds.

### G3. Asks the founder can answer

Zone: yellow for the record, the matching and the console. Red for the route: one row in `backend/infrastructure/lib/admin-api-routes.ts` and one line in `write_blocked` in `board_public_api.py`. A new board write path is open to a partner key with the board scope unless it is on that owner-only list. Do not write the red part without the founder's yes (P1).

Files: `board_founder.py`, `board_meeting.py`, `board_routes.py`, `board_review.py`, `apps/admin_web/src/components/board/` (review section and minutes view), `apps/admin_web/src/lib/mock/`, plus the two red files.

1. An ask is a record: id, text, kind (`decision` or `fact`), recommendation, minutes, due time, what the board does on silence, status (`open`, `answered`, `applied`, `expired`), answer, answered time, and the action or task it refers to.
2. A new ask that matches an open one by the G7 test updates that ask. It does not add another.
3. At most three asks are open at any time, across meetings. The chair is shown the open asks and may replace one. It may not add a fourth.
4. The chair states the kind and the action class from a fixed list. Code refuses "go ahead on silence" when the class is outside-facing: send, publish, spend, remove a listing, production. The word check in `silence_for()` stays as a second guard, with "remove", "delete" and "take down" added. Either guard is enough to refuse.
5. A `fact` ask carries the assumption the board acts on when the founder is silent, and the minutes say so.
6. The due time is 48 hours after the ask is first raised, moved to 18:00 (P2). Weekends count.
7. "Go ahead" does something: it creates the task or releases the held action the ask names. "Hold" marks the action as waiting on the founder, so the stand-up stops reaffirming it.
8. The answer path is `POST /v1/admin/siutindei/board/asks/{id}/answer` with yes, no or a line of text. The console shows the open asks at the top of the Review section with Yes, No and a text field. The 07:30 digest lists them first.

Tests: a paraphrase updates the open ask; a fourth ask is refused; "remove a listing" never gets "go ahead"; an answered ask is not in the next meeting's prompt; silence with "go ahead" creates one task; the partner key gets 403 on the answer path.

Done when: the founder answers an ask from the console, the next stand-up does not raise it again, and the open count never passes three.

### G4. Lessons that teach without blocking the fix

Zone: yellow. Files: `board_lessons.py`, `board_tools.py` (`decide_approval`), `board_publish_gate.py`, their tests.

1. Every founder rejection that carries a note writes a proposed lesson, for every kind of approval. Do it in `decide_approval`, and have the publish gate call the same function, so there is one path.
2. A blocked sentence comes only from quoted text in the note. A note without quotes becomes guidance: it reaches the prompt after the merge and the veto, and it never blocks a proposal.
3. `_hits()` matches the quoted text as a whole phrase, after folding case and spaces. Words scattered across a proposal do not match.
4. A block applies to the same kind of approval for the same subject. A rule about a post does not block an email.
5. Vetoes, corrections and returned tasks are created as `proposed`, so they can merge.
6. The review shows every block that fired in the last 7 days, with the sentence and the proposal it stopped.

Tests: the two tests named in C7 still pass; a note without quotes blocks nothing; the corrected proposal from the probe passes; the unrelated proposal from the probe passes; a rejected GitHub issue with a note writes a proposed lesson; a veto merges after 48 hours.

Done when: a rejection of an approval that is not a content publish shows as a proposed lesson within one review, and no approval in a week is refused for a sentence the founder did not quote.

### G5. A founder week that keeps current work

Zone: yellow. Files: `board_founder.py` (`fit`), `board_calendar.py`, `board_calendar_rules.py`, `BoardCalendarSection.tsx`.

1. An item more than 7 days overdue is not kept. It goes to a third list, "Overdue: give a date or drop", and costs no minutes until it has a new date.
2. Rank kept items by priority, then due date. Priority is 1 for an item the founder pinned, 2 for an item tied to a channel, an outreach batch or a partner, and 3 for the rest.
3. An item without an estimate shows as "needs an estimate". New items must carry one. The 72 existing items are estimated once by a single staff task, and the founder can correct any of them.

Tests: an item 8 days overdue is on the third list; a priority 2 item beats an earlier priority 3 item; a new item without minutes is refused.

Done when: no kept item is more than 7 days overdue and every kept item has an estimate.

### G6. A lens speaks when something changes

Zone: yellow. Files: `board_meeting_room.py`, `board_factsheet.py`, `board_phase2.py`.

1. A signal calls its lens on the day it turns true, and again only when its figure moves by more than 10 percent or the founder asks. On other days the line stays on the sheet and the lens stays out.
2. Narrow `_PRODUCT` to `roadmap`, `feature` and `pricing`. Drop `listing`, `catalog` and `product`.
3. At most four speakers. The minutes say why each lens was called.
4. Read the cap and the exchange rate from one named place in settings, with defaults of 2,000 and 7.8.
5. Either compute the `privacy` signal or delete it.

Tests: finance speaks on day one of a breach and not on day two; an agenda with "listing" calls nobody; five triggers give four speakers.

Done when: a week of stand-ups has three speakers on every day without a new signal.

### G7. Repeats that are caught and shown

Zone: yellow. Files: `board_actions.py`, `board_review.py`, `board_routes.py`, the review section.

1. The chair is shown open and recently closed actions with their ids. A carried item must name the id it continues (`sameAs`). Code reaffirms that id and creates nothing.
2. For an item without `sameAs`, compare titles after removing stop words, and treat it as a repeat when the shared words are at least 60 percent of the shorter title and the owner is the same.
3. Put the last 14 days of drops on the review and in the console.

Tests: the three probe paraphrases are caught; two different actions with the same owner are both kept; drops appear on the review.

Done when: the review shows the drop count and no open action has a twin.

### G8. Stuck items leave the agenda

Zone: yellow. Files: `board_meeting.py` (agenda step), `board_actions.py`, `board_factsheet.py`.

1. Count, for every open action and agenda item, the meetings it has been carried through with no change of state.
2. After three, the item is not eligible for the agenda. The chair must turn it into one of: an ask (G3), a task with an owner and a date, or a close with the reason.
3. The minutes show "carried N meetings" beside any carried item.

Tests: an item at three is not offered to the agenda; the minutes object is refused when a stuck item has none of the three outcomes.

Done when: no action is carried through more than three meetings.

### G9. Duty counts that show the cost

Zone: yellow. Files: `board_duty_yield.py`, `board_review.py`.

1. Count a return on any task with a revision, including delivered ones.
2. Add spend per duty where the task record holds usage. Check the usage sink in `board_staff.py` first. If usage is stored only per seat, show it per seat and say so.

Tests: the probe case counts three returns.

Done when: the review shows delivered, returned, blocked and spend for each duty.

## 7. The gate into phase 3

Measured over five scheduled mornings in a row, after G1 to G4 are deployed. Phase 3 starts when every line is true.

| # | Check | Where to read it |
| --- | --- | --- |
| 1 | All five 06:00 stand-ups succeeded without the retry run | `GET …/board/meetings` |
| 2 | The minutes step is one call and under 45 seconds | Phase seconds on the meeting (G2) |
| 3 | No speaker wrote that it could not confirm a fact that the pack held | Positions on the meeting |
| 4 | The founder answered at least one ask from the console, and it was not raised again. Open asks never passed three | Review section |
| 5 | A rejection that was not a content publish produced a proposed lesson. No block fired on unquoted text | `GET …/board/lessons` |
| 6 | No action was carried through more than three meetings | Minutes (G8) |
| 7 | A post published after 10 December shows reach | `GET …/board/content` |
| 8 | `tool:mail` is clear | `GET …/board/breakers` |
| 9 | At most 3 tasks in `needs_owner`. No approval older than 48 hours | Tasks and approvals |
| 10 | The rejection rate over the approvals created since 10 December is written down, whatever it is | Approvals |

Lines 1 to 6 need code. Lines 7 to 9 need the founder (section 4.3). Line 10 is a reading, so that phase 3 has a number to beat.

## 8. Phase 3, in a changed order

The packages are those of the plan of record. The order changes, and three get a condition.

1. **G1 to G4**, then the gate.
2. **D1 scoreboard.** Build it from what the board can read today: sessions and conversions (`board_web.py`), listing counts and completeness (`board_progress.py`), pipeline and content counts, post reach, and founder minutes used against 600. Rows for search clicks and indexed pages are shown as "needs D5" until that tool exists. State each target in the metric the board can read (F8).
3. **D7 voice.** Moved up. It is prompt text and word limits, and every later package writes through it.
4. **D8 model policy, with a timing proof first.** Before any code, call the chosen model once, with reasoning on and a prompt of the real size, and time it. Today's minutes step takes 64 seconds without reasoning. If the call does not finish in 100 seconds after G2 has shrunk the prompt, split the thinking into two phases, a draft and a final, each inside the timeout. Raising the timeout is the last resort and is red.
5. **D4 daily memo, run beside the stand-up first.** Generate and store the memo every day for five days while the 07:30 mail stays as it is. The founder compares the two. The mail switches by a setting, and the setting's default is today's digest.
6. **D2 strategy memory**, then **D3 weekly strategy review**. D3 depends on D1, D2 and the D8 proof.
7. **D9 bet read-back.**
8. **D5 Search Console tool** (red) can start as soon as the founder says yes. It does not wait for the rest. Search is how a directory is found, so the scoreboard is half blind without it.
9. **D6 decision rights** (red) after the first two weeks of rejection-rate data under G4.

C4 stays deferred. S3 gives five more managers `act` on `staff`. Read the help approvals for a week after that. C8 stays deferred.

## 9. Decisions for the founder

| Id | Decision | Recommendation |
| --- | --- | --- |
| P1 | Allow the red part of G3: one admin route for answering an ask, and one line that makes it owner-only | Yes. Without it an ask still cannot be answered |
| P2 | Ask deadline of 48 hours instead of Friday 18:00 | Yes. It matches the 48-hour veto on lessons |
| P3 | Removing a listing always needs an answer, never silence | Yes |
| P4 | The 39 pending lessons from before phase 2 | Read them once in the console. Propose the ones that are still true and dismiss the rest. They were written before the new path and will never merge on their own |
| P5 | The AWS cap (F4, still open). It has been on six stand-ups | Decide today. Either raise the cap to HKD 3,500 or ask for one costed proposal on the two largest lines. Then close the monitoring actions |
| P6 | The three questions of fact from this morning: the WhatsApp post, the first batch of emails, the AWS cap | Answer them once as a founder update, so the next stand-up moves on |
| P7 | Organiser emails (F1, still open) | As in the plan of record. Nothing in go-to-market moves until this is decided |
| P8 | The Search Console tool (D5, part of F7) | Yes now. It is the longest red item and the scoreboard needs it |
| P9 | Set `staff` to `act` for finance, product, technology, information and security | Yes. This is the approved phase 2 default; the migration left the stored values alone on purpose |
| P10 | The weekly partnerships target while qualification is paused | 10 until F1 is decided |

## Goal

Enter phase 3 with a stand-up whose speakers have the facts, whose minutes land first time, whose asks can be answered and whose rejections teach, and with a checklist that shows it.

## Non-goals

- Building any phase 3 package. This document orders them and sets their conditions.
- Changing a contract, the infrastructure, `board_code.py` or the owner-only list. The one red change proposed (G3) is described and waits for P1.
- Raising the 100-second phase timeout.
- C4 and C8.

## Files

This pull request changes documents only:

- `docs/plans/2026-12-11-board-phase-3-readiness.md` — this document.
- `docs/plans/README.md` — one index row.
- `docs/plans/2026-12-10-board-that-drives.md` — the status line.

The files each package will touch are listed under that package in section 6.

## Invariants this change preserves

- Nothing outside-facing happens on silence. G3 makes that rule stricter.
- Owner-only writes stay owner-only. The new answer path joins that list before it ships.
- A lesson reaches a prompt only after the merge and the 48-hour veto.
- A new setting defaults to today's behaviour.
- The stand-up stays under 150,000 prompt tokens.
- The publish gate is not changed.

## Done when

- This document is merged and indexed.
- For the work it plans: every line of section 7 is true over five scheduled mornings.

Evidence for this pull request: `pre-commit run --files` on the three documents.

## Rollback

Revert the commit. No code, setting or data changes with it.

## Open questions

- Is the first minutes reply cut at 2,200 tokens, as the token sum suggests? G2's phase record will show it. If it is not, item 3 of G2 is unnecessary and items 1 and 4 still stand.
- Does a reasoning call fit in 100 seconds once the minutes prompt is about 8,000 tokens? The D8 proof answers this.
- Does post reach arrive for posts published after the phase 1 fix? Check the 10 December post after 48 hours (S8).
- Is 12,000 characters enough for the fact sheet on a busy day? Read the sheet length on the meeting record for a week.
- Does usage exist per task, or only per seat (G9)?
