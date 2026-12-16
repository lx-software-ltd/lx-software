# Plan: model cost per feature on tenant zero

**Status**: Not done. D6 is not answered.
**Zone**: green. F7 names this repository. The measurement stays here
because the usage rows and the completion logs are in this tree.

F7 asked for median and 90th percentile cost of one chat turn, one
stand-up, one deep dive, one strategy review, one staff task on each
model tier, one daily review with memo, and one day of duties, plus cost
per day in each global mode. Those numbers are not in this file. The
usage rows do not record them, and this environment has no partner key
and no read of the table.

## What the rows actually store

Read from `main` on 16 December 2026.

| Row | Key | Holds |
| --- | --- | --- |
| Board day | `BOARD#<board>#usage#<yyyy-mm-dd>` / `STATE` | Tokens, cost, and call count for every board model call that day. No kind |
| Staff day | `BOARD#<board>#staffusage#<yyyy-mm-dd>` / `STATE` | The same, plus cost and calls per seat. No task kind |
| OpenRouter day | `OPENROUTER#usage#<yyyy-mm-dd>` / `<service>#<owner>` | Tokens, cost, and calls for one app and owner. The board is one service |

`GET /openrouter/usage?from=&to=` returns those OpenRouter totals. It
does not return per-kind totals, so the partner-key path in the package
does not answer F7. A read-only export of the rows would not answer it
either.

## What the logs can separate

`board_budget.board_completion` logs `tag`, `model`, `cost_usd`, and
token counts. The tag defaults to `board_completion`. Callers on `main`:

| Caller | Tag on the completion log |
| --- | --- |
| `board_chat` | `board_chat_reply` on a normal turn, and `board_chat_reply_retry` when the first answer is only deliberation |
| `board_cycle.model_memo` | `board_memo` |
| `board_intel` | `board_intel_change` |
| `board_research` | `board_research_online` |
| `board_staff_review` | `board_staff_review` |
| `board_meeting` | The caller passes one: `board_meeting_agenda`, `board_meeting_challenge`, `board_meeting_rebuttal`, `board_meeting_synthesis` |
| `board_tools` | The caller passes the tag |
| `board_lessons` | omitted, so `board_completion` |
| `board_prospects` | omitted, so `board_completion` |
| `board_triage` | omitted, so `board_completion` |

A group by tag can separate a normal chat turn, a chat retry, a memo, an
intel change, an online research call, and a staff review. It cannot separate a lesson, a
prospect score, and a triage classification from each other. It also
cannot separate one stand-up from one strategy review: the meeting tags
name the phase, not the meeting's purpose. Those three omitted tags are
not changed here. D7 freezes board behaviour until the cutover, and a
tag change is a change to this repository's board code.

Model kinds the board already names, in `board_budget.MODEL_KINDS`, are
`chat`, `standup`, `deepDive`, `strategy`, and `memo`. Staff calls go
through the same completion helper and the staff-day row.

## Margin assumed

The billing plan sells one credit at USD 0.01 and burns
`ceil(cost in USD x 130)` credits. At 130 credits per dollar of model
cost, the customer pays USD 1.30. That is a 30 percent markup. The
margin is 1.30 minus 1.00, divided by 1.30, about 23 percent. The same
sentence in the billing plan used to call that 30 percent margin. That
sentence is corrected in this change. The rate is the assumption this
report uses. It is not a new price, and it is not confirmed by D6.

When a per-kind export exists, the allowance for a plan is the 90th
percentile month of the features that plan includes, converted at 130
credits per USD. The daily cap is the 90th percentile day. The price is
whatever leaves the margin the owner wants after that cost, Stripe fees,
and tax. This file does not propose a dollar price. Inventing the
percentiles would be the guess F7 exists to replace.

`contracts/plans.json` is not written. The placeholder prices in the
billing plan stay until the owner answers D6 with the missing numbers
in hand.

## What the owner runs

A read-only export, 30 days, of the three rows above plus the
`board_completion` log lines grouped by `tag` and `model`. No mutation.
The export is the input that lets this table be filled. Empty cells are
not zero. They were not measured.

| Feature | Median USD | 90th USD | Calls in the sample |
| --- | --- | --- | --- |
| Chat turn | | | |
| Stand-up | | | |
| Deep dive | | | |
| Strategy review | | | |
| Staff task, standard tier | | | |
| Staff task, senior tier | | | |
| Daily review with memo | | | |
| One day of duties | | | |

And one row per global mode the board has run in, cost per day, median
and 90th percentile.
