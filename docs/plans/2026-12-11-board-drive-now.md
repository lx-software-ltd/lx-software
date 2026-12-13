# Plan: Strategy memory, a stored memo, and Today

**Status**: Implemented
**Zone**: yellow

## Goal

The unblocked remainder of phase 3 and 4 that does not need a credential,
a timeout raise, or a contract edit: D2, D9, the deterministic half of D4,
and E3.

## Non-goals

- D3 weekly strategy review (needs D8 timing proof).
- D4 model draft and final, and switching 07:30 mail by default.
- D5 Search Console, D6 decision rights, D8 model policy.
- E1 contract mandates, E2 five operators, E4 deleting unused code.
- A new CDK route or a `contracts/*.json` edit. Strategy rides GET `/board`
  and PUT `/board/settings`. Tool ops stay under tool id `board`.

## Files

- `backend/lambda/admin/board_strategy.py` — thesis, five bets, compact pack
  text, chair-only tool update, bet read tasks.
- `backend/lambda/admin/board_memo.py` — a stored memo of at most 250 words.
  Mail still sends today's digest until `phase2.memoMail` is on.
- `backend/lambda/admin/board_review_mail.py` — optional memo mail when that
  switch is on. `board_memo.py` does not import `mail_kit`.
- `backend/lambda/admin/board_phase2.py` — `memoMail` defaults false.
- `backend/lambda/admin/board_routes.py`, `board_context.py`,
  `board_review.py`, `board_tools_board.py` — wire the document, the pack,
  the review, and the board tool ops.
- `apps/admin_web` — Today opens first: memo, asks, scoreboard, strategy.
- `docs/architecture/executive-board.md` — one sentence each.

## Invariants this change preserves

- 07:30 mail is the digest until the founder turns `memoMail` on.
- A missing strategy is empty, not invented from the brief.
- At most five bets. Compact text is at most 1,500 characters.
- Only the chair rewrites strategy, and only in a meeting whose stored
  purpose is `strategy`. A tool argument cannot grant that. The founder
  saves a thesis or adds a bet from Today, and a stale version is refused.
  A strategy-only save does not rewrite settings. A bet-read task stores
  its JSON result only after the finish is kept, and that write does not
  bump the strategy version. Today asks for a metric and a target, and a
  409 reloads the strategy. The analyst has no strategy tool. Opening the console
  does not create those tasks. `readOn` is a real date, and bet ids are unique.
- A memo keeps the stop line and the asks as whole sentences. The memo mail
  uses job id `memo-{date}`.
- Owner-only writes stay owner-only. No new HTTP path.
- Capped files do not grow.

## Done when

- Overview GET returns `strategy`. Settings PUT with `strategy` stores it.
- Every context pack that has a strategy includes a STRATEGY block.
- A bet whose `readOn` is today creates one staff task, once.
- Compile stores a memo of at most 250 words. `send_digest` still sends the
  digest when `memoMail` is off.
- The console with staff on opens on Today.

`python3 -m unittest test_board_strategy test_board_memo` in
`backend/lambda/admin`. `npm run test:unit` in `apps/admin_web` for Today
and the memoMail switch.

## Rollback

Revert the commit. The strategy row and any bet-read cache expire with the
table item.

## Open questions

- Whether the first strategy review should seed from the visibility plan.
  Left empty until D3.
