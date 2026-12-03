# Plan: Finding Alpha statement book

**Status**: Approved
**Zone**: red

## Goal

Add Finding Alpha to the admin rail under Siu Tin Dei, with Dashboard, Expenses, and Gains on an editable statement book.

## Non-goals

Executive Board, LinkedIn, Resume, a product-database mirror, an inbound mailbox, and OpenRouter or AWS billing changes. The AWS company id `findingAlpha` already exists.

## Files

- `contracts/finance.json` and the generated copies from `scripts/sync-contracts.py`
- `backend/lambda/admin/dispatch.py` so the slug is `findingalpha`
- `apps/admin_web` rail, page, route, mock book, and tests
- `backend/infrastructure/lib/admin-api-routes.ts`, `docs/api/admin.yaml`, and the route-stage test
- `apps/admin_web/docs/UI_COMPONENTS.md`, `.cursor/rules/admin-web.mdc`, `docs/deployment/admin-website.md`

## Invariants this change preserves

Siu Tin Dei keeps the Executive Board. Evolve Sprouts stays read-only. Finding Alpha uses the book key `findingAlpha`, the same id as the AWS cost split, stored at `FINANCE#book#findingAlpha`. The page and API slug is `findingalpha`. The rail mark is `brand/favicon.svg` from `lx-software-ltd/findingalpha`. `ROUTE_STAGE` stays 8; the four new method keys join the net-new batch that stage already deploys.

## Done when

`python3 scripts/sync-contracts.py` and `python3 scripts/check-contracts.py` pass. Admin `npm run test:unit` and `npm run lint` pass. `python3 -m unittest backend/lambda/admin/test_finding_alpha.py` passes. `npm test` in `backend/infrastructure` covers the route stage, and `python3 scripts/check_openapi_routes.py` passes. The mock console shows the mark under Siu Tin Dei, and Dashboard, Expenses, and Gains load and save.

## Rollback

Revert the commit. The book row is created on the first save. Routes already deployed stay until a later infrastructure deploy drops them.

## Open questions

None.
