# Bug Assessment: a command step can wait forever when the command starts a background program

- **Slug**: command-pipe-hang
- **Created**: 2026-12-13
- **Source**: seen live by the owner on 13 Dec 2026 (summarised, no chat text)
- **Verdict**: valid
- **Severity**: high

## Report (summarised)

The Coder ran a command that began with `& $adb start-server 2>&1 | Out-Null`, then waited for a device in a
loop and printed the result. The step showed "Running the command" for 2,525 seconds and never ended. The model
could not go on, and Stop was the only way out. Ending the background adb server made the step end at once,
with the full output and "The command was stopped after 180 seconds".

## Symptom

A command that starts a program which keeps running after the command ends (adb's server, a dev server, a
watcher) holds the step open: first until the 180-second limit, then for as long as that program lives.
Expected: the step ends when the command ends, with its output.

## Reproduction

1. Run a command that starts a program with the command's own output handles and returns, for example
   `[System.Diagnostics.Process]::Start($psi)` with `UseShellExecute = $false`, or `adb start-server`.
2. The command's PowerShell exits within a second.
3. The step stays "Running" until the 180-second limit, then until the started program ends.

## Suspected Code Paths

- `agent_tools.py:run_powershell()` — the output is a pipe (`stdout=subprocess.PIPE`) read with
  `proc.communicate(timeout=COMMAND_SECONDS)`. `communicate` waits for the pipe to close, not for the process
  to end. The started program inherited the pipe's write end, so the pipe never closes.
- Same function, timeout branch — after `_kill_tree(proc.pid)` it calls `proc.communicate()` with no time limit.
  The started program's parent had already ended, so `taskkill /T` does not reach it, and this call waits
  until it ends: forever for a server.

## Root Cause Hypothesis

The step waits on the output pipe instead of on the command's process. Any program the command starts inherits
the pipe and keeps it open. Confidence: high (the step ended the moment the adb server was ended).

## Proposed Remediation

**Preferred**: write the command's output to a temporary file instead of a pipe. Wait for the PowerShell
process itself (`proc.wait(timeout=COMMAND_SECONDS)`); on the limit, end the tree and wait at most a few seconds
more. Then read the file. A program the command started may keep the file open; nothing waits on it.

**Alternatives**:
- Keep the pipe but read it in a thread and stop reading when the process ends: more code, same result.
- Tell the model not to start servers with `| Out-Null`: covers one case only, and models forget.

**Files likely to change**:
- `agent_tools.py`
- `tests/test_agent_tools.py`

**Tests to add or update**:
- A command that starts a program holding its output, then ends: the step ends within seconds, ok, with the
  command's output.
- Existing: Stop ends a running command; a long command is stopped at the limit; long output is cut.

## Risks & Considerations

- Output now goes through a file in the temp folder: same size as before, deleted when closed.
- The started program keeps running after the step (as it did before, when the step finally ended). That is
  wanted for servers like adb.
- `subprocess.run(..., timeout=...)` in `_pc_report` and `background.py` has the same pattern in theory, but
  runs fixed scripts that start no programs: left as they are.

## Open Questions

- None.
