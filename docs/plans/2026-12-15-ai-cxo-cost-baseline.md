# Plan: model cost per feature on tenant zero

**Status**: Measured where the completion logs allow it. D6 is not answered.
**Zone**: green. F7 names this repository. The measurement stays here
because the usage rows and the completion logs are in this tree.

F7 asked for median and 90th percentile cost of one chat turn, one
stand-up, one deep dive, one strategy review, one staff task on each
model tier, one daily review with memo, and one day of duties, plus cost
per day in each global mode. The usage rows still do not store those
kinds. The completion logs do, for the features named below. Empty cells
were not measured. They are not zero.

## What the rows actually store

Read from `main` on 16 December 2026.

| Row | Key | Holds |
| --- | --- | --- |
| Board day | `BOARD#<board>#usage#<yyyy-mm-dd>` / `STATE` | Tokens, cost, and call count for every board model call that day. No kind |
| Staff day | `BOARD#<board>#staffusage#<yyyy-mm-dd>` / `STATE` | The same, plus cost and calls per seat. No task kind |
| OpenRouter day | `OPENROUTER#usage#<yyyy-mm-dd>` / `<service>#<owner>` | Tokens, cost, and calls for one app and owner. The board is one service |

`GET /openrouter/usage?from=&to=` returns those OpenRouter totals. It
does not return per-kind totals. A read of `lxsoftware-admin-records`
was denied in this environment, so the day rows were not exported.

## What the logs can separate

`board_budget.board_completion` logs `tag`, `model`, `cost_usd`, and
token counts. The export below read
`lxsoftware-AdminApiFnLogGroupA49C5557-NKGdxm81FHW6` in
`ap-southeast-1`. Log retention on that function is one month. The
window is 22 November 2026 19:00 UTC through 22 December 2026 09:46 UTC.
It holds 9,939 completion lines and USD 65.69.

A chat turn is one chat-worker request. Every `board_chat_reply` line
with the same request id is summed. No `board_chat_reply_retry` line
appeared.

A meeting's cost is the sum of its meeting completion lines. The phase
log names the meeting. A meeting counts as complete when its phases
include `synthesis`. Nine meetings stopped earlier and are left out of
the meeting rows. Their cost together is USD 0.13. A Monday morning
scheduled meeting is a strategy review. Monday is read in Hong Kong
time, which is the clock `board_cycle.scheduled_shape` uses. The morning
slot starts at 22:00 UTC on Sunday. A completed meeting whose phases
include `challenge`, and that is not that Monday slot, is a deep dive.
The other completed meetings are stand-ups. In this window four of the
five strategy reviews ran the stand-up phase list. The 21 December
strategy review ran `challenge` and cost USD 0.8934.

The staff completion line records the model, not the seat tier, and it
does not record the task id. A staff task therefore stays unmeasured.
The same is true of a daily memo: no `board_memo` line appeared. Duties
that ran are staff tasks, and the duty log does not carry a cost. Global
mode is not on the completion line, so cost per day is reported for the
board as a whole.

The median is the middle value, or the average of the two middle values
when the sample is even. The 90th percentile is the nearest-rank value.
Call counts below are completed features, except the chat row, which
counts turns.

| Feature | Median USD | 90th USD | Sample |
| --- | --- | --- | --- |
| Chat turn | 0.0092 | 0.0184 | 12 turns |
| Stand-up | 0.0764 | 0.5954 | 44 meetings |
| Deep dive | 0.8603 | 0.8603 | 1 meeting |
| Strategy review | 0.0778 | 0.8934 | 5 meetings |
| Staff task, standard tier | | | |
| Staff task, senior tier | | | |
| Daily review with memo | | | |
| One day of duties | | | |

Cost per day, across the 29 full UTC days in the window, has median
USD 2.74 and 90th percentile USD 4.51. The partial first and last days
are left out of that pair. No global-mode row is filled.

The deep-dive sample is one meeting. The strategy-review 90th percentile
is the 21 December meeting, the only strategy review that ran
`challenge`. Both samples are thin bases for a price.

## Margin assumed

The billing plan sells one credit at USD 0.01 and burns
`ceil(cost in USD x 130)` credits. At 130 credits per dollar of model
cost, the customer pays USD 1.30. That is a 30 percent markup. The
margin is 1.30 minus 1.00, divided by 1.30, about 23 percent. The rate
is the assumption this report uses. It is not a new price, and it is
not confirmed by D6.

The allowance for a plan is the 90th percentile month of the features
that plan includes, converted at 130 credits per USD. The daily cap is
the 90th percentile day. The price is whatever leaves the margin the
owner wants after that cost, Stripe fees, and tax. This file does not
propose a dollar price. The staff-task, memo, duty, and global-mode
cells are still empty, and D6 stays open until the owner answers it.

`contracts/plans.json` is not written. The placeholder prices in the
billing plan stay until the owner answers D6.

## What remains

A staff task cost needs the task id and the seat tier on the completion
line, or a read of the task rows. A memo cost needs the memo model to
run. A duty day and a global mode need those names on the cost line.
Those are board-code changes. D7 freezes board behaviour until the
cutover, so they are not made here.
