# Plan: Facebook and Instagram posts need the founder's approval

**Status**: Implemented
**Zone**: yellow

## Goal

Nothing reaches the Facebook Page or the Instagram account unless the founder approved that exact post.

Today a calendar item becomes a hold that publishes itself at the slot unless it is vetoed. With staff on, the two ad-hoc post ops do the same after 24 hours. The founder asked for the opposite default on launch day: every post and story waits in **Approvals**, with the picture and the caption in front of him, and goes out only after he says yes.

## Non-goals

- Comment replies, DMs, WhatsApp, ads and boosts keep their current classes and holds. A boost puts money behind a post that was already approved. Gating replies is a separate founder decision.
- `stores_draft_release_notes` and `newsletter_send` keep their publish holds.
- `contracts/**`, `board_public_api.py` and `board_code.py` are not touched. No new content status, action class or tool is added.
- The look of the cards and the weekly plan brief. Those are the next pull request.

## Files

- `board_publish_gate.py` (new) — the gated op names, the run wrappers that refuse any caller but the founder, the approval preview for a calendar item, scheduling an approved item at its slot, the digest that binds an approval to the content, the context for a hold that is about to run, and the calendar row updates after a decision.
- `board_tools_content.py`, `board_tools_meta.py` — `content_publish` becomes `always_propose` with a preview; the three ops run through the wrappers; descriptions say what happens.
- `board_holds.py` — the three ops are exempt from holds, and a due hold gets its context from the gate. Line count does not grow.
- `board_tools.py` — the after-decision hook goes through the gate. Line count does not grow.
- `board_content.py` — `schedule_publish` delegates to the gate, `owner_put` tells the gate about the founder's edit (an approved row stays approved only if nobody else changed it first; pending cards are redrawn), `public_row` exposes `approvalId`, `approvedAt` and `lastError`. Line count shrinks.
- `test_board_publish_gate.py` (new), `test_board_holds.py`, `test_board_content.py` — tests first.
- `apps/admin_web` — a post preview card on the approval and on the approved hold (creative, caption, slot, what approving does), the calendar drawer shows the approval state and offers **Send for approval** for an item that is not in Approvals, mock routes for the decision, fixtures and tests. `BoardContentItem` moves to `lib/board/social.ts` so `types.ts` shrinks.
- `docs/architecture/executive-board.md` §8.1 and §10.3, `docs/deployment/admin-website.md`, `scripts/file-length-allowlist.txt` (lowered numbers only).

## Invariants this change preserves

- Kill switches fail closed. An approved post still does not go out when tools are off or the board is read-only at its slot.
- Holds and Approvals stay separate lists. `code_production` stays an Approval. An approved post waits for its slot on the Scheduled list, where a veto still stops it.
- `ToolOp.validate` still runs before anything is queued.
- No model call is added to an HTTP request.
- `classify` still returns `publish:{channel}` for these ops, so breakers and reports keep their keys.
- Owner-only routes stay owner-only. An API key can create a calendar item; it cannot approve one.
- What the founder approves is what goes out. The approval card carries a digest of the item. A decision is refused when the item no longer matches any open card, and an approved item that changes before its slot goes back to Approvals.

## Done when

- `cd backend/lambda/admin && python3 -m unittest discover -p 'test_*.py'`
- `python3 -m ruff check backend/lambda scripts`
- `npm run test:unit`, `npm run lint` and `npm run build` in `apps/admin_web`
- `npm run dev:mock`: the approval for a post shows the creative and the caption, approving schedules it, rejecting vetoes the calendar item
- `pre-commit run check-file-length --all-files`, `check-test-focus`, `check-pii`, `validate-agent-rules`

## Rollback

Revert the pull request. No data migration. Rows written while the gate was on carry extra attributes (`approvalId`, `approvedDigest`, `approvedAt`, `approvedBy`, `lastError`) that the old code ignores. A hold that was scheduled by an approval executes as a normal hold after the revert if the CMO is still at `act`.

## Open questions

- Whether comment replies and DMs should also wait for approval. Left as they are.
- Seven days without a decision rejects an approval (`approvalExpiryHours`). A post whose slot passed more than a day ago is refused on approval with the reason. Both are kept.
