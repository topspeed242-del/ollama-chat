# Tasks: Allow the web once, in a chat that read my files

- [x] T001 `agent_tools.py`: `_web_asks`, web card in `run_tool`, `answer_web`, `chat_kind` skips allowed steps,
  `tool_definitions` offers web tools in file chats, system prompt line.
- [x] T002 `server.py`: `POST /api/web/<id>`; `clean_chat` keeps `allowed`.
- [x] T003 `web/app.js`: web card, answer call, labels, `allowed` carried in the step, context and outline.
- [x] T004 Tests: card instead of refusal and nothing fetched; deny / reuse / expiry / switch off refused;
  allow runs once; allowed step keeps files open, unapproved web still closes them; tools offered; old
  refusal tests updated.
- [x] T005 Full test suite passes.
- [x] T006 Running app with the real model: file chat, then web card, then Allow opens the page; Don't allow refuses.
