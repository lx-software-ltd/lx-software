# Plan: model cost per feature on tenant zero

**Status**: Measured where the completion logs allow it. D6 was answered on 23 December 2026. The confirmed figures are in `ai-cxo` `docs/decisions.md`.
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

Of that spend, `board_staff_step` is USD 53.09, 80.8 percent. A staff
task cost is still unmeasured, because the completion line has no task
id and no seat tier. The feature rows below are the smaller share.
Eight `parse_statement_extracted` lines add USD 0.13. They are statement
parsing, and they are left out of the board day cost.

A chat turn is one chat-worker request. Every `board_chat_reply` line
with the same request id is summed. No `board_chat_reply_retry` line
appeared.

A meeting's cost is the sum of its meeting completion lines. The phase
log names the meeting. A meeting counts as complete when it logs
`board_meeting_succeeded`. Four meetings reached `synthesis` and then
logged `board_meeting_failed`. Their cost together is USD 2.09. They
are left out of the meeting rows, with the nine meetings that stopped
before `synthesis`.

`board_cycle.scheduled_shape` makes Monday morning a strategy review.
Monday is read in Hong Kong time. The morning slot starts at 22:00 UTC
on Sunday. That function landed on `main` on 14 December 2026 at
12:21 UTC, after the 14 December morning slot. The first strategy
review in this window is 21 December. The first attempt failed after
`synthesis` and cost USD 0.8934. The scheduler retried it at 22:05 UTC.
The retry succeeded and cost USD 0.8603. That Monday together cost
USD 1.75. The four earlier Monday morning meetings ran the stand-up
phase list, and they are stand-ups.

A deep dive is a succeeded meeting whose phases include `challenge`
and that is not a strategy review. The only `challenge` meetings in
this window are that strategy review and its retry. The deep-dive
sample is empty.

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
| Stand-up | 0.0756 | 0.5853 | 45 meetings |
| Deep dive | | | |
| Strategy review | 0.8603 | 0.8603 | 1 meeting |
| Staff task, standard tier | | | |
| Staff task, senior tier | | | |
| Daily review with memo | | | |
| One day of duties | | | |

The 30-day stand-up median mixes three periods. Through 7 December
22:00 UTC, 27 stand-ups have median USD 0.0735 and 90th percentile
USD 0.0778. From then until 10 December 22:00 UTC, 7 stand-ups have
median USD 0.5954 and 90th percentile USD 0.7663. That spell produces
the 30-day 90th percentile. From 10 December 22:00 UTC, 11 stand-ups
have median USD 0.1040 and 90th percentile USD 0.1205. The latest
period is the current stand-up cost. The mixed median is not.

Cost per day uses the 29 full UTC days and leaves out
`parse_statement_extracted`. The partial first and last days are left
out. Median USD 2.71, 90th percentile USD 4.51. From 23 November
through 7 December, 15 days have median USD 0.34. From 8 December
through 21 December, 14 days have median USD 3.50 and 90th percentile
USD 4.36. The mixed day median is not the current daily cost. No
global-mode row is filled.

The strategy-review sample is one succeeded meeting. That is a thin
base for a price.

## Margin assumed

The billing plan sells one credit at USD 0.01 and burns
`ceil(cost in USD x 130)` credits. At 130 credits per dollar of model
cost, the customer pays USD 1.30. That is a 30 percent markup. The
margin is 1.30 minus 1.00, divided by 1.30, about 23 percent. The rate
is the assumption this report uses. D6 confirmed that rate on
23 December 2026.

The allowance for a plan is the 90th percentile month of the features
that plan includes, converted at 130 credits per USD. The daily cap is
the 90th percentile day. The price is whatever leaves the margin the
owner wants after that cost, Stripe fees, and tax. This file does not
propose a dollar price. The staff-task, memo, duty, deep-dive, and
global-mode cells are still empty. D6 was answered on 23 December 2026.
The confirmed prices and credits keep the billing-plan figures, and
they are recorded in `ai-cxo` `docs/decisions.md`.

`contracts/plans.json` is not written. B1 writes it from that D6
record.

## What remains

A staff task cost needs the task id and the seat tier on the completion
line, or a read of the task rows. A memo cost needs the memo model to
run. A duty day and a global mode need those names on the cost line.
A deep-dive cost needs a succeeded deep dive in the logs. Those board
measurements wait on board-code changes or on later logs. D7 freezes
board behaviour until the cutover, so the code changes are not made
here.
