# Plan: Mail preview export helper

**Status**: Done
**Zone**: yellow

## Goal

Add `mail_kit/preview.py` so a product can write the staging MIME and
`manifest.json` the mail-preview action checks. This is phase 2 of the
customer mail preview plan. The registry, the export script, and the
workflow are phase 3.

## Non-goals

- Copying the module into `siutindei` or `evolvesprouts`.
- `scripts/mail/export_previews.py` and the preview registry.
- A workflow, a role, a secret, or a tag.
- Changing the kit's staging rule or any live sender.

## Files

- `backend/lambda/admin/mail_kit/preview.py`
- `backend/lambda/admin/mail_kit/SHA256SUMS`
- `backend/lambda/admin/test_mail_kit_preview.py`
- `docs/plans/README.md`

## Invariants this change preserves

- Internal mail is not exported.
- The recipient is `preview@example.com`. The kit still adds `[staging] `
  and drops Cc and unsubscribe addresses.
- `production_subject` is the subject before the staging prefix and the staging length clip, so the gallery shows the subject a customer sees.
- A preview that `send` does not accept raises, so a broken message is
  not skipped.
- Addresses in the new test are under `example.com`.

## Done when

`python3 -m unittest test_mail_kit_preview.py -v` from
`backend/lambda/admin` passes. `sha256sum -c mail_kit/SHA256SUMS` passes
there too.

## Rollback

Revert the commit. No sender calls this module yet.

## Open questions

None. The manifest needs a product name, so `export` takes `product`
as well as the preview list and the output directory.
