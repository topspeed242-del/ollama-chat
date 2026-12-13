# Bug Fix: "its older part could not be summarised" when the app's own part is large

- **Slug**: summary-keeps-too-much
- **Fixed**: 2026-12-13
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

The messages kept word for word through a summary now get at most what is left of half the room after the app's
own instructions and tools, so a large app part no longer leaves "nothing old enough" to summarise.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `web/budget.js` | modified | `pickKeep(chat, room, base = 0)`: limit `min(room * KEEP, room * TRIM_TO - base)` |
| `web/app.js` | modified | `compactChat` passes `fixedCost(chat)` |
| `tests/budget_test.js` | added test | bases 0, 200, 4,300, 8,322, and the seen case |
| `tests/page_test.js` | added test | `compactChat` with `chat.fixed = 8322` summarises the older exchange |

## Tests Added or Updated

- `tests/budget_test.js` "the app's own part leaves less room for the kept messages" — failed before (2 !== 4).
- `tests/page_test.js` "2: a large app part still lets the older exchange be summarised" — failed before (no
  summary request was sent).

## Local Verification

- `node tests/budget_test.js` → 19 passed; `node tests/page_test.js` → 36 passed.
- `python -m unittest discover -s tests` → 489 run, 1 failure: `test_the_instructions_stay_short`, which counts
  the test folder's path in the prompt. The worktree's folder name is 7 characters longer, 3 paths (6,608 against
  6,600); in the main checkout the same prompt is 6,587 and the test passes. Not caused by this change.

## Deviations from Assessment

None.

## Follow-ups

- The app's own part reached 8,322 tokens in this chat (about 4,300 when measured on 10 Dec 2026). Worth a look
  at what grew: project notes, skills, the chapter list.
