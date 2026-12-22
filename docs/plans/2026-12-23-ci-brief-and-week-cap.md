# Plan: keep CI green for the content brief, the week cap, and the Pillow audit

**Status**: Approved by the request to fix the failing checks
**Zone**: yellow. `board_content_brief.py` is board code. The week-cap
change is test-only. The audit ignore is the security workflow.

## Goal

The four failing checks on the F7 pull request pass. `test` and
`security-summary` fail only because `Test Python` and
`Python Dependency Audit` fail.

## Non-goals

No F7 measurement change. No Pillow upgrade: 13.1.0 is the patched
version named by GHSA-rr9w-vmjp-9cg9, and PyPI still publishes 13.0.0
as the latest release. No board feature.

## Files

- `backend/lambda/admin/test_board_phase2.py`
- `backend/lambda/admin/board_content_brief.py`
- `backend/lambda/admin/test_board_content_brief.py`
- `.github/workflows/security.yml`
- `docs/architecture/security.md`
- `docs/plans/README.md`

## Invariants this change preserves

- A listing line stays whole. A long catalog still rotates by ISO week.
- The first context chunk does not reserve two characters for a
  separator that is not written.
- The week-cap test judges the December dates against 10 December 2026,
  the day the later assertions in that test already use.
- The Pillow ignore names CVE-2026-137940 only while 13.1.0 is
  unpublished. The board does not call ImageMath.
- D7 allows this fix. It is not a new board feature.

## Done when

- `python3 -m unittest test_board_phase2.SilenceTests.test_the_cap_keeps_the_soonest_items_and_names_the_cut test_board_content_brief.PlanTests.test_a_long_catalog_is_cut_to_whole_lines_inside_the_brief`
  passes.
- `pip-audit -r backend/lambda/admin/requirements.txt --ignore-vuln CVE-2026-137940`
  reports no remaining vulnerability.
- `python3 -m ruff check` on the touched Python, and the file-length,
  PII, and agent-rule hooks, pass.

## Rollback

Restore the previous brief join, the unpinned week-cap call, and the
audit step without the ignore.

## Open questions

None. The patched Pillow release is not on PyPI, so the audit cannot
pass by a version bump today.
