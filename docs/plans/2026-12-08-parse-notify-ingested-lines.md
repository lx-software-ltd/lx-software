# Plan: Describe ingested lines in parse notify email

**Status**: Done
**Zone**: yellow

## Goal

When a statement parse job succeeds, the operator confirmation email should
list what was ingested (date, type, amount, description), not only that the
job succeeded and how many lines were added.

## Non-goals

- Changing the failure email beyond current behaviour
- Exposing line summaries on the admin job-status API
- Changing how lines are parsed or stored on the finance document

## Files

- `backend/lambda/admin/parse_statement.py` — return compact summaries of newly added lines
- `backend/lambda/admin/parse_jobs.py` — pass those summaries into the notify payload (do not persist them on the job row)
- `backend/lambda/admin/parse_notify.py` — render summaries in the success body
- `backend/lambda/admin/test_parse_notify.py` — assert the success body lists ingested lines
- `docs/deployment/admin-website.md` — note that success mail lists the lines

## Invariants this change preserves

- Notify remains optional and SES failures never fail the job
- Job DDB rows stay free of per-line payload growth
- Success mail still reports entity, job, source, files, and line count
- Descriptions in the mail are truncated so a long import cannot blow the SES body

## Done when

- Unit tests cover a success body that names each ingested line and a zero-line success that does not invent a list
- `python3 -m unittest test_parse_notify.py test_handler.TestExecuteParseStatement -v` (or the focused suite covering the new return field) passes in `backend/lambda/admin`
- Docs mention the richer success mail

## Rollback

Revert the commit. Operators again get the previous success mail with only a line count.

## Open questions

None.
