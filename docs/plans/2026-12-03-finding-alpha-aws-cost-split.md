# Plan: Finding Alpha on the AWS cost split

**Status**: Implemented
**Zone**: yellow (`backend/lambda/admin`, admin mock), plus `contracts/aws-billing.json` (red, approved in chat on 3 December 2026)

## Goal

Show Finding Alpha as its own bucket on **LX Software → Dashboard → AWS**, the same way Siu Tin Dei is split from the LX Software catch-all. Finding Alpha stacks already tag `Organization=LX Software` and `Project=Finding Alpha`. Display order on that card is LX Software, Evolve Sprouts, Siu Tin Dei, Finding Alpha, Unallocated. The left rail lists Evolve Sprouts before Siu Tin Dei.

## Non-goals

- No new cost-allocation tag keys.
- No findingalpha CDK change (tags are already correct).
- No finance statement book and no OpenRouter catalog change.

## Files

- `contracts/aws-billing.json`: add `findingAlpha` before the `lxSoftware` catch-all. Sync generated copies.
- `backend/lambda/admin/aws_billing.py`: docstring and fallback label.
- `backend/lambda/admin/test_aws_billing.py`: assign and catalog tests.
- `apps/admin_web/src/lib/mock/fixtures.ts` and `mockAdminApi.test.ts`.
- `docs/deployment/admin-website.md`: catalog table.

## Invariants this change preserves

- Tag keys stay `Organization` and `Project`.
- First matching catalog row still wins.
- `Organization=LX Software` with any other Project still maps to LX Software.
- Evolve Sprouts still matches on Organization alone.
- Untagged / Personal spend stays Unallocated.

## Done when

- `python3 scripts/sync-contracts.py` then `python3 scripts/check-contracts.py`
- `python3 -m unittest test_aws_billing.py -v` in `backend/lambda/admin`
- `npm run test:unit` in `apps/admin_web`

## Rollback

Revert the catalog row and the generated copies. Already-tagged Finding Alpha resources keep their tags and fall back to LX Software again.

## Open questions

None.
