# Tasks: Access for the local assistant

**Input**: Design documents from `specs/001-agent-access/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/api.md, quickstart.md

**Tests**: policy and extraction code get automated tests (constitution, principle V); stories are also run
live in the app.

## Format: `[ID] [P?] [Story] Description`

## Phase 1: Setup

- [X] T001 Add `--port` and `--data-dir` options to `server.py` so a test copy never touches real chats or settings
- [X] T002 [P] Create `tests/test_agent_tools.py` skeleton run by `python -m unittest discover -s tests`

## Phase 2: Foundational (blocks every story)

- [X] T003 Settings in `agent_tools.py`: load, save, defaults (everything off), folder acceptance rules (data-model.md `settings.json`)
- [X] T004 Path policy in `agent_tools.py`: resolve real path, inside-allowed check, private-file check
- [X] T005 Routes in `server.py`: `GET/PUT /api/settings`, `POST /api/pick-folder`, `POST /api/tool`, `POST /api/command/<id>`, `POST /api/extract` (contracts/api.md)
- [X] T006 `server.py` chat proxy: accept `tool` messages and `tool_calls`, add tool definitions and system prompt from settings, send `num_ctx` 16384
- [X] T007 `server.py` saved chats: keep `tool_calls`, `tool` messages and `files` (data-model.md Chat message); old chats stay readable
- [X] T008 Page tool loop in `web/app.js`: reply, tool calls, results, next reply; 8-round limit; Stop cancels
- [X] T009 Page step rows in `web/app.js` + `web/app.css`: one row per action, opens to show the result
- [X] T010 Access dialog in `web/index.html`, `web/app.js`, `web/app.css`: four switches, folder list, work folder, chips by the message box
- [X] T011 [P] Tests for settings and path policy in `tests/test_agent_tools.py`

**Checkpoint**: with everything off the app behaves as before.

## Phase 3: User Story 1 - Ask about my own files (P1)

**Goal**: list, find and read files in allowed folders; attach documents to a message.

**Independent Test**: quickstart.md steps 1 and 2.

- [X] T012 [US1] Document text extraction in `agent_tools.py`: text, docx, xlsx, pptx, html, optional pdf
- [X] T013 [US1] Tools `list_folder`, `find_files`, `read_file` in `agent_tools.py`
- [X] T014 [US1] Attachments: `POST /api/extract`, document chips on the message, text sent with the message (`web/app.js`)
- [X] T015 [P] [US1] Tests: extraction of docx/xlsx/pptx/html, read limits, refusals outside folders and for private files

## Phase 4: User Story 2 - Look things up on the web (P2)

**Goal**: search and open pages, with links limited to search results and the owner's own messages.

**Independent Test**: quickstart.md step 3.

- [X] T016 [US2] `web_search` in `agent_tools.py`: DuckDuckGo HTML, Bing fallback, result parsing
- [X] T017 [US2] `open_page` in `agent_tools.py`: allowed-link check, public-address check on every hop, size and time limits, text extraction
- [X] T018 [P] [US2] Tests: address checks (loopback, private, link-local), allowed-link derivation, result parsing from saved HTML

## Phase 5: User Story 3 - Save and change files (P3)

**Goal**: write text files only in the work folder, keeping replaced versions.

**Independent Test**: quickstart.md step 4.

- [X] T019 [US3] `write_file` in `agent_tools.py`: work-folder check, text formats, backup to `.backup/`
- [X] T020 [P] [US3] Tests: write, replace with backup, refusal outside the work folder and for program files

## Phase 6: User Story 4 - Run a command with my OK (P4)

**Goal**: one-time approval per command, hard refusals, time limit.

**Independent Test**: quickstart.md step 5.

- [X] T021 [US4] Command approvals in `agent_tools.py`: store, risk note, hard-refused patterns, run once with time limit and output cap
- [X] T022 [US4] Approval card in `web/app.js` + `web/app.css`: exact command, risk note, "Allow once" / "Don't allow"
- [X] T023 [P] [US4] Tests: approval used once, expiry, refused patterns, read-only note, timeout

## Phase 7: Polish

- [X] T024 Run every quickstart step live with the real model in a test copy; fix what fails
- [X] T025 Restart the owner's app on the new code and confirm old chats open
- [X] T026 Narrow-window and dark/light check of the new dialog and rows

## Dependencies & Execution Order

Phase 1, then Phase 2. Stories 1 to 4 each depend only on Phase 2 and can be checked alone. Phase 7 last.
