# Plan: Mail preview registry

**Status**: Done
**Zone**: red

The registry is yellow. Moving the actions pin also edits deploy
workflows, `manage-api-keys.yml`, `verify-rulesets.yml`, and
`.pre-commit-config.yaml`, which the zone map marks red. The product
requires one actions commit, so the pin cannot move on its own. The
owner approved that bundle on 12 Dec 2026.

## Goal

Phase 3 of customer mail preview for this product. A registry calls the
same builders production uses, with fictional input, and
`scripts/mail/export_previews.py` writes the staging files. The workflow
renders the gallery. Its actions pin is one commit on main that contains
the mail-preview action, including the check that keeps a customer
subject the staging rule shortens.

## Non-goals

- A send-only role, a GitHub environment, a secret, or a tag.
- Copying this into `siutindei` or `evolvesprouts`.
- Changing a live sender.

## Files

- `backend/lambda/admin/mail_previews.py`
- `backend/lambda/admin/test_mail_previews.py`
- `scripts/mail/export_previews.py`
- `scripts/mail/customer-ids.txt`
- `.github/workflows/mail-preview.yml`
- The actions pin in every workflow, and the matching pre-commit rev

## Invariants this change preserves

- The registry does not call a flow that writes a table, calls Stripe or
  SES, or issues a code.
- Recipients and links in the fixtures are under `example.com`.
- The invoice file attaches `board_invoice_pdf.render_invoice`. That
  function only builds bytes.
- The outreach file has no HTML part.
- Every customer id has a `long` variant: a long name or title, and
  CJK text where the builder accepts it.
- Outreach addresses come from `mail_addresses`, which `board_outreach`
  calls. The two do not each read the environment.
- `send` stays skipped until the role variable exists.
- Red files change only where the pin must move with the rest. The
  change is the commit SHA and the `# main` date.

## Done when

`python3 -m unittest test_mail_previews.py -v` from
`backend/lambda/admin` passes. The exported files pass the mail-preview
checks at the pinned commit.

## Rollback

Revert the commit. Unset `MAIL_PREVIEW_ROLE_NAME` if a later phase set
it. Nothing sends until then.

## Open questions

None. The pin includes the subject check, so a long customer subject
passes.
