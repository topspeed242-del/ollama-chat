# Tasks: Search my documents

**Input**: `specs/002-document-search/spec.md`, `plan.md`

## Phase 1: Foundational

- [X] T001 Settings in `agent_tools.py`: `access.documents`, `doc_folders`, `keep_private` (default on), `default_model`; folder window purpose "documents"
- [X] T002 `agent_tools.xlsx_text` without the row limit for indexing
- [X] T003 [P] `tests/test_doc_search.py` with a fake embedder

## Phase 2: User Story 1 - Answers from my documents (P1)

- [X] T004 [US1] `doc_search.py`: passages for Word/text, Excel (header repeated), PowerPoint (per slide), PDF (per page)
- [X] T005 [US1] `doc_search.py`: embedding through Ollama on the processor; index files per document
- [X] T006 [US1] `doc_search.py`: search (meaning + exact words, Arabic normalised), tool text with file and place
- [X] T007 [US1] `agent_tools.py`: `search_documents` tool and system prompt line
- [X] T008 [P] [US1] Tests: passages, search ranking, exact-word boost, empty library

## Phase 3: User Story 2 - Control and upkeep (P2)

- [X] T009 [US2] `doc_search.py`: library listing with skip rules and reasons; update only what changed; status
- [X] T010 [US2] `server.py`: `GET /api/documents/status`, `POST /api/documents/update`; update on start and on folder change
- [X] T011 [US2] `web/app.js`, `web/access.css`: Access row with folders, counts, progress, skipped files, Update button; chip
- [X] T012 [P] [US2] Tests: skip rules, changed and removed files, damaged file does not stop the build

## Phase 4: User Story 3 - Documents stay on this PC (P1)

- [X] T013 [US3] `agent_tools.py`: privacy rule in `run_tool`, in the tools offered and in the system prompt
- [X] T014 [US3] `web/app.js`: send the chat's step history to the server; Access switch "Keep my files away from the web"
- [X] T015 [P] [US3] Tests: web refused after private reads and attachments, private refused after web, switch off allows both

## Phase 5: Polish

- [X] T016 Default model setting so larger installed models do not become the default (`server.py`, `web/app.js`)
- [X] T017 Build the library from the three chosen folders in the real app; ask test questions with the real model
- [X] T018 Restart the real app; confirm speed is unchanged
