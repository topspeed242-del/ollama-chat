# Spec 031: tasks

- [x] T001 `tests/test_helpers.py` (24 tests), written first and seen failing: a helper only gets tools that look,
  as Access allows; it looks then reports; its instructions and request; the Big thinker thinks; a tool it was not
  given is refused and not run; after the last step it must report; it stops when the page has gone and after
  its time; a long report is cut; an engine error is said; which model helps (same by default, a teammate by
  role, never cloud or unknown); the server wires the engine, gives each round the model's room and keep time and
  stops a wake-up, and sees when the page has gone; the lead gets the tool only when there is something to look
  at, never as a cloud model; it counts as reading the owner's material; run_tool passes the lead's model.
- [x] T002 `helpers.py`: `LOOK_TOOLS`, `tools_for`, `instructions`, `pick`, `run`, `from_tool`; limits 6 steps,
  4 calls a step, 4 minutes, report 8,000 characters.
- [x] T003 `agent_tools.py`: the `ask_helper` tool (needs any of read, write, documents, mail, commands,
  skills), in `PRIVATE_TOOLS` (so also closed to the cloud), `run_tool(..., model=, gone=)`, and a line for the
  lead under "What you can do here".
- [x] T004 `server.py`: `helper_call` (room, keep time, no truncation, stop_warm, free_other_models, counted as
  replying), `helpers.CALL = helper_call`, `page_gone`, the /api/tool route passes the model and `gone`.
- [x] T005 `web/app.js`: the step "Helper: <task>" with the spark icon, and "asked a helper once" in the folded
  summary.
- [x] T006 Live check (11 Dec 2026, 17:20 to 17:28, `live31.py` in the session scratchpad: the app's own
  instructions and tools, the page's rounds, a throw-away folder of 6 shop files, no "think"):

  | Lead | Asked | What happened | Time |
  |---|---|---|---|
  | Everyday | "Ask a helper to read every file..." | helper (Everyday) read all 6 files in 9.3 s; right answer (Morning Star, 06:30) | 20.5 s |
  | Everyday | "Go through all the shop files..." | did not ask a helper: read the 6 files itself | (8 rounds) |
  | Qwen4 | "Ask a helper to read every file..." | helper (Qwen4) read 6 files in 19.1 s; right answer | 56.4 s |
  | Everyday | "Ask the coder helper..." | helper (Coder) loaded and read 6 files in 14.2 s; Everyday loaded again (20 s); right answer (4 deliver) | 33.7 s |

  After a helper of the same model, the lead reads its chat again (Ollama keeps one chat in memory per model):
  Qwen4's next round took 25 s. A different helper unloads the lead, which then loads again.
- [x] T007 Port 8770 restarted 17:28:55; it serves the page with the helper step. Not yet seen in the owner's own
  window (no model test through the page).
