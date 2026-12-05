# Plan: Board inbound ignore list

**Status**: Done
**Zone**: yellow (infra Jest / Docker bundle script touched for packaging)

## Goal

Let the Executive Board drop inbound mail, WhatsApp, Facebook Page, and
Instagram messages from named senders before triage opens a staff task.
Ship a JSON file the founder can edit, seeded with `@evolvesprouts`.

## Non-goals

- No admin UI or Dynamo settings editor in this change.
- No change to outbound allow-lists or outreach suppress.
- Do not put the list in `contracts/` (red). Keep it as Lambda-local JSON
  under `board_data/` (same pattern as `brand/`).
- Do not delete stored messages; ignore means archive / clear unread and
  skip staff triage.

## Files

- `backend/lambda/admin/board_data/inbound_ignore.json` — editable entries
- `backend/lambda/admin/board_inbound_ignore.py` — load + match helpers
- `backend/lambda/admin/board_triage.py` — mail archive reason + early exit
- `backend/lambda/admin/board_meta_triage.py` — Meta early exit after profile fill
- `backend/lambda/admin/board_meta_profile.py` — Page Graph also requests username
- `backend/lambda/admin/board_meta_store.py` — avoid unread flicker when already matched
- `backend/infrastructure/lib/constructs/python-lambda.ts` — copy top-level `*.json`
- `backend/infrastructure/test/python-lambda.test.ts` — bundle contains the file
- `backend/lambda/admin/test_board_inbound_ignore.py` — unit coverage
- `docs/architecture/executive-board.md` — triage paragraph

## Invariants this change preserves

- Kill switches still fail closed.
- Existing bulk / Auto-Submitted / DMARC archive reasons stay as they are.
- Personas still see aliases; the ignore list uses raw sender fields only on
  the ingest / triage path.
- Meta follow-up still fetches media; only triage is skipped.

## Done when

- `python3 -m unittest test_board_inbound_ignore.py test_board_triage.py -v`
  in `backend/lambda/admin`
- Seed entry matches `@evolvesprouts` / `evolvesprouts` handle and
  `@evolvesprouts.com` mail
- Pull request lists zone yellow and the commands run

## Rollback

Revert the branch. Empty `entries` in the JSON disables the feature.

## Open questions

None — manage via JSON as requested.
