# Plan: keep CI green for the content brief, the week cap, and the Pillow audit

**Status**: Approved by the request to fix the review findings
**Zone**: yellow. `board_content_brief.py` is board code. The week-cap
and brief tests are test-only. The audit ignore is the security workflow.
The Pillow expiry check is a repository script.

## Goal

The content brief, the week-cap test, and the Pillow audit stay green.
A listing block that fills the remaining brief budget is kept. The
long-catalog test fails in every ISO week if that join regresses. The
Pillow ignore fails the repository check once 13.1.0 is on PyPI.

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
- `scripts/check-pillow-audit-ignore.py`
- `scripts/test_check_pillow_audit_ignore.py`
- `scripts/ci/repo-checks.sh`
- `docs/plans/README.md`

## Invariants this change preserves

- A listing line stays whole. A long catalog still rotates by ISO week.
- The first context chunk does not reserve two characters for a
  separator that is not written.
- The brief regression test freezes the clock, so the ISO week cannot
  hide a dropped listing block.
- The week-cap test judges the December dates against 10 December 2026,
  the day the later assertions in that test already use.
- The Pillow ignore names CVE-2026-137940 only while 13.1.0 is
  unpublished. The board does not call ImageMath. The repository check
  fails when that release exists and the ignore is still present.
- D7 allows this fix. It is not a new board feature.

## Done when

- `python3 -m unittest test_board_phase2.SilenceTests.test_the_cap_keeps_the_soonest_items_and_names_the_cut test_board_content_brief.PlanTests.test_a_long_catalog_is_cut_to_whole_lines_inside_the_brief test_board_content_brief.PlanTests.test_a_listing_block_that_fills_the_context_budget_is_kept`
  passes.
- `pip-audit -r backend/lambda/admin/requirements.txt --ignore-vuln CVE-2026-137940`
  reports no remaining vulnerability.
- `python3 scripts/check-pillow-audit-ignore.py` passes while 13.1.0 is
  unpublished.
- `python3 -m unittest discover -s scripts -p 'test_*.py'` passes.
- `python3 -m ruff check` on the touched Python, and the file-length,
  PII, and agent-rule hooks, pass.

## Rollback

Restore the previous brief join, the unpinned week-cap call, the
audit step without the ignore, and the repository check without the
Pillow expiry.

## Open questions

None. The patched Pillow release is not on PyPI, so the audit cannot
pass by a version bump today.
