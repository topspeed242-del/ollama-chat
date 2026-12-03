# Bug: "This reply was not finished" after many steps (mimo-v2.6, 3 Dec 2026)

**Seen**: chat d2a5eba1fbea95cb ("read this app understand it", Foxhound folder). One message; the Coder ran
12 commands, saved 4 files, 5 steps failed, then the reply ended with "This reply was not finished".

## Assessment

1. After 8 tool rounds the app sends a last round with no tools ("finish") and a system line saying so.
   mimo-v2.6 still called a tool (write_file) in that round, so no text came back. Reproduced 2/2 with the
   saved chat (`replay_finish.py`). The page also ran tool calls returned in that round.
2. mimo called `edit_file` 4 times; the app had no such tool ("There is no tool called edit_file"), so it
   rewrote the whole file each time and burned rounds.
3. mimo ran with 16K of room; the chat reached ~15.9K tokens (a 24K-character LICENSE read), so the
   "getting long" notice showed.

## Fix

- `server.py`: the finish round ends with a user-role line (`FINISH_NUDGE`), sent for that round only.
  Measured: answered 4/4 before the fix went in, 2/2 with the fixed server code on the saved chat.
- `web/app.js`: tool calls returned in the finish round are not run.
- `agent_tools.py`: real `edit_file` tool (exact old_string -> new_string, once unless replace_all; same
  folder rules and backups as write_file; keeps the file's line ends; closed to the cloud model).
  Backups made in the same second no longer overwrite each other.
- `models.py`: mimo-v2.6:9b gets 32K of room (measured 100% GPU, 6.6 GB).

## Follow-up (same day): the same failing command 5 times

Next message in that chat ("enhance the app to make the game work"): mimo ran
`Get-CimInstance -Namespace root\wmi -ClassName Win32_VideoController` 5 times with the same arguments and
ended on "let me just run the fixed one". Causes: Windows PowerShell 5.1 ended with exit code 0 after the
error, so the step showed as working; `&&` and bash quoting gave "Exception calling Create".

- `agent_tools.run_powershell`: an unreadable command says "PowerShell could not read this command: ...";
  a shown error (FullyQualifiedErrorId in the output) makes the step fail; errors the command silenced with
  -ErrorAction SilentlyContinue do not; a program's own exit code is kept.
- run_command description: Windows PowerShell 5.1, `;` not `&&`, change a failing command, never resend it.
- `web/app.js`: the same step (name + arguments) twice in one reply is not run again unless a file was saved,
  changed or downloaded in between; the model is told why.
- Checked in the running app: given that command, mimo saw the error, switched to root\cimv2 and named the
  RTX 5070 in one reply.

## Verdict

verified: 150 tests pass (new: FINISH_NUDGE, edit_file x2, mimo context); replay of the saved chat answers.
