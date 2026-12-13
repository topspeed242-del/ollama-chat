# Bug Verification: "its older part could not be summarised" when the app's own part is large

- **Slug**: summary-keeps-too-much
- **Tested**: 2026-12-13
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: verified

## Summary

With the numbers seen (room 16,384, app part 8,322, everything after the summary inside a third of the room),
the page now sends the older exchange to be summarised instead of giving up. No regressions.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (pre-fix) | the two new tests on the old `budget.js` / `app.js` | fail | `2 !== 4`; no summary request was sent |
| Reproduction (post-fix) | `node tests/budget_test.js`, `node tests/page_test.js` | pass | 19 and 36 passed |
| Regression suite | `python -m unittest discover -s tests` | pass (488/489) | the 1 failure is the path-length prompt test, unrelated, passes in the main checkout |

## Output Excerpts

- Before: `AssertionError [ERR_ASSERTION]: Expected values to be strictly equal: 2 !== 4`
- After: `19 passed`, `36 passed`

## Residual Risks

- Not yet seen in the running app: the page has the old code until the app is restarted and the page reloaded.

## Recommendation

Close the bug once the running app has the fix: verified with the automated reproduction.
