# Bug Fix: a command step can wait forever when the command starts a background program

- **Slug**: command-pipe-hang
- **Fixed**: 2026-12-13
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

`run_powershell` writes the command's output to a temporary file and waits for the command's own process, so a
program the command started (such as adb's server) can no longer hold the step open.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent_tools.py` | modified | `stdout` to `tempfile.TemporaryFile()`; `proc.wait(timeout=COMMAND_SECONDS)`; after a timeout, end the tree and wait at most 10 s more; then read the file |
| `tests/test_agent_tools.py` | added test | `test_program_left_running_does_not_hold_the_step` |

## Tests Added or Updated

- `tests/test_agent_tools.py::CommandTests::test_program_left_running_does_not_hold_the_step` — a command starts
  a 25-second helper with the command's own output handles and returns. Before the fix the step took 25.5 s
  (assertion: under 5 s); after, it ends at once with the output.

## Local Verification

- The new test and the related command tests (Stop, time limit, long output, errors): 8 passed in 6.3 s.
- `python -m unittest discover -s tests` → 489 run, 1 failure: `test_the_instructions_stay_short`, which counts
  the test folder's path in the prompt (worktree folder 7 characters longer); it passes in the main checkout.

## Deviations from Assessment

None.

## Follow-ups

- `subprocess.run(..., timeout=...)` in `_pc_report` and `background.py` waits the same way after a timeout, but
  runs fixed scripts that start no programs.
