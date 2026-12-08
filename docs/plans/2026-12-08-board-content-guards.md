# Plan: Photo cards name their places, and carousels publish inside the budget

**Status**: Implemented
**Zone**: yellow

## Goal

Two fixes to the photo cards and carousels added in #803, found in review after it merged.

1. **Every card that shows a place names it from the catalog.** Today only a `spotlight` must name its listing in `fields.listing`. A `photo` card, a `prints` card and every carousel slide pass with no listing at all, so a post can show and name a place the site does not list. After this change, a `spotlight`, `photo` or `prints` card must name its listing, whether it is the item itself or a slide. A `prints` card may name several, as a list. Any listing named on any card, or on a carousel's own fields, must be on the site.
2. **A carousel publishes inside the 25-second tool budget.** Today the slide containers are made one after another, and the 4 seconds kept back are meant for one call, but a carousel still needs two after its slides: the carousel container and `media_publish`. After this change the slide containers are made at the same time, and a carousel keeps back 9 seconds before making its slides and before making the carousel container.

## Non-goals

- Who may upload pictures. Making uploads owner-only means editing `write_blocked` in `board_public_api.py`, which is red.
- Matching a picture's `place` to the listing. `place` is free text written by whoever uploads.
- Raising or lowering the six-slide cap. It stays until real timings are known.

## Files

- `backend/lambda/admin/board_content_brief.py`: the listing check runs on every card that shows a place; the brief says so
- `backend/lambda/admin/board_ig_publish.py`: slide containers made at the same time; the carousel's own reserve
- `backend/lambda/admin/test_board_content_brief.py`, `test_board_ig_publish.py`
- `docs/architecture/executive-board.md`: the Grounding row and the carousel publish paragraph

## Invariants this change preserves

- With an empty catalog the listing check is skipped, as it is today for a `spotlight`.
- `guide`, `seasonal`, `quote` and `news` cards need no listing, as today.
- A carousel publishes nothing when it stops part way: the post is made only by the last call.
- Slide order is kept: the carousel lists its children in the order of the slides, whatever order Instagram answers in.
- The deadline is carried into each worker thread, so a slide's request still ends when the op does.

## Done when

- `python3 -m unittest discover -p 'test_*.py'` in `backend/lambda/admin` passes, with new tests that show:
  - a `photo` or `prints` card with no listing, or with one not on the site, is refused; a `prints` card may name several; a carousel slide is held to the same rule; a carousel's own `fields.listing` is checked when given;
  - slide containers are all requested before any is waited on, and the children keep slide order when the answers come back out of order;
  - with less than 9 seconds left, a carousel makes no slide container, and makes no carousel container after its slides.
- mypy as `scripts/ci/mypy.sh` runs it, ruff, and `pre-commit run --all-files`.

## Rollback

Revert. Items staged in the meantime already name their listings, which the old check ignores.

## Open questions

- Whether 9 seconds is right for the carousel container and `media_publish` together. It is an estimate until a real carousel is timed.
