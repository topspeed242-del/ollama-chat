# Tasks: Pick the model for the task

**Input**: `specs/005-model-picker/spec.md`, `plan.md`

## Phase 1: Foundational

- [X] T001 `agent_tools.py`: `model_roles` in settings
- [X] T002 `models.py`: role of a model, labels, context size per model
- [X] T003 [P] `tests/test_models.py`

## Phase 2: User Story 1 - Choose by hand (P1)

- [X] T004 [US1] `server.py`: `role`, `label` per model and `auto` in `/api/status`
- [X] T005 [US1] `web/app.js`: list entries with role and size; wait line names the model; reply shows its model
- [X] T006 [US1] `server.py`: keep `model` on saved assistant messages

## Phase 3: User Story 2 - Auto (P2)

- [X] T007 [US2] `models.py`: `pick()` routing by wording, English and Arabic, short follow-ups stay
- [X] T008 [US2] `server.py`: `POST /api/route`; `web/app.js`: Auto entry, route once per reply
- [X] T009 [P] [US2] Tests: 30 sample messages, follow-up rule, missing role falls back to Everyday

## Phase 4: User Story 3 - The PC stays quick (P1)

- [X] T010 [US3] `server.py`: unload other chat models before a chat, leave the search model
- [X] T011 [P] [US3] Tests: unload calls with a faked Ollama

## Phase 5: Polish

- [X] T012 Measure Coder and Big thinker at 8,192 and 16,384 context; set the context size rule; record in plan.md
- [X] T013 Live: each model answers a question with a document search step; one model loaded after each switch
- [X] T014 Restart the real app; Everyday speed unchanged
