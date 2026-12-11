# Tasks: Chat memory, summaries and the engine

**Input**: `specs/021-memory-and-engine/spec.md`, `plan.md`

## Phase 1: Measure (10 Dec 2026, scratch scripts, results in the spec and in `models.py`)

- [x] T001 Engine after its self-update: log, where each model runs, tokens a second, what `/api/ps` and a
  reply report, what happens to a request larger than the room
- [x] T002 Follow-up messages with the same and with a changed beginning, three models, 13K to 52K tokens
- [x] T003 Card memory and speed per room size, three models; the same with 850 MiB less of the card free
- [x] T004 Tokens for fifteen kinds of text on the three models (`calib22.py`), weights fitted (`fit22.py`)
- [x] T005 Reading the time from the instructions against a line on the message, three questions, three
  tries, three models (`ab21.py`)

## Phase 2: Engine (bug `ollama-without-card`)

- [x] T006 `tests/test_engine.py` (9), then `server.py`: `installing`, guarded `start_ollama`, `engine_found`,
  `card_state`, `restart_ollama`, `status` (`card`, `on_card`), `POST /api/engine/restart`
- [x] T007 `web/app.js`: status "Slow: no graphics card" and "Ready, but slow", the note with **Restart
  Ollama** (`showNotice` takes a button), gone again when the card is back

## Phase 3: Memory (tests first: `tests/test_memory.py` 21, `tests/budget_test.js` 11)

- [x] T008 `agent_tools.today_line` (date only, no example of a time line); `server._stamp`, `_wire_message`
  (time line before the owner's messages); `clean_chat` and the page's `send` keep `at`
- [x] T009 `models.py`: Everyday 65,536, `CLOUD_CTX`; `server.room_for`; the cloud model's room from
  `api/show`; `status` gives every model its `ctx`
- [x] T010 `web/budget.js`: tokens by kind of character, a message's cost, `estimate` (engine count plus what
  was added), `pickKeep`, `pickTrim`, `trim`; `tests/test_budget.py` runs it with node and holds the page's
  numbers to the server's
- [x] T011 `server.py`: a result marked `trimmed` goes to the model as its first 300 characters and a note
  (`_wire_message`); privacy rules and the summary still read it whole; `clean_chat` keeps the mark,
  `counted` and `fixed`
- [x] T012 `server.py`: `fixed_tokens` and the `X-Fixed-Tokens` header; the engine's refusal becomes 413
  `too_long`
- [x] T013 `server.compact`: pieces that fit the room (`_pieces`), halved when refused, temperature 0.2,
  1,500 tokens, the new prompt, no `keep_alive`
- [x] T014 `web/app.js`: `makeRoom` before every request, `settle` after a reply, `takeOut`, the `too_long`
  retry, a reply cut short, the last round's count, a message sent while a summary is being made waits for it,
  the memory bar, the note on a step whose result left the model's memory

## Phase 4: Check

- [x] T015 `node --check web/app.js`; all tests
- [x] T016 Test copy of the app with the real models: the time, a new minute, the summary in pieces, a chat
  far larger than the room
- [x] T017 Test copy in the browser: a long chat with file reads (results leave, the bar, the notes), the
  summary, the card note and its button (the click answered by the page's test, Ollama not restarted), light
  and dark, phone width
- [x] T018 The app itself restarted with the new code and checked (11 Dec 2026, 09:44: status, the Access
  routes, a real chat, a chat larger than the room)
- [x] T019 Every requirement of the spec checked against the code (R1 to R6; the numbers in the spec are the
  ones in `models.py`, `server.py` and `web/budget.js`)

## Phase 5: Found during the check (findings 9 to 13 in the spec; 11 Dec 2026)

- [x] T020 `server.py`: `"truncate": false` (`WHOLE`) in `chat_payload` (models on this PC only) and
  `compact`; `too_long()` reads both refusal texts; the 413 carries the engine's count, its room and the app's
  own part; tests in `tests/test_memory.py` (24)
- [x] T021 `web/budget.js` `refused`, `web/app.js`: the refusal's count becomes the chat's fill, a smaller
  real room is kept per model (`realRoom`), the stream error text of both kinds; `tests/budget_test.js`
- [x] T022 Test copy in the browser: a staged chat of 84,248 tokens is refused, summarised and answered
- [x] T023 `web/app.js` `generate`: a reply cut by the end of the room before any answer (the model was
  still thinking) makes room and asks once more; the notes for a cut reply with and without an answer;
  checked in the test copy with a chat that had 570 tokens left
- [x] T024 `web/app.js` `friendlyError`: its own wording when the last message alone is larger than the room,
  and no "could not be summarised" note beside it; checked with a message of 150,000 characters
- [x] T025 `web/app.css`: at phone width the button of a note sits under its text
- [x] T026 `web/budget.js` `kept`, `web/app.js`: after a reply the thinking is taken off the engine's count
  (measured on 12 replies, `think23.py`); `tests/budget_test.js` (13)
- [x] T027 `server.py` `card_bytes`, `status` (`too_big`), `web/app.js` `renderStatus`: a model that needs
  more memory than the card has reads "Ready" with that reason in its tip, and no longer "Ready, but slow"
  with the advice to close other programs; `tests/test_engine.py` (11); checked in the page at 1024 and
  375 px
- [x] T028 Measured and left as it is: the read batch (`batch22.py`, three models, 512 to 2048) and
  `"shift": false` (`shift22.py`)
- [x] T029 `models.py`: `qwen4-uncensored:35b` gets a room of 65,536 (`tests/test_models.py`); checked with
  one chat through the app after a restart

- [x] T030 Measured how Ollama takes an early wake-up on the three models (`wake26.py`): load and read
  ahead, a new chat, an empty last message, a wake-up given up while loading or reading, a message queued
  behind it
- [x] T031 `server.py` `warm_payload`, `warm`, `stop_warm`, `replying`, `POST /api/warm`, `status`
  (`waking`); the chat route and `compact` give up a wake-up for another model; `tests/test_warm.py` (13)
- [x] T032 `web/app.js` `wakeSoon`, `wakeModel` (message box, microphone, Auto), `renderStatus`
  ("Waking up", the new tip of "Resting"), `refreshStatus` (every 1.5 s while waking)
- [x] T033 Test copy in the browser with the real models: a chat of 18,852 tokens shows "Waking up" while the
  owner types and "Ready" after 17 s; the answer (right) came after about 0.8 s, thinking included, with
  18,816 tokens taken from the wake-up. In Auto the model Auto picks is woken (the Coder for "Write a python
  function") and the status says "Waking up" for it (a fix made in that check)
- [x] T034 `web/app.js`: picking a model in the menu wakes it (`wakeModel(true)`), not Auto; checked in the
  test copy: the Coder woke with an empty message box

- [x] T035 `server.py` `warm_payload`: no empty message of the owner at the end of a wake-up. With it,
  Qwen4 re-read up to 2,048 tokens after the wake-up (it can only go back to points the engine saved):
  measured on Qwen4, a chat of 2,390 tokens, first word 8.1 s after the old wake-up, 0.33 s after the new;
  `tests/test_warm.py` (14)

**Converged** (11 Dec 2026, again after R7): every task is done, `python -m unittest discover -s tests`
passes (with the redesign session's tests), `node tests/budget_test.js` 13, and the app on port 8770 runs
this code since 10:39. An app window that was already open has to be loaded again to get the new page.
Nothing is committed by this session.
