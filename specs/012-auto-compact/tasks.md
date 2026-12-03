# Tasks: Long chats are summarised so the model keeps them in mind

- [x] T001 `models.py`: `CTX_BY_MODEL` (bonsai-2:27b 32768, measured), `context_for(size, name)`.
- [x] T002 `server.py`: `earlier_part`, `summary_note`, outline used for every privacy decision in `chat_payload`;
  `POST /api/compact` (`compact`, a model on this PC, thinking off, tool results cut to 1500 characters);
  `clean_chat` keeps a valid `summary`.
- [x] T003 `web/app.js`: `summaryStart`, `compactChat` after a reply over 70% of the room (keeps about a third,
  cut at an owner message; the newest exchange stays whole), body sends the summary and outline, divider
  "Earlier part summarised for the model", status "Summarising the older part"; `app.css` `.summary-line`.
- [x] T004 Tests: `test_server.LongChatTests` (5), `test_models` bonsai room. 137 tests pass.
- [x] T005 Running app, Everyday model: code word in message 1, an 11K-token log, then "what is my code word?"
  -> summary "- Code word: PELICAN-42 - Shop location: Al Barsha", answer correct.

Known limit: one message bigger than the model's whole room (about 30K tokens for Everyday) still gets no
reply; that is Ollama cutting it, not the summary.
