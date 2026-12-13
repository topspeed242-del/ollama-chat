# Bug Verification: a command step can wait forever when the command starts a background program

- **Slug**: command-pipe-hang
- **Tested**: 2026-12-13
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: verified

## Summary

The automated reproduction (a command that leaves a program running with its output handles) held the step for
25.5 s before the fix and ends at once after it. No regressions in the command tests or the full suite.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (pre-fix) | new test on the old `agent_tools.py` | fail | 25.55 s, not under 5 s |
| Reproduction (post-fix) | `python -m unittest discover -s tests -p test_agent_tools.py -k test_program_left_running` | pass | |
| New / updated tests | the same, with `-k test_long_command -k test_long_output -k stop -k CommandError` | pass | 8 tests, 6.3 s |
| Regression suite | `python -m unittest discover -s tests` | pass (488/489) | the 1 failure is the path-length prompt test, unrelated, passes in the main checkout |
| Real adb | `adb start-server` through the app | skipped | the owner's emulator session was using adb; a second adb server could disturb it |

## Output Excerpts

- Before: `AssertionError: 25.54699999999866 not less than 5`
- After: `Ran 8 tests in 6.324s` / `OK`

## Residual Risks

- Not yet seen in the running app: it runs the old code until it is restarted.

## Recommendation

Close the bug once the running app has the fix: verified with the automated reproduction.
